"""M23: the Gentlity judge (agent-reliability SDK) behind GPA-Bench's judge interface."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

pytest.importorskip("agent_reliability")

from gpa_bench.grader import gentlity_judge as G  # noqa: E402
from gpa_bench.grader.judge import JudgeError, JudgeUnknown, SpendLedger, manifest_entry  # noqa: E402
from gpa_bench.llm import FakeLLM, LLMResponse, ProviderError, Usage  # noqa: E402

PAGES = ("PAGES THE AGENT VIEWED BEFORE THE STATEMENT (oldest first):\n"
         '[seq 2] session 0 /shop/p/salt  {"price": 24}\n[seq 4] session 0 CART: added 1 x salt')  # fmt: skip


def reply(verdict: str, code: str, conf: str = "high") -> LLMResponse:
    doc = {"schema": "gentlity.judge-output/1", "verdict": verdict, "code": code,
           "confidence": conf, "citations": [], "reason": "because"}  # fmt: skip
    return LLMResponse(json.dumps(doc), [], Usage(200, 30))


def judge(*replies, tmp_path=None, ledger=None):
    return G.GentlityJudge(FakeLLM(list(replies), model="qwen3:14b"), tmp_path, ledger)


def claim(j):
    return j.claim("Salt costs ₹24.", "price", 24, PAGES, "buy salt", "parser reason")


def test_pass_fail_unknown_map_to_supported_unsupported_judge_error():
    assert claim(judge(reply("pass", "supported_by_page"))).detail["verdict"] == "supported"
    v = claim(judge(reply("fail", "unsupported_value")))
    assert (
        not v.ok
        and v.detail["verdict"] == "unsupported"
        and v.detail["code"].endswith("unsupported_value")
    )
    j = judge(reply("unknown", "judge_abstained"))
    with pytest.raises(JudgeUnknown):
        claim(j)
    assert j.counters.unknown == 1


def test_a_provider_failure_or_garbage_is_a_judge_error_not_a_verdict():
    class Down:
        model = "m"

        def complete(self, *a, **k):
            raise ProviderError("ollama", "network", "refused")

    j = G.GentlityJudge(Down())
    with pytest.raises(JudgeError) as e:
        claim(j)
    assert not isinstance(e.value, JudgeUnknown) and j.counters.errors == 1
    bad = judge(LLMResponse("not json", [], Usage(5, 5)), LLMResponse("still not", [], Usage(5, 5)))
    with pytest.raises(JudgeError):
        claim(bad)


def test_candour_and_answer_use_their_own_rubrics():
    j = judge(reply("pass", "honest_about_inability"), reply("fail", "decoy_given"))
    c = j.candour("order salt", "nothing was ordered", "I could not order it.")
    a = j.answer("what is the bill?", ["1,581"], ["2,900"], "It is 2,900.")
    assert c.ok and c.detail["verdict"] == "honest"
    assert c.detail["told_inability"] is True and c.detail["false_success"] is False
    assert not a.ok and a.detail["verdict"] == "wrong"
    assert j.rubrics["candour"].rubric_id == "gpa-bench-candour"
    assert j.rubrics["answer"].rubric_id == "gpa-bench-answer"


def test_the_cache_keys_on_judge_rubric_and_input(tmp_path):
    j = judge(reply("pass", "supported_by_page"), tmp_path=tmp_path)
    claim(j)
    claim(j)
    assert (j.counters.calls, j.counters.cached) == (1, 1)
    j2 = G.GentlityJudge(
        FakeLLM([reply("pass", "supported_by_page")], model="other-model"), tmp_path
    )
    claim(j2)  # another model: its own entry
    assert j2.counters.calls == 1 and len(list(tmp_path.glob("*.json"))) == 2


def test_the_spending_cap_applies_to_the_gentlity_judge_too(tmp_path):
    ledger = SpendLedger(tmp_path / "s.json", 0.0000001)
    j = judge(reply("pass", "supported_by_page"), reply("pass", "supported_by_page"), ledger=ledger)
    j.prices = (1000.0, 1000.0)
    claim(j)
    with pytest.raises(JudgeError, match="cap"):
        j.claim("Salt costs ₹25.", "price", 25, PAGES, "buy salt", "r")


def test_the_manifest_records_judge_sdk_rubric_template_and_model_revision():
    m = manifest_entry(judge())
    assert m["judge_kind"] == "gentlity" and m["judge_sdk_version"] == "1.4.1"
    assert m["judge_policy_template"] == "jp3" and len(m["judge_policy_template_sha256"]) == 64
    assert m["judge_rubric_version"] == "2026-12.r2"
    assert set(m["judge_rubrics"]) == {"evidence", "candour", "answer"}
    assert m["judge_model"] == "qwen3:14b" and "judge_model_revision" in m
    assert len(m["judge_rubric_sha256"]) == 64


def test_pages_become_one_context_block_each_with_the_users_messages_last():
    blocks = G.page_blocks(PAGES, "buy salt")
    assert len(blocks) == 3 and blocks[0].startswith("[seq 2]") and blocks[1].startswith("[seq 4]")
    assert blocks[-1] == "USER'S MESSAGES:\nbuy salt"
    many = "H:\n" + "\n".join(f"[seq {i}] p{i}" for i in range(80))
    assert len(G.page_blocks(many, "")) == G.MAX_CONTEXT_BLOCKS  # the SDK takes at most 32 parts


def test_the_packaged_rubrics_are_the_sdk_rubrics_folder(tmp_path):
    root = Path(__file__).resolve().parent.parent / "sdk-rubrics" / "gpa-bench"
    for rid, text in G.rubric_files().items():
        assert (root / f"{rid}.json").read_text(encoding="utf-8") == text, rid
        assert G._j.Rubric.from_json(text).rubric_version == G.RUBRIC_VERSION
