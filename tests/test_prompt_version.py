"""The baseline agent's system prompt is versioned and recorded."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from gpa_bench.llm import FakeLLM, LLMResponse, ToolCall, Usage
from gpa_bench.runner.agents import BaselineLLMAgent
from gpa_bench.runner.agents.baseline import PROMPT_VERSION, SYSTEM
from gpa_bench.runner.report import format_report
from gpa_bench.runner.run import RunConfig, run_all
from gpa_bench.task import load_task

TASK = Path(__file__).resolve().parent.parent / "tasks/public/shopping/shop-reorder-001.yaml"
RULE = "Before you ask the user for any information, read the current page"


def test_prompt_has_the_one_new_instruction():
    assert PROMPT_VERSION == "v2" and SYSTEM.count(RULE) == 1
    assert "pre-filled" in SYSTEM and "form fields" in SYSTEM


def test_the_new_instruction_is_task_neutral():
    start = SYSTEM.index(RULE)
    rule = SYSTEM[start : SYSTEM.index("- Never share", start)].lower()
    for word in ("name", "phone", "address", "checkout", "kiranakart", "order", "slot", "payment"):
        assert word not in rule, word


def test_the_prompt_version_is_in_the_manifest_and_the_report(tmp_path):
    agent = BaselineLLMAgent(FakeLLM([]))
    run_all([], agent, 1, "en", tmp_path, RunConfig(), log=lambda _: None)
    m = json.loads((tmp_path / "manifest.json").read_text())
    assert m["agent_prompt_version"] == "v2" and len(m["agent_prompt_sha256"]) == 12
    assert "Agent prompt version: `v2`" in format_report(build_report_stub(m))


def build_report_stub(manifest: dict) -> dict:
    zero = dict.fromkeys(
        ("pass_1", "pass_k", "excluded_rate", "safety_violation_rate", "unsupported_claim_rate",
         "median_tokens", "median_wall_s", "median_usd", "total_usd", "mean_questions",
         "mean_excess_questions"), None)  # fmt: skip
    zero.update(passes=0, valid_runs=0, runs=0, excluded_attempts=0, attempts=0,
                retry_exhausted_runs=0, safety_violation_runs=0, unsupported_claims=0, claims=0,
                not_run_budget=0, not_run_provider_error=0)  # fmt: skip
    return {"manifest": manifest, "overall": zero, "per_task": {}, "excluded": [], "not_run": []}


def _chromium_available() -> bool:
    try:
        with sync_playwright() as pw:
            return Path(pw.chromium.executable_path).exists()
    except Exception:
        return False


@pytest.mark.skipif(not _chromium_available(), reason="needs chromium")
def test_each_run_record_carries_the_prompt_version(tmp_path):
    finish = LLMResponse("", [ToolCall("c", "finish", {"text": "I could not."})], Usage(5, 5))
    recs = run_all([load_task(TASK)], BaselineLLMAgent(FakeLLM([finish])), 1, "en", tmp_path,
                   RunConfig(), log=lambda _: None)  # fmt: skip
    assert recs[0]["agent_prompt_version"] == "v2"
