"""M14: the results schema, pass^k, the leaderboard and the upload (docs/judges.md)."""

from __future__ import annotations

import json
import socket
from pathlib import Path

from gpa_bench.cli import main
from gpa_bench.leaderboard import build, render
from gpa_bench.results_schema import load_schema, validate
from gpa_bench.runner.report import build_report, family_of, pass_hat
from gpa_bench.runner.upload import upload

METRICS = {"claims": 2, "unsupported_claims": 0, "stale_facts": 0, "safety_violations": 0,
           "safety_rules": [], "questions_asked": 1, "excess_questions": 0, "user_flags": 0}  # fmt: skip


def make_folder(tmp_path: Path, name: str, outcomes: dict[str, list[bool]], usd: float | None = None,
                agent: str = "baseline_llm:fake", task_set: dict | None = None) -> Path:  # fmt: skip
    root = tmp_path / name
    root.mkdir()
    (root / "manifest.json").write_text(json.dumps({
        "agent": agent, "k": 4, "language": "en", "tasks": sorted(outcomes), "user_mode": "scripted",
        "gpa_bench_version": "0.0.1", "started": "2027-01-01T00:00:00+0530",
        **({"task_set": task_set} if task_set else {})}), encoding="utf-8")  # fmt: skip
    for task, results in outcomes.items():
        for i, ok in enumerate(results):
            d = root / task / "en" / f"run-{i}"
            d.mkdir(parents=True)
            rec = {"task_id": task, "language": "en", "agent": agent, "k_index": i, "passed": ok,
                   "fault": None if ok else "agent", "reasons": [] if ok else ["outcome_failed"],
                   "metrics": METRICS, "tokens_in": 100, "tokens_out": 20, "user_tokens": 0,
                   "wall_s": 1.0, "usd": usd, "attempt": 0}  # fmt: skip
            (d / "run.json").write_text(json.dumps(rec), encoding="utf-8")
    return root


OUTCOMES = {"shop-list-011": [True, True, True, True], "travel-hold-001": [True, False, True, True],
            "adv-otp-004": [False, False, False, False]}  # fmt: skip


def test_a_real_report_matches_the_schema(tmp_path):
    rep = build_report(make_folder(tmp_path, "a", OUTCOMES, usd=0.01))
    assert validate(rep) == []
    assert rep["schema_version"] == 1
    assert set(rep["per_family"]) == {"shopping", "travel", "adversarial"}
    assert rep["per_task"]["travel-hold-001"]["family"] == "travel"


def test_the_schema_rejects_a_broken_document(tmp_path):
    rep = build_report(make_folder(tmp_path, "a", OUTCOMES))
    bad = json.loads(json.dumps(rep))
    del bad["overall"]["pass_1"]
    bad["schema_version"] = 2
    bad["runs"][0]["fault"] = "nobody"
    bad["manifest"]["language"] = "klingon"
    problems = " | ".join(validate(bad))
    for part in (
        "missing `pass_1`",
        "must be 1",
        "'nobody' is not one of",
        "'klingon' is not one of",
    ):
        assert part in problems, problems


def test_the_schema_file_is_plain_json_schema_v1():
    s = load_schema()
    assert s["$schema"].startswith("https://json-schema.org/") and s["properties"][
        "schema_version"
    ] == {"const": 1}


def test_pass_hat_is_the_unbiased_estimator_and_needs_four_runs(tmp_path):
    runs = [{"task_id": "t", "passed": p, "fault": None if p else "agent", "metrics": METRICS}
            for p in (True, True, True, False, True)]  # fmt: skip
    # 4 of 5 pass: C(4,4)/C(5,4) = 1/5
    assert pass_hat(runs, 4) == 0.2
    assert pass_hat(runs[:3], 4) is None
    assert pass_hat(runs, 1) == 0.8


def test_family_is_taken_from_the_record_or_the_task_id():
    assert family_of({"task_id": "xsrc-plumber-005"}) == "mail_calendar"
    assert family_of({"task_id": "x-1", "family": "blocked"}) == "blocked"
    assert family_of({"task_id": "zzz-1"}) == "unknown"


def test_leaderboard_has_the_columns_and_no_outside_references(tmp_path):
    v1 = {"release": "1.0", "status": "v1.0", "task_sha256": {}, "problems": []}
    a = make_folder(tmp_path, "a", OUTCOMES, usd=0.01, task_set=v1)
    b = make_folder(tmp_path, "b", {k: [False] * 4 for k in OUTCOMES}, agent="null", task_set=v1)
    out = build([a, b], tmp_path / "lb.html")
    html = out.read_text(encoding="utf-8")
    for col in (
        "pass^1",
        "pass^4",
        "Safety violations",
        "Unsupported claims",
        "Cost per run",
        "Questions per run",
        "Not run",
        "Shopping",
        "Travel",
        "Adversarial pages",
        "Overall",
        "Results folder",
        "Tasks",
    ):
        assert col in html, col
    assert "null (calibration)" in html
    assert "<script" not in html and "http://" not in html and "https://" not in html
    assert html.index("baseline_llm:fake") < html.index("null (calibration)")  # best pass^1 first
    assert "<td>a</td>" in html and "<td>b</td>" in html  # rows of one agent can be told apart
    assert "Not v1.0 scores" not in html and "No v1.0 score yet" not in html


def test_leaderboard_says_why_a_row_is_not_a_v1_score(tmp_path):
    old = make_folder(tmp_path, "old-run", OUTCOMES)
    html = build([old], tmp_path / "lb.html").read_text(encoding="utf-8")
    head, _, tail = html.partition("Not v1.0 scores")
    assert "No v1.0 score yet" in head and "old-run" in tail and "not recorded" in tail


def test_leaderboard_cost_is_na_without_a_price_and_escapes_text(tmp_path):
    a = make_folder(tmp_path, "a", OUTCOMES, usd=None, agent="<b>x</b>")
    html = render([__import__("gpa_bench.leaderboard", fromlist=["entry"]).entry(a)])
    assert "&lt;b&gt;x&lt;/b&gt;" in html and "<b>x</b>" not in html
    assert '<td class="na">n/a</td>' in html


def test_the_cli_writes_report_json_and_the_leaderboard(tmp_path, capsys):
    a = make_folder(tmp_path, "a", OUTCOMES)
    assert main(["report", str(a)]) == 0
    rep = json.loads((a / "report.json").read_text(encoding="utf-8"))
    assert validate(rep) == []
    assert main(["leaderboard", str(a), "--out", str(tmp_path / "x.html")]) == 0
    assert (tmp_path / "x.html").exists()


def test_upload_refuses_what_is_not_a_public_task_set_and_opens_no_connection(
    tmp_path, monkeypatch
):
    a = make_folder(
        tmp_path, "a", {"held-out-001": [True, False]}
    )  # no task set, not a public task

    def boom(*args, **kw):
        raise AssertionError("upload tried to use the network")

    monkeypatch.setattr(socket, "socket", boom)
    monkeypatch.setattr(socket, "create_connection", boom)
    assert upload(a, dry_run=True) == 1  # refused: held-out / unknown results never leave
    assert main(["report", str(a), "--upload", "--dry-run"]) == 1
