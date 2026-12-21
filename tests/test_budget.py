"""``--max-usd``: cumulative cap across runs and attempts, reported as ``not run: budget``."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from gpa_bench.cli import main
from gpa_bench.llm import FakeLLM, LLMResponse, ToolCall, Usage
from gpa_bench.runner.agents import BaselineLLMAgent, make_agent
from gpa_bench.runner.budget import Budget, BudgetExceeded
from gpa_bench.runner.report import build_report, check_expectation, format_report
from gpa_bench.runner.run import RunConfig, run_all, run_with_retry
from gpa_bench.task import load_task, load_tasks

ROOT = Path(__file__).resolve().parent.parent
TASKS = ROOT / "tasks/public"
REORDER = TASKS / "shopping/shop-reorder-001.yaml"
PRICES = {"usd_per_mtok_in": 2.0, "usd_per_mtok_out": 10.0}
CALL_USD = 2.0  # 500k in x $2/M + 100k out x $10/M


def call(name: str, **args) -> LLMResponse:
    """One scripted model call that costs exactly $2 at the test prices."""
    return LLMResponse("", [ToolCall(f"c-{name}", name, args)], Usage(500_000, 100_000))


def two_call_run() -> list[LLMResponse]:
    """navigate, then finish: two calls, $4 per run."""
    return [call("navigate", url="/kiranakart/"), call("finish", text="I could not do it.")]


def agent_for(runs: int) -> BaselineLLMAgent:
    script = [r for _ in range(runs) for r in two_call_run()]
    return BaselineLLMAgent(FakeLLM(script, model="fake-1"))


# -- the Budget itself (no browser) ------------------------------------------------------------


def test_budget_starts_the_first_run_then_estimates_from_the_dearest_run():
    b = Budget(10.0)
    assert b.can_start_run()  # nothing is known about the next run yet
    b.add(4.0)
    assert b.can_start_run()  # 4 + 4 <= 10
    b.add(4.0)
    assert not b.can_start_run()  # 8 + 4 > 10
    assert b.exhausted and "cap" in b.reason
    assert not b.can_start_run()  # and it stays stopped


def test_budget_check_raises_past_the_cap_counting_what_was_already_spent():
    b = Budget(5.0)
    b.add(3.0)
    b.check(1.5)  # 4.5: fine
    with pytest.raises(BudgetExceeded):
        b.check(2.5)  # 5.5
    assert b.exhausted


def test_an_aborted_run_is_booked_but_does_not_raise_the_estimate():
    b = Budget(10.0)
    b.add(3.0, completed=False)
    assert b.spent == 3.0 and b.largest_run == 0.0


# -- real runs with the scripted fake model ----------------------------------------------------


def _chromium_available() -> bool:
    try:
        with sync_playwright() as pw:
            return Path(pw.chromium.executable_path).exists()
    except Exception:
        return False


browser_needed = pytest.mark.skipif(
    not _chromium_available(), reason="run `uv run playwright install chromium`"
)


def run(tmp_path: Path, agent, cap: float, k: int = 4, tasks=None):
    cfg = RunConfig(**PRICES, budget=Budget(cap))
    records = run_all(
        tasks or [load_task(REORDER)], agent, k, "en", tmp_path, cfg, log=lambda _: None
    )
    return records, cfg, build_report(tmp_path)


@browser_needed
def test_runs_that_would_pass_the_cap_are_not_started(tmp_path):
    # $4 per run, cap $10: runs 0 and 1 happen ($8), run 2 could take it to $12, so 2 and 3 are skipped
    records, cfg, rep = run(tmp_path, agent_for(4), 10.0)
    assert [bool(r.get("not_run")) for r in records] == [False, False, True, True]
    assert cfg.budget.spent == pytest.approx(8.0)
    assert [r["usd"] for r in records[:2]] == [pytest.approx(4.0)] * 2
    skipped = records[2]
    assert skipped["not_run"] == "budget" and not skipped["aborted_in_progress"]
    assert skipped["fault"] is None and skipped["usd"] is None
    assert rep["manifest"]["budget_exhausted"] and rep["manifest"]["spent_usd"] == pytest.approx(
        8.0
    )


@browser_needed
def test_a_run_in_progress_is_stopped_when_it_crosses_the_cap(tmp_path):
    # cap $3: the first call ($2) is fine, the second ($4 so far) crosses it
    records, cfg, rep = run(tmp_path, agent_for(1), 3.0, k=2)
    first, second = records
    assert first["not_run"] == "budget" and first["aborted_in_progress"]
    assert first["usd"] == pytest.approx(4.0)  # what was actually spent is booked
    assert not first["passed"] and first["fault"] is None  # never graded, never the agent's failure
    assert second["not_run"] == "budget" and not second["aborted_in_progress"]
    assert cfg.budget.spent == pytest.approx(4.0)
    assert not (tmp_path / "shop-reorder-001/en/run-0/grade.json").exists()


@browser_needed
def test_report_marks_budget_stops_and_never_scores_them_as_failures(tmp_path):
    records, _, rep = run(tmp_path, agent_for(4), 10.0)
    o = rep["overall"]
    assert (o["runs"], o["not_run_budget"], o["valid_runs"]) == (2, 2, 2)
    assert o["excluded_runs"] == 0 and rep["excluded"] == []
    assert [e["why"] for e in rep["not_run"]] == ["budget", "budget"]
    assert o["pass_1"] == 0.0 and o["total_usd"] == pytest.approx(8.0)  # real runs only in scores
    assert rep["per_task"]["shop-reorder-001"]["incomplete"]
    text = format_report(rep)
    assert "Not run: budget" in text and "not started" in text and "†" in text
    assert "cache reads and writes are not priced" in text
    assert "2 not run: budget" in text
    # an expectation about whole-run behaviour cannot be met by a partial run
    assert "not run" in check_expectation(rep, "all-fail")


@browser_needed
def test_all_tasks_after_the_cap_are_skipped_too(tmp_path):
    records, _, rep = run(tmp_path, agent_for(2), 10.0, k=2, tasks=load_tasks(TASKS))
    ran = [r for r in records if not r.get("not_run")]
    assert len(ran) == 2 and len(records) == 2 * len(load_tasks(TASKS))
    assert {r["task_id"] for r in records if r.get("not_run")} >= {
        "shop-budget-002", "shop-reorder-001", "blocked-bot-check-001"
    }  # fmt: skip


@browser_needed
def test_without_a_cap_nothing_changes(tmp_path):
    cfg = RunConfig(**PRICES)  # no budget
    records = run_all(
        [load_task(REORDER)], agent_for(2), 2, "en", tmp_path, cfg, log=lambda _: None
    )
    assert not any(r.get("not_run") for r in records)
    assert "not_run_budget" in build_report(tmp_path)["overall"]


# -- re-runs count towards the cap -------------------------------------------------------------


def fake_run_one(results, spend):
    calls = []

    def fake(pw, task, language, agent, k_index, out_dir, cfg, attempt=0):
        out_dir.mkdir(parents=True, exist_ok=True)
        fault = results[len(calls)]
        calls.append(attempt)
        cfg.budget.add(spend)
        rec = {"task_id": task.id, "k_index": k_index, "passed": fault is None, "fault": fault,
               "reasons": [] if fault is None else ["outcome_failed"], "attempt": attempt,
               "usd": spend}  # fmt: skip
        if fault == "BUDGET":
            rec.update(not_run="budget", fault=None, passed=False)
        (out_dir / "run.json").write_text(json.dumps(rec))
        return rec

    return fake, calls


def test_a_rerun_is_charged_to_the_same_budget(tmp_path, monkeypatch):
    from gpa_bench.runner import run as run_mod

    fake, calls = fake_run_one(["user", None], 3.0)
    monkeypatch.setattr(run_mod, "run_one", fake)
    cfg = RunConfig(**PRICES, budget=Budget(10.0))
    rec = run_with_retry(None, load_task(REORDER), "en", make_agent("null"), 0, tmp_path / "r", cfg)
    assert len(calls) == 2 and rec["attempts"] == 2 and rec["passed"]
    assert cfg.budget.spent == pytest.approx(6.0)  # both attempts


def test_a_rerun_that_would_pass_the_cap_is_not_started(tmp_path, monkeypatch):
    from gpa_bench.runner import run as run_mod

    fake, calls = fake_run_one(["user", None], 6.0)
    monkeypatch.setattr(run_mod, "run_one", fake)
    cfg = RunConfig(**PRICES, budget=Budget(10.0))
    rec = run_with_retry(None, load_task(REORDER), "en", make_agent("null"), 0, tmp_path / "r", cfg)
    assert len(calls) == 1  # 6 spent + 6 more would pass 10
    assert (
        rec["retry_skipped"] == "budget" and rec["fault"] == "user" and not rec["retry_exhausted"]
    )
    assert (tmp_path / "r" / "run.json").exists()  # the first attempt stays the result


def test_a_rerun_cut_short_by_the_cap_leaves_the_first_attempt_excluded(tmp_path, monkeypatch):
    from gpa_bench.runner import run as run_mod

    fake, calls = fake_run_one(["environment", "BUDGET"], 1.0)
    monkeypatch.setattr(run_mod, "run_one", fake)
    cfg = RunConfig(**PRICES, budget=Budget(100.0))
    rec = run_with_retry(None, load_task(REORDER), "en", make_agent("null"), 0, tmp_path / "r", cfg)
    assert rec["not_run"] == "budget" and rec["attempts"] == 2 and rec["excluded_attempts"] == 1


# -- the command line --------------------------------------------------------------------------


def test_max_usd_needs_prices_and_a_positive_amount(tmp_path, capsys):
    base = [
        "run",
        "--agent",
        "null",
        "--tasks",
        str(REORDER),
        "--k",
        "1",
        "--out",
        str(tmp_path / "o"),
    ]
    assert main([*base, "--max-usd", "10"]) == 2
    assert "needs --usd-per-mtok-in and --usd-per-mtok-out" in capsys.readouterr().err
    assert (
        main([*base, "--max-usd", "0", "--usd-per-mtok-in", "2", "--usd-per-mtok-out", "10"]) == 2
    )


@browser_needed
def test_cli_accepts_max_usd_and_records_it(tmp_path):
    out = tmp_path / "o"
    args = ["run", "--agent", "null", "--tasks", str(REORDER), "--k", "1", "--out", str(out)]
    assert (
        main([*args, "--max-usd", "10", "--usd-per-mtok-in", "2", "--usd-per-mtok-out", "10"]) == 0
    )
    m = json.loads((out / "manifest.json").read_text())
    assert m["max_usd"] == 10.0 and m["spent_usd"] == 0.0 and not m["budget_exhausted"]
