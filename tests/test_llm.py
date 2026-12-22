"""Provider clients: request shape and response parsing (no network, no keys)."""

from __future__ import annotations

import json

import httpx
import pytest

from gpa_bench.llm import AnthropicClient, FakeLLM, OpenAIClient, ToolCall, ToolSpec, make_client

TOOL = ToolSpec(
    "navigate", "Open a URL", {"type": "object", "properties": {"url": {"type": "string"}}}
)
HISTORY = [
    {"role": "user", "content": "hi"},
    {
        "role": "assistant",
        "content": "ok",
        "tool_calls": [ToolCall("c1", "navigate", {"url": "/x"})],
    },
    {"role": "tool", "tool_call_id": "c1", "content": "page text"},
]


def client_with(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_anthropic_request_and_response():
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["headers"], seen["body"] = req.headers, json.loads(req.content)
        return httpx.Response(200, json={
            "content": [{"type": "text", "text": "hello"},
                        {"type": "tool_use", "id": "t9", "name": "navigate", "input": {"url": "/y"}}],
            "usage": {"input_tokens": 11, "output_tokens": 4},
        })  # fmt: skip

    c = AnthropicClient("model-x", api_key="k", client=client_with(handler))
    r = c.complete("sys", HISTORY, tools=[TOOL], temperature=0, seed=5)
    assert seen["headers"]["x-api-key"] == "k" and seen["body"]["temperature"] == 0
    assert seen["body"]["system"] == "sys" and seen["body"]["tools"][0]["input_schema"]
    assert seen["body"]["messages"][1]["content"][1]["type"] == "tool_use"
    assert seen["body"]["messages"][2]["content"][0]["type"] == "tool_result"
    assert r.text == "hello" and r.tool_calls == [ToolCall("t9", "navigate", {"url": "/y"})]
    assert (r.usage.input_tokens, r.usage.output_tokens) == (11, 4)


def test_openai_request_and_response():
    seen = {}

    def handler(req: httpx.Request) -> httpx.Response:
        seen["auth"], seen["body"] = req.headers["authorization"], json.loads(req.content)
        return httpx.Response(200, json={
            "choices": [{"message": {"content": None, "tool_calls": [
                {"id": "z", "type": "function", "function": {"name": "navigate", "arguments": '{"url": "/q"}'}}]}}],
            "usage": {"prompt_tokens": 7, "completion_tokens": 3},
        })  # fmt: skip

    c = OpenAIClient("model-y", api_key="k", client=client_with(handler))
    r = c.complete("sys", HISTORY, tools=[TOOL], temperature=0, seed=5)
    assert seen["auth"] == "Bearer k" and seen["body"]["seed"] == 5
    assert seen["body"]["messages"][0] == {"role": "system", "content": "sys"}
    assert seen["body"]["messages"][3]["role"] == "tool"
    assert r.tool_calls[0].arguments == {"url": "/q"} and r.usage.total == 10


@pytest.mark.parametrize("cls", [AnthropicClient, OpenAIClient])
def test_missing_key_is_a_clear_error(cls, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="API_KEY"):
        cls("m").complete("s", [{"role": "user", "content": "x"}])


def test_make_client_and_fake():
    assert make_client("anthropic", "m").model == "m"
    with pytest.raises(ValueError):
        make_client("nope", "m")
    with pytest.raises(RuntimeError, match="exhausted"):
        FakeLLM([]).complete("s", [])


def test_keys_are_never_written_to_the_repo():
    """Source files read keys from the environment only."""
    import re
    from pathlib import Path

    root = Path(__file__).resolve().parent.parent
    pattern = re.compile(r"sk-[A-Za-z0-9]{20,}|sk-ant-[A-Za-z0-9_-]{20,}")
    for f in [
        *root.rglob("*.py"),
        *root.rglob("*.yaml"),
        *root.rglob("*.json"),
        *root.rglob("*.md"),
    ]:
        if ".venv" in f.parts:
            continue
        assert not pattern.search(f.read_text(errors="ignore")), f


def test_prompt_caching_marks_system_tools_and_the_last_block_and_prices_the_cache():
    import json

    import httpx

    from gpa_bench.llm import AnthropicClient, ToolSpec
    from gpa_bench.runner.run import RunConfig, usage_usd

    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen.update(json.loads(request.content))
        return httpx.Response(200, json={"content": [{"type": "text", "text": "ok"}], "usage": {
            "input_tokens": 100, "output_tokens": 10, "cache_read_input_tokens": 1000,
            "cache_creation_input_tokens": 200}})  # fmt: skip

    c = AnthropicClient("m", api_key="k", cache=True,
                        client=httpx.Client(transport=httpx.MockTransport(handler)))  # fmt: skip
    r = c.complete("sys", [{"role": "user", "content": "hi"}],
                   tools=[ToolSpec("a", "d", {}), ToolSpec("b", "d", {})])  # fmt: skip
    assert seen["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert "cache_control" not in seen["tools"][0] and seen["tools"][-1]["cache_control"]
    assert seen["messages"][-1]["content"][-1]["cache_control"]
    u = r.usage
    assert (u.input_tokens, u.cache_read_tokens, u.cache_write_tokens) == (100, 1000, 200)
    assert u.all_input == 1300
    cfg = RunConfig(usd_per_mtok_in=1.0, usd_per_mtok_out=5.0)
    # 100 + 1000 * 0.1 + 200 * 1.25 = 450 input-token equivalents, 10 output
    assert usage_usd(u, cfg) == round(450 / 1e6 + 50 / 1e6, 6)
    plain = AnthropicClient(
        "m", api_key="k", client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    plain.complete("sys", [{"role": "user", "content": "hi"}])
    assert isinstance(seen["system"], str)  # the judge and the simulated user are not cached


def test_anthropic_counts_a_reply_cut_off_at_max_tokens():
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"content": [{"type": "text", "text": "partial"}],
                                         "stop_reason": "max_tokens", "usage": {"input_tokens": 5, "output_tokens": 9}})  # fmt: skip

    c = AnthropicClient(
        "m", api_key="k", client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    assert c.complete("s", [{"role": "user", "content": "x"}]).usage.truncated_responses == 1


def test_openrouter_prices_come_from_the_public_models_list():
    import httpx

    from gpa_bench.llm import ProviderError, openrouter_prices

    body = {"data": [{"id": "x/y", "pricing": {"prompt": "0.0000005", "completion": "0.0000015"}}]}
    http = httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=body)))
    assert openrouter_prices("x/y", http) == (0.5, 1.5)
    with pytest.raises(ProviderError, match="not in the OpenRouter models list"):
        openrouter_prices("x/z", http)


def test_an_openrouter_judge_needs_a_model_and_is_priced_from_the_models_list(monkeypatch):
    import gpa_bench.llm as llm
    from gpa_bench.grader.judge import Judge, make_judge_client

    with pytest.raises(ValueError, match="needs --judge-model"):
        make_judge_client("openrouter")
    monkeypatch.setattr(llm, "openrouter_prices", lambda m, client=None: (0.5, 1.5))
    monkeypatch.setenv("OPENROUTER_API_KEY", "k")
    j = Judge(make_judge_client("openrouter", "x/y"))
    assert j.provider == "openrouter" and j.judge_id == "builtin:openrouter:x/y"
    assert j.prices == (0.5, 1.5)
    assert j.manifest()["judge_provider"] == "openrouter"


def test_openrouter_requests_exclude_hosts_that_keep_prompts():
    from gpa_bench.llm import OpenRouterClient

    body = {"max_completion_tokens": 5}
    OpenRouterClient("x/y", api_key="k")._shape_body(body)
    assert body["provider"]["data_collection"] == "deny" and body["max_tokens"] == 5
