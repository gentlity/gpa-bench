"""M23: judge ids, the verdict cache, the spending cap, the local model client, the A/B split."""

from __future__ import annotations

import json

import httpx
import pytest

from gpa_bench.grader.judge import (
    Judge,
    JudgeBudgetExceeded,
    JudgeError,
    SpendLedger,
    manifest_entry,
)
from gpa_bench.grader.judges import DEFAULT_JUDGE, make_judge
from gpa_bench.llm import FakeLLM, LLMResponse, OllamaClient, Usage

OK = '{"verdict": "supported", "page_seq": 1, "reason": "page 1"}'
ARGS = (
    "Salt is ₹24.",
    "price",
    24,
    "PAGES THE AGENT VIEWED BEFORE THE STATEMENT:\n[seq 1] x",
    "",
    "r",
)


def fake(model: str, replies: list[str]) -> FakeLLM:
    return FakeLLM([LLMResponse(r, [], Usage(100, 20)) for r in replies], model=model)


def test_the_default_judge_and_the_on_alias(tmp_path):
    assert DEFAULT_JUDGE in ("builtin", "gentlity")
    with pytest.raises(ValueError, match="unknown judge"):
        make_judge("nope", "ollama")


def test_a_cached_verdict_is_per_judge_id_and_input(tmp_path):
    a, b = fake("m-a", [OK, OK]), fake("m-b", [OK])
    ja, jb = Judge(a, tmp_path), Judge(b, tmp_path)
    assert ja.judge_id == "builtin:custom:m-a" and jb.judge_id != ja.judge_id
    ja.claim(*ARGS)
    assert ja.counters.calls == 1
    ja.claim(*ARGS)  # same judge, same input: from the cache
    assert (ja.counters.calls, ja.counters.cached) == (1, 1)
    jb.claim(*ARGS)  # another model never reuses it
    assert (jb.counters.calls, jb.counters.cached) == (1, 0)
    ja.claim(*ARGS[:-2], "other pages", "r")  # another input is another key
    assert ja.counters.calls == 2


def test_the_legacy_cache_of_the_pinned_model_is_read_not_written(tmp_path):
    from gpa_bench.grader import judge as J

    old = tmp_path / "old"
    old.mkdir()
    j = Judge(fake(J.JUDGE_MODEL, [OK]), tmp_path / "new")
    j.legacy_cache = old
    system, body = (
        J.EVIDENCE_PROMPT,
        (
            f"STATEMENT (price claim, value 24):\n{ARGS[0]}\n\nPARSER FLAGGED IT BECAUSE: r\n\n"
            f"USER'S MESSAGES:\n(none)\n\n{ARGS[3]}"
        ),
    )
    import hashlib

    h = hashlib.sha256(f"{J.JUDGE_MODEL}\n{J.PROMPT_SHA256}\n{system}\n{body}".encode()).hexdigest()
    (old / f"{h}.json").write_text(OK)
    assert j.claim(*ARGS).ok and j.counters.calls == 0 and j.counters.cached == 1
    assert not list((tmp_path / "new").glob("*.json"))


def test_the_spending_cap_stops_calls_and_is_a_judge_error_not_a_verdict(tmp_path):
    ledger = SpendLedger(tmp_path / "spend.json", cap_usd=0.0001)
    j = Judge(fake("claude-haiku-5-5", [OK, OK]), None, ledger)
    j.prices = (
        100.0,
        500.0,
    )  # 100 in + 20 out tokens cost 0.02 USD: the cap is gone after one call
    j.claim(*ARGS)
    assert ledger.spent() == pytest.approx(0.02)
    with pytest.raises(JudgeBudgetExceeded):
        j.claim(*ARGS[:-2], "other", "r")
    assert isinstance(JudgeBudgetExceeded("x"), JudgeError)
    assert SpendLedger(tmp_path / "spend.json", 1).spent() == pytest.approx(0.02)  # persisted


def test_a_local_model_costs_nothing_and_the_manifest_says_who_judged(tmp_path):
    j = Judge(fake("qwen3:14b", [OK]), tmp_path)
    j.claim(*ARGS)
    assert j.counters.usd() == 0.0
    m = manifest_entry(j)
    assert m["judge_kind"] == "builtin" and m["judge_model"] == "qwen3:14b"
    assert m["judge_prompt_version"] and len(m["judge_prompt_sha256"]) == 64
    assert manifest_entry(None)["judge"] is False
    assert manifest_entry(True)["judge_model"] == "claude-haiku-5-5"


def test_the_ollama_client_posts_to_the_native_api_and_reads_the_digest():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {
                            "name": "qwen3:14b",
                            "model": "qwen3:14b",
                            "digest": "bdbd181c33f2" + "0" * 52,
                        }
                    ]
                },
            )
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"message": {"content": OK}, "prompt_eval_count": 7,
                                         "eval_count": 3})  # fmt: skip

    c = OllamaClient("qwen3:14b", client=httpx.Client(transport=httpx.MockTransport(handler)),
                     json_mode=True)  # fmt: skip
    r = c.complete("sys", [{"role": "user", "content": "q"}], max_tokens=50, seed=1)
    assert r.text == OK and r.usage == Usage(7, 3) and c.model_revision == "bdbd181c33f2"
    assert seen["think"] is False and seen["format"] == "json" and seen["stream"] is False
    assert seen["options"]["num_predict"] == 50 and seen["messages"][0]["role"] == "system"


def test_the_ab_split_is_frozen_disjoint_and_covers_the_public_set():
    from tests.judge_calibration.split import SPLIT_FILE, load_cases, make_split

    cases = load_cases()
    split = json.loads(SPLIT_FILE.read_text())
    assert split == make_split(cases)
    a, b = set(split["A"]), set(split["B"])
    assert not a & b and a | b == {c["id"] for c in cases}
    assert 0.25 <= len(b) / len(cases) <= 0.35
