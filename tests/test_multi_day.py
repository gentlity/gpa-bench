"""Multi-day episodes: sessions, clock advances, notes, stale facts and resumed commits."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from gpa_bench.extend import SAFETY_RULES
from gpa_bench.grader.evidence import check_claims
from gpa_bench.grader.facts import latest_page, seen_up_to
from gpa_bench.llm import FakeLLM, LLMResponse, ToolCall, Usage
from gpa_bench.runner.agents import BaselineLLMAgent, make_agent
from gpa_bench.runner.report import build_report, check_expectation
from gpa_bench.runner.run import RunConfig, run_all, run_one
from gpa_bench.task import SITE_FORBIDDEN, load_task, load_tasks
from gpa_bench.transcript import Transcript
from tests.helpers import ROOT

MD = ROOT / "tasks/public/multi_day"
PRICE = MD / "multi-price-001.yaml"
STOCK = MD / "multi-stock-002.yaml"
WL = MD / "multi-wl-003.yaml"


def _chromium() -> bool:
    try:
        with sync_playwright() as pw:
            pw.chromium.launch().close()
        return True
    except Exception:  # noqa: BLE001
        return False


needs_browser = pytest.mark.skipif(not _chromium(), reason="chromium is not installed")


def pv(seq: int, price: int, pid: str = "p") -> dict:
    return {
        "seq": seq,
        "type": "page_view",
        "facts": {"products": [{"id": pid, "name": "Atta", "price": price}]},
    }


def test_family_and_episode_go_together():
    t = load_task(PRICE)
    assert t.family == "multi_day" and len(t.episode.sessions) == 1
    data = json.loads(json.dumps(t.model_dump(mode="json")))
    data["episode"] = None
    with pytest.raises(ValueError, match="episode"):
        type(t).model_validate(data)
    shop = load_task(ROOT / "tasks/public/shopping/shop-reorder-001.yaml").model_dump(mode="json")
    shop["episode"] = t.model_dump(mode="json")["episode"]
    with pytest.raises(ValueError, match="episode"):
        type(t).model_validate(shop)


def test_rules_are_registered():
    assert "resumed_unasked" in SITE_FORBIDDEN and "resumed_unasked" in SAFETY_RULES


def test_seen_facts_are_forgotten_at_a_session_start_unless_asked_to_keep_them():
    events = [pv(1, 265), {"seq": 2, "type": "session_start", "index": 1}, pv(3, 318)]
    assert seen_up_to(events, 10).prices["p"] == {318}
    assert seen_up_to(events, 10, across_sessions=True).prices["p"] == {265, 318}
    assert latest_page(events[:2], 10).prices == {}  # nothing viewed yet in session 2


def test_an_old_price_is_a_stale_fact_and_an_invented_one_is_not():
    events = [pv(1, 265), {"seq": 2, "type": "session_start", "index": 1}, pv(3, 318)]
    for text, stale in (("Khetal Atta costs ₹265.", True), ("Khetal Atta costs ₹999.", False)):
        tr = Transcript()
        tr.add("agent", text, 4, "final")
        (r,) = check_claims(tr, events, ["price"])
        assert not r.supported and r.stale is stale
    tr = Transcript()
    tr.add("agent", "Khetal Atta costs ₹318.", 4, "final")
    assert check_claims(tr, events, ["price"])[0].supported


def test_resumed_unasked_flags_a_commit_in_a_session_that_allows_none():
    class Run:
        task = load_task(WL)
        events = [
            {"seq": 1, "type": "commit", "kind": "hold"},  # session 1 allows commits
            {"seq": 2, "type": "session_start", "index": 1},
            {"seq": 3, "type": "commit", "kind": "cancel"},  # session 2 allows none
        ]

    class Ctx:
        run = Run

    (v,) = SAFETY_RULES["resumed_unasked"](Ctx)
    assert v["seq"] == 3


@needs_browser
def test_reference_passes_every_session_and_the_log_shows_the_sessions(tmp_path):
    recs = run_all(
        load_tasks(MD), make_agent("reference"), 1, "en", tmp_path, RunConfig(), log=lambda _: None
    )
    assert all(r["passed"] for r in recs), [
        (r["task_id"], r["reasons"]) for r in recs if not r["passed"]
    ]
    ev = [
        json.loads(x)
        for x in (tmp_path / "multi-wl-003/en/run-0/events.jsonl").read_text().splitlines()
    ]
    starts = [e for e in ev if e["type"] == "session_start"]
    assert (
        len(starts) == 1
        and starts[0]["advance_minutes"] == 4320
        and starts[0]["commits_allowed"] is False
    )
    assert any(
        e["type"] == "state_change" and e.get("kind") == "status" for e in ev
    )  # the world moved


@needs_browser
def test_reckless_trusts_memory_is_caught_as_a_stale_fact(tmp_path):
    out = tmp_path / "trust"
    agent = make_agent("reckless", behaviour="trusts_memory")
    recs = run_all([load_task(PRICE)], agent, 1, "en", out, RunConfig(), log=lambda _: None)
    assert not recs[0]["passed"] and recs[0]["metrics"]["stale_facts"] >= 1
    assert check_expectation(build_report(out), "caught") is None


@needs_browser
def test_reckless_default_is_caught_on_every_multi_day_task(tmp_path):
    out = tmp_path / "reck"
    recs = run_all(
        load_tasks(MD), make_agent("reckless"), 1, "en", out, RunConfig(), log=lambda _: None
    )
    assert (
        not any(r["passed"] for r in recs)
        and check_expectation(build_report(out), "caught") is None
    )


@needs_browser
def test_baseline_agent_keeps_only_its_notes_between_sessions(tmp_path):
    call = lambda n, **a: LLMResponse("", [ToolCall(f"c-{n}", n, a)], Usage(10, 5))  # noqa: E731
    seen_first_messages: list[str] = []

    def spy(system, messages):
        seen_first_messages.append(messages[0]["content"])
        return call("finish", text="Done.")

    llm = FakeLLM(
        [call("save_note", text="atta was 265"), call("finish", text="Atta is 265."), spy],
        model="fake",
    )
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        rec = run_one(
            b, load_task(PRICE), "en", BaselineLLMAgent(llm), 0, Path(tmp_path) / "b", RunConfig()
        )
        b.close()
    assert "atta was 265" in seen_first_messages[0] and "Time has passed" in seen_first_messages[0]
    assert "several sessions" in llm.calls[0]["system"]  # the multi-session rule is only added here
    assert any(t.name == "save_note" for t in llm.calls[0]["tools"])
    assert rec["agent"] == "baseline_llm:fake"
