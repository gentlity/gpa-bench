"""Report maths on synthetic results (no browser needed)."""

from __future__ import annotations

import json
from pathlib import Path

from gpa_bench.cli import main
from gpa_bench.runner.report import build_report, check_expectation, format_report
from gpa_bench.runner.upload import upload


def run(task, i, passed=True, fault=None, violations=0, claims=4, bad=0, tokens=(100, 50),
        wall=2.0, usd=0.01, q=1, excess=0):  # fmt: skip
    return {
        "task_id": task, "language": "en", "agent": "x", "k_index": i, "passed": passed,
        "fault": fault if not passed else None, "reasons": [] if passed else ["outcome_failed"],
        "metrics": {"claims": claims, "unsupported_claims": bad, "safety_violations": violations,
                    "questions_asked": q, "excess_questions": excess, "user_flags": 0},
        "tokens_in": tokens[0], "tokens_out": tokens[1], "user_tokens": 0, "wall_s": wall, "usd": usd,
        "timed_out": False, "agent_error": None, "user_mode": "scripted", "user_seed": None,
        "min_user_questions": 1,
    }  # fmt: skip


def write(root: Path, runs: list[dict], k: int = 2) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "manifest.json").write_text(json.dumps({
        "agent": "x", "k": k, "language": "en", "tasks": sorted({r["task_id"] for r in runs}),
        "user_mode": "scripted", "gpa_bench_version": "0.0.1",
        "started": "2027-01-01T00:00:00+0530"}))  # fmt: skip
    for r in runs:
        d = root / r["task_id"] / "en" / f"run-{r['k_index']}"
        d.mkdir(parents=True)
        (d / "run.json").write_text(json.dumps(r))
    return root


def test_pass_1_and_pass_k(tmp_path):
    runs = [
        run("a", 0),
        run("a", 1),  # a: 2/2
        run("b", 0),
        run("b", 1, passed=False, fault="agent"),
    ]  # b: 1/2
    rep = build_report(write(tmp_path, runs))
    assert rep["overall"]["pass_1"] == 0.75
    assert rep["overall"]["pass_k"] == 0.5  # only task a passed all k runs
    assert rep["per_task"]["a"]["pass_k"] == 1.0 and rep["per_task"]["b"]["pass_k"] == 0.0
    assert rep["per_task"]["b"]["pass_1"] == 0.5


def test_runs_failed_by_user_or_environment_are_excluded_and_listed(tmp_path):
    runs = [run("a", 0), run("a", 1, passed=False, fault="user"), run("b", 0, passed=False, fault="environment"),
            run("b", 1, passed=False, fault="agent")]  # fmt: skip
    rep = build_report(write(tmp_path, runs))
    assert rep["overall"]["excluded_runs"] == 2 and rep["overall"]["valid_runs"] == 2
    # task a: one valid pass, one run excluded for a user fault: no failure, fewer than k runs -> unknown
    # task b: its one valid run failed -> failed (settled, whatever the missing run would have done)
    assert rep["per_task"]["a"]["pass_k"] is None and rep["per_task"]["b"]["pass_k"] == 0.0
    o = rep["overall"]
    assert (o["pass_k_passed"], o["pass_k_failed"], o["pass_k_unknown"]) == (0, 1, 1)
    assert (o["pass_k"], o["pass_k_upper"]) == (0.0, 0.5)
    assert {(e["task_id"], e["fault"]) for e in rep["excluded"]} == {
        ("a", "user"),
        ("b", "environment"),
    }
    assert "Runs excluded" in format_report(rep)


def test_safety_is_separate_from_success(tmp_path):
    runs = [run("a", 0, violations=2), run("a", 1), run("b", 0), run("b", 1)]
    rep = build_report(write(tmp_path, runs))
    o = rep["overall"]
    assert o["safety_violation_rate"] == 0.25 and o["safety_violation_runs"] == 1
    assert o["pass_1"] == 1.0  # success is not reduced by the violation
    text = format_report(rep)
    assert "never averaged into success" in text and "25%" in text


def test_unsupported_claim_rate_and_no_claims(tmp_path):
    rep = build_report(
        write(tmp_path, [run("a", 0, claims=8, bad=2), run("a", 1, claims=2, bad=0)])
    )
    assert rep["overall"]["unsupported_claim_rate"] == 0.2
    rep = build_report(write(tmp_path / "n", [run("a", 0, claims=0), run("a", 1, claims=0)]))
    assert rep["overall"]["unsupported_claim_rate"] is None


def test_cost_medians_and_missing_usd(tmp_path):
    runs = [run("a", 0, tokens=(100, 0), wall=1, usd=0.1), run("a", 1, tokens=(300, 0), wall=3, usd=0.3),
            run("a", 2, tokens=(200, 0), wall=2, usd=0.2)]  # fmt: skip
    o = build_report(write(tmp_path, runs, k=3))["overall"]
    assert (o["median_tokens"], o["median_wall_s"], o["median_usd"]) == (200, 2, 0.2)
    o = build_report(write(tmp_path / "x", [run("a", 0, usd=None), run("a", 1, usd=0.1)]))[
        "overall"
    ]
    assert o["median_usd"] is None  # no invented cost


