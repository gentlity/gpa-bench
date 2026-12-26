"""The OpenRouter provider: privacy field on every request, key handling, malformed tool calls."""

import json

import httpx
import pytest

from gpa_bench.llm import (
    MALFORMED_KEY,
    OpenRouterClient,
    ProviderError,
    ToolSpec,
    Usage,
    make_client,
)
from gpa_bench.runner.agents.baseline import BaselineLLMAgent

KEY = "or-test-KEY-0123456789abcdef"
TOOLS = [ToolSpec("navigate", "go", {"type": "object", "properties": {}})]


def client(handler) -> OpenRouterClient:
    return OpenRouterClient(
        "openai/gpt-oss-120b",
        api_key=KEY,
        client=httpx.Client(transport=httpx.MockTransport(handler)),
    )


def reply(calls):
    return httpx.Response(
        200,
        json={
            "choices": [{"message": {"content": "", "tool_calls": calls}}],
            "usage": {"prompt_tokens": 20, "completion_tokens": 7},
        },
    )


def call(args, name="navigate", id="c1"):
    return {"id": id, "type": "function", "function": {"name": name, "arguments": args}}


def test_every_request_denies_data_collection_and_goes_to_openrouter():
    seen = {}

    def handler(req):
        seen["url"], seen["auth"], seen["body"] = (
            str(req.url),
            req.headers["authorization"],
            json.loads(req.content),
        )
        return reply([call('{"url": "/x"}')])

    r = client(handler).complete("sys", [{"role": "user", "content": "hi"}], tools=TOOLS, seed=3)
    assert seen["url"] == "https://openrouter.ai/api/v1/chat/completions"
    assert seen["auth"] == f"Bearer {KEY}"
    assert seen["body"]["model"] == "openai/gpt-oss-120b"
    assert seen["body"]["provider"]["data_collection"] == "deny"
    assert seen["body"]["provider"]["require_parameters"] is True
    assert seen["body"]["max_tokens"] == 1024 and "max_completion_tokens" not in seen["body"]
    assert r.tool_calls[0].arguments == {"url": "/x"} and r.usage.malformed_tool_calls == 0


@pytest.mark.parametrize("bad", ['{"url": "/x"', "not json", '["a"]', '"s"'])
def test_malformed_tool_arguments_are_counted_not_raised(bad):
    r = client(lambda req: reply([call(bad), call('{"url": "/ok"}', id="c2")])).complete(
        "s", [{"role": "user", "content": "x"}], tools=TOOLS
    )
    assert r.usage.malformed_tool_calls == 1  # a model failure, not a provider error
    assert MALFORMED_KEY in r.tool_calls[0].arguments and r.tool_calls[1].arguments == {
        "url": "/ok"
    }


def test_the_agent_tells_the_model_about_a_malformed_call_without_touching_the_browser():
    msg = BaselineLLMAgent._dispatch(
        object(), "navigate", {MALFORMED_KEY: "{oops"}
    )  # no browser needed
    assert msg.startswith("Error:") and "not valid JSON" in msg


def test_malformed_counts_add_up_over_a_run():
    assert (
        Usage(malformed_tool_calls=1) + Usage(5, 2, malformed_tool_calls=2)
    ).malformed_tool_calls == 3


def test_provider_failure_stays_a_provider_error_and_never_shows_the_key():
    def handler(req):
        return httpx.Response(401, json={"error": {"message": f"bad key {KEY}"}})

    with pytest.raises(ProviderError) as e:
        client(handler).complete("s", [{"role": "user", "content": "x"}])
    assert e.value.kind == "auth" and KEY not in str(e.value) and e.value.provider == "openrouter"


def test_missing_key_is_an_auth_error_naming_the_variable_only(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    # The client falls back to the macOS Keychain: never let a key on this machine decide the test.
    monkeypatch.setattr("gpa_bench.llm.keychain_secret", lambda service: None)
    sent = []

    def no_network(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        raise AssertionError("this test must never make a network call")

    http = httpx.Client(transport=httpx.MockTransport(no_network))
    with pytest.raises(ProviderError, match="OPENROUTER_API_KEY is not set"):
        OpenRouterClient("m", client=http).complete("s", [{"role": "user", "content": "x"}])
    assert sent == []


def test_make_client_knows_openrouter(monkeypatch):
    monkeypatch.setenv("OPENROUTER_API_KEY", KEY)
    assert isinstance(make_client("openrouter", "qwen/x"), OpenRouterClient)


def test_max_tokens_is_an_agent_setting_and_the_manifest_records_it(monkeypatch, tmp_path):
    import json

    from gpa_bench.runner.agents import make_agent
    from gpa_bench.runner.run import RunConfig, run_all
    from gpa_bench.task import load_tasks

    monkeypatch.setenv("OPENROUTER_API_KEY", KEY)
    agent = make_agent("baseline_llm", "openrouter", "qwen/x", 60, 4000)
    assert (agent.max_steps, agent.max_tokens) == (60, 4000)
    assert (
        make_agent("baseline_llm", "openrouter", "qwen/x").max_tokens == 1500
    )  # the rc2/rc3 default
    ref = make_agent("reference")
    run_all(
        load_tasks("tasks/public/shopping")[:1],
        ref,
        1,
        "en",
        tmp_path,
        RunConfig(),
        log=lambda *a: None,
    )
    assert "agent_settings" not in json.loads(
        (tmp_path / "manifest.json").read_text()
    )  # only the LLM agent has them


def test_manifest_records_the_llm_agent_settings(tmp_path):
    import json

    from gpa_bench.llm import FakeLLM
    from gpa_bench.runner.run import RunConfig, run_all
    from gpa_bench.task import load_tasks

    agent = BaselineLLMAgent(FakeLLM(["I could not do it."] * 3, model="fake"), 7, 2500)
    run_all(
        load_tasks("tasks/public/shopping")[:1],
        agent,
        1,
        "en",
        tmp_path,
        RunConfig(),
        log=lambda *a: None,
    )
    m = json.loads((tmp_path / "manifest.json").read_text())
    assert m["agent_settings"] == {"max_steps": 7, "max_tokens": 2500}