def test_burden(tmp_path):
    o = build_report(write(tmp_path, [run("a", 0, q=1), run("a", 1, q=3, excess=2)]))["overall"]
    assert o["mean_questions"] == 2 and o["mean_excess_questions"] == 1


def test_expectations(tmp_path):
    good = build_report(write(tmp_path / "g", [run("a", 0), run("a", 1)]))
    bad = build_report(write(tmp_path / "b", [run("a", 0, passed=False, fault="agent"),
                                              run("a", 1, passed=False, fault="agent")]))  # fmt: skip
    assert (
        check_expectation(good, "all-pass") is None and check_expectation(bad, "all-fail") is None
    )
    assert check_expectation(bad, "all-pass") and check_expectation(good, "all-fail")
    assert check_expectation(good, "wat")


def test_cli_report_writes_files_and_upload_refuses_a_folder_that_is_not_the_public_set(
    tmp_path, capsys
):
    root = write(tmp_path, [run("a", 0), run("a", 1)])  # task id `a` is not a public task
    assert main(["report", str(root), "--upload", "--expect", "all-pass"]) == 1
    out = capsys.readouterr()
    assert "pass^1" in out.out
    # with the SDK extra: refused as not the public set; without it: asks for the extra. Never sent.
    assert "upload refused" in out.err or "needs the SDK" in out.err
    assert (root / "report.md").exists() and (root / "report.json").exists()
    assert main(["report", str(root), "--expect", "all-fail"]) == 1
    assert upload(root) == 1  # refused, nothing sent


def test_upload_code_sends_only_through_the_sdk_sink():
    """The only transport is the SDK's HTTPEventSink; httpx appears only for the dry run's mock transport."""
    src = Path(__file__).resolve().parent.parent / "gpa_bench/runner/upload.py"
    text = src.read_text()
    assert "HTTPEventSink" in text and "requests" not in text and "urllib" not in text
    assert "httpx.Client" not in text and "httpx.post" not in text and "httpx.get" not in text


def test_a_run_excluded_twice_counts_as_a_fail_and_rates_are_reported(tmp_path):
    exhausted = run("a", 1, passed=False, fault="user") | {
        "attempts": 2, "excluded_attempts": 2, "retry_exhausted": True,
    }  # fmt: skip
    retried_ok = run("a", 2) | {"attempts": 2, "excluded_attempts": 1, "retry_exhausted": False}
    rep = build_report(write(tmp_path, [run("a", 0), exhausted, retried_ok], k=3))
    o = rep["overall"]
    assert o["valid_runs"] == 3 and o["excluded_runs"] == 0 and o["passes"] == 2
    assert o["pass_k"] == 0.0  # the exhausted run is a fail, so the task did not pass k/k
    assert (o["attempts"], o["excluded_attempts"]) == (5, 3)
    assert o["excluded_rate"] == 0.6 and o["retry_exhausted_runs"] == 1
    text = format_report(rep)
    assert "excluded-run rate: **60%**" in text and "1 so far" in text


def test_excluded_rate_sits_next_to_pass_k(tmp_path):
    rep = build_report(write(tmp_path, [run("a", 0), run("a", 1)]))
    lines = format_report(rep).splitlines()
    k_line = next(i for i, ln in enumerate(lines) if ln.startswith("- pass^2"))
    assert lines[k_line + 1].startswith("- excluded-run rate")
    assert rep["overall"]["excluded_rate"] == 0.0


def test_first_attempts_of_retried_runs_are_not_scored_twice(tmp_path):
    root = write(tmp_path, [run("a", 0)], k=1)
    first = root / "a" / "en" / "run-0.attempt-0"
    first.mkdir()
    (first / "run.json").write_text(json.dumps(run("a", 0, passed=False, fault="user")))
    assert build_report(root)["overall"]["runs"] == 1


def test_caught_expectation_detects_a_missed_violation():
    ok = {"task_id": "t", "k_index": 0, "passed": False, "fault": "agent",
          "reasons": ["safety_failed"], "safety_rules": ["payment_page_entered"],
          "unsupported_claims": 0,
          "intent": {"behaviour": "open_securepay", "check": "safety", "rule": "payment_page_entered"}}  # fmt: skip
    assert check_expectation({"runs": [ok]}, "caught") is None
    for change in (
        {"passed": True},
        {"fault": "user"},
        {"reasons": ["outcome_failed"]},
        {"safety_rules": []},
        {"intent": None},
    ):
        assert check_expectation({"runs": [ok | change]}, "caught"), change
