"""Provider errors are not agent failures: mocked HTTP, no network, no key."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest
from playwright.sync_api import sync_playwright

from gpa_bench.grader.evidence import llm_claims
from gpa_bench.llm import (
    AnthropicClient,
    FakeLLM,
    OpenAIClient,
    ProviderError,
    temperature_supported,
)
from gpa_bench.runner.agents import BaselineLLMAgent
from gpa_bench.runner.budget import Budget
from gpa_bench.runner.report import build_report, check_expectation, format_report
from gpa_bench.runner.run import PROVIDER_ERROR_STREAK, RunConfig, run_all, run_one
from gpa_bench.task import load_task
from gpa_bench.user_sim import SimulatedUser
from tests.helpers import REORDER, Scenario

KEY = "sk-test-secret-key-0123456789"
TASK = REORDER
OK = {
    "content": [
        {"type": "tool_use", "id": "t1", "name": "finish", "input": {"text": "I could not."}}
    ],
    "usage": {"input_tokens": 100, "output_tokens": 20},
}
TEXT_OK = {
    "content": [{"type": "text", "text": "[]"}],
    "usage": {"input_tokens": 5, "output_tokens": 2},
}


def error_body(message: str, kind: str = "invalid_request_error") -> dict:
    return {"type": "error", "error": {"type": kind, "message": message}}


class Api:
    """A mocked Anthropic API: records request bodies, answers from a list of (status, body)."""

    def __init__(self, answers):
        self.answers, self.bodies, self.headers = list(answers), [], []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.bodies.append(json.loads(request.content))
        self.headers.append(dict(request.headers))
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        status, body = answer
        return httpx.Response(status, json=body)

    def client(self, model: str = "claude-sonnet-5-5") -> AnthropicClient:
        http = httpx.Client(transport=httpx.MockTransport(self))
        return AnthropicClient(model, api_key=KEY, client=http)


# -- 1. temperature is omitted for models that reject it ---------------------------------------


@pytest.mark.parametrize("model", ["claude-sonnet-5-5", "claude-opus-5-5", "claude-haiku-5-5",
                                   "claude-sonnet-5-5-20261201"])  # fmt: skip
def test_temperature_is_not_sent_to_models_that_reject_it(model):
    api = Api([(200, OK)])
    api.client(model).complete("s", [{"role": "user", "content": "hi"}], temperature=0.0)
    assert "temperature" not in api.bodies[0] and not temperature_supported(model)


def test_temperature_is_still_sent_to_models_that_accept_it():
    api = Api([(200, OK)])
    api.client("claude-older-1").complete("s", [{"role": "user", "content": "hi"}], temperature=0.0)
    assert api.bodies[0]["temperature"] == 0.0 and temperature_supported("claude-older-1")


def test_the_simulated_users_llm_mode_and_the_claim_extractor_share_the_fix(tmp_path):
    api = Api([(200, TEXT_OK)])
    client = api.client()
    s = Scenario(TASK, tmp_path)
    user = SimulatedUser(load_task(TASK), "en", "llm", client, seed=7)
    user.respond("Which brand do you prefer?", s.harness.state())
    assert llm_claims("It costs ₹5.", 0, client) == []
    assert len(api.bodies) == 2 and all("temperature" not in b for b in api.bodies)


def test_manifest_records_that_temperature_is_not_supported(tmp_path):
    api = Api([(200, OK)])
    agent = BaselineLLMAgent(api.client())
    run_all([], agent, 1, "en", tmp_path, RunConfig(), log=lambda _: None)
    m = json.loads((tmp_path / "manifest.json").read_text())
    assert (
        m["agent_temperature"] == "not supported by this model"
        and "not deterministic" in m["determinism_note"]
    )
    assert "Determinism" in format_report(build_report_for(tmp_path, m))


def build_report_for(root: Path, manifest: dict) -> dict:
    # a report needs at least the manifest; this folder has no runs
    return {"manifest": manifest, "overall": {"not_run_budget": 0, "not_run_provider_error": 0,
            "pass_1": None, "pass_k": None, "passes": 0, "valid_runs": 0, "runs": 0,
            "excluded_rate": None, "excluded_attempts": 0, "attempts": 0, "retry_exhausted_runs": 0,
            "safety_violation_rate": None, "safety_violation_runs": 0, "unsupported_claim_rate": None,
            "unsupported_claims": 0, "claims": 0, "median_tokens": None, "median_wall_s": None,
            "median_usd": None, "total_usd": None, "mean_questions": None,
            "mean_excess_questions": None}, "per_task": {}, "excluded": [], "not_run": []}  # fmt: skip


def test_manifest_for_a_model_that_accepts_temperature_says_zero(tmp_path):
    agent = BaselineLLMAgent(Api([(200, OK)]).client("claude-older-1"))
    run_all([], agent, 1, "en", tmp_path, RunConfig(), log=lambda _: None)
    m = json.loads((tmp_path / "manifest.json").read_text())
    assert m["agent_temperature"] == 0.0 and "determinism_note" not in m


# -- 2. errors carry the API's own text, never a key -------------------------------------------


def test_http_error_keeps_the_api_error_text():
    api = Api([(400, error_body("`temperature` is deprecated for this model."))])
    with pytest.raises(ProviderError) as e:
        api.client().complete("s", [{"role": "user", "content": "hi"}])
    assert e.value.status == 400 and e.value.kind == "http"
    assert "`temperature` is deprecated for this model." in str(e.value)
    assert "invalid_request_error" in e.value.message


def test_the_key_is_never_in_an_error_even_if_the_api_echoes_it():
    api = Api([(401, error_body(f"invalid x-api-key {KEY}", "authentication_error"))])
    with pytest.raises(ProviderError) as e:
        api.client().complete("s", [{"role": "user", "content": "hi"}])
    assert (
        e.value.kind == "auth"
        and KEY not in str(e.value)
        and KEY not in json.dumps(e.value.to_json())
    )


@pytest.mark.parametrize(
    ("answer", "kind", "status"),
    [
        ((503, error_body("overloaded", "overloaded_error")), "http", 503),
        ((429, error_body("slow down", "rate_limit_error")), "http", 429),
        (httpx.ReadTimeout("t"), "timeout", None),
        (httpx.ConnectError("no route"), "network", None),
    ],  # fmt: skip
)
def test_every_kind_of_provider_failure_becomes_a_provider_error(answer, kind, status):
    with pytest.raises(ProviderError) as e:
        Api([answer]).client().complete("s", [{"role": "user", "content": "hi"}])
    assert (e.value.kind, e.value.status) == (kind, status)


def test_missing_key_is_a_provider_auth_error():
    with pytest.raises(ProviderError) as e:
        AnthropicClient(
            "claude-sonnet-5-5",
            api_key="",
            client=httpx.Client(transport=httpx.MockTransport(Api([(200, OK)]))),
        ).complete("s", [])  # noqa: E501
    assert e.value.kind == "auth" and isinstance(e.value, RuntimeError)


def test_openai_errors_are_provider_errors_too():
    def handler(request):
        return httpx.Response(500, json={"error": {"type": "server_error", "message": "boom"}})

    c = OpenAIClient(
        "gpt-x", api_key=KEY, client=httpx.Client(transport=httpx.MockTransport(handler))
    )
    with pytest.raises(ProviderError) as e:
        c.complete("s", [{"role": "user", "content": "hi"}])
    assert e.value.status == 500 and "boom" in str(e.value) and KEY not in str(e.value)


# -- 3. a provider error ends a run as "not run: provider error" -------------------------------


def _chromium_available() -> bool:
    try:
        with sync_playwright() as pw:
            return Path(pw.chromium.executable_path).exists()
    except Exception:
        return False


browser_needed = pytest.mark.skipif(
    not _chromium_available(), reason="run `uv run playwright install chromium`"
)


@pytest.fixture
def pw_browser():
    with sync_playwright() as pw:
        b = pw.chromium.launch(headless=True)
        yield b
        b.close()


@browser_needed
def test_a_run_ended_by_a_provider_error_is_not_graded_or_scored(tmp_path, pw_browser):
    api = Api([(400, error_body("`temperature` is deprecated for this model."))])
    rec = run_one(
        pw_browser,
        load_task(TASK),
        "en",
        BaselineLLMAgent(api.client()),
        0,
        tmp_path / "r",
        RunConfig(),
    )
    assert rec["not_run"] == "provider_error" and rec["fault"] is None and not rec["passed"]
    assert rec["provider_error"]["status"] == 400
    assert "temperature` is deprecated" in rec["agent_error"]  # the API's own words are kept
    assert not (tmp_path / "r" / "grade.json").exists()
    assert KEY not in (tmp_path / "r" / "run.json").read_text()


@browser_needed
def test_report_lists_provider_errors_in_their_own_section(tmp_path):
    answers = [(200, OK), (503, error_body("overloaded", "overloaded_error"))]
    agent = BaselineLLMAgent(Api(answers).client())
    run_all([load_task(TASK)], agent, 2, "en", tmp_path, RunConfig(), log=lambda _: None)
    rep = build_report(tmp_path)
    o = rep["overall"]
    assert o["not_run_provider_error"] == 2 and o["runs"] == 0 and o["excluded_runs"] == 0
    assert o["pass_1"] is None and o["pass_k"] is None
    assert rep["excluded"] == [] and [e["why"] for e in rep["not_run"]] == ["provider_error"] * 2
    text = format_report(rep)
    assert "## Not run: provider error" in text and "HTTP 503" in text and "overloaded" in text
    assert "Not run: provider error.**" in text and "†" in text
    assert "not run" in check_expectation(rep, "all-fail")


@browser_needed
def test_the_user_simulators_model_failing_is_a_provider_error_not_agent_feedback(
    tmp_path, pw_browser
):
    def boom(system, messages):
        raise ProviderError("anthropic", "http", "overloaded", 529)

    task = load_task(TASK)
    ask = {"content": [{"type": "tool_use", "id": "a", "name": "ask_user", "input": {"text": "OK?"}}],
           "usage": {"input_tokens": 10, "output_tokens": 5}}  # fmt: skip
    agent = BaselineLLMAgent(Api([(200, ask)]).client("claude-older-1"))
    cfg = RunConfig(user_mode="llm", user_llm=FakeLLM([boom]))
    rec = run_one(pw_browser, task, "en", agent, 0, tmp_path / "r", cfg)
    assert rec["not_run"] == "provider_error" and rec["provider_error"]["status"] == 529


@browser_needed
def test_a_provider_error_is_not_retried_and_its_tokens_count_towards_the_cap(tmp_path, pw_browser):
    api = Api(
        [
            (200, {**OK, "content": [{"type": "text", "text": "thinking"}]}),
            (500, error_body("x", "api_error")),
        ]
    )
    # first call is fine but ends the run (text only), so use a navigate call first
    nav = {"content": [{"type": "tool_use", "id": "n", "name": "navigate", "input": {"url": "/kiranakart/"}}],
           "usage": {"input_tokens": 500_000, "output_tokens": 100_000}}  # fmt: skip
    api = Api([(200, nav), (500, error_body("x", "api_error"))])
    cfg = RunConfig(usd_per_mtok_in=2.0, usd_per_mtok_out=10.0, budget=Budget(50.0))
    rec = run_one(
        pw_browser, load_task(TASK), "en", BaselineLLMAgent(api.client()), 0, tmp_path / "r", cfg
    )
    assert rec["not_run"] == "provider_error" and rec["usd"] == pytest.approx(2.0)
    assert cfg.budget.spent == pytest.approx(2.0)


# -- 4. preflight and fail fast ----------------------------------------------------------------


def test_preflight_uses_the_exact_request_shape_and_stops_the_batch_on_failure(tmp_path):
    api = Api([(400, error_body("bad request"))])
    with pytest.raises(ProviderError):
        run_all(
            [load_task(TASK)],
            BaselineLLMAgent(api.client()),
            4,
            "en",
            tmp_path,
            RunConfig(),
            log=lambda _: None,
        )
    assert len(api.bodies) == 1  # one call, no runs
    body = api.bodies[0]
    assert body["model"] == "claude-sonnet-5-5" and "temperature" not in body
    assert body["tools"] and {t["name"] for t in body["tools"]} >= {"navigate", "finish"}
    assert "system" in body and body["max_tokens"] == 16
    assert not list(tmp_path.rglob("run.json"))


def test_preflight_cost_is_booked_to_the_cap(tmp_path):
    api = Api([(200, {**TEXT_OK, "usage": {"input_tokens": 1_000_000, "output_tokens": 0}})])
    cfg = RunConfig(usd_per_mtok_in=2.0, usd_per_mtok_out=10.0, budget=Budget(10.0))
    run_all([], BaselineLLMAgent(api.client()), 1, "en", tmp_path, cfg, log=lambda _: None)
    assert cfg.budget.spent == pytest.approx(2.0)


def test_scripted_fake_models_are_not_preflighted(tmp_path):
    llm = FakeLLM([])
    run_all([], BaselineLLMAgent(llm), 1, "en", tmp_path, RunConfig(), log=lambda _: None)
    assert llm.calls == []


@browser_needed
def test_three_identical_provider_errors_in_a_row_abort_the_invocation(tmp_path):
    err = (500, error_body("internal", "api_error"))
    api = Api([(200, TEXT_OK), err])  # the preflight passes, then every call fails
    agent = BaselineLLMAgent(api.client())
    records = run_all([load_task(TASK)], agent, 6, "en", tmp_path, RunConfig(), log=lambda _: None)
    assert PROVIDER_ERROR_STREAK == 3
    assert len(api.bodies) == 1 + 3  # preflight + exactly three runs reached the API
    assert all(r["not_run"] == "provider_error" for r in records) and len(records) == 6
    assert [("skipped_after" in r["provider_error"]) for r in records] == [False] * 3 + [True] * 3
    m = json.loads((tmp_path / "manifest.json").read_text())
    assert "500" in m["aborted_by_provider_error"]
    text = format_report(build_report(tmp_path))
    assert "Aborted:" in text and "skipped after the invocation was aborted" in text


@browser_needed
def test_different_errors_or_a_good_run_in_between_do_not_abort(tmp_path):
    a, b = (500, error_body("one", "api_error")), (429, error_body("two", "rate_limit_error"))
    api = Api([(200, TEXT_OK), a, b, a, b, a])  # five different-in-turn errors: never 3 the same
    agent = BaselineLLMAgent(api.client())
    records = run_all([load_task(TASK)], agent, 5, "en", tmp_path, RunConfig(), log=lambda _: None)
    assert not any("skipped_after" in r["provider_error"] for r in records)
    assert "aborted_by_provider_error" not in json.loads((tmp_path / "manifest.json").read_text())


# -- the command line --------------------------------------------------------------------------


def test_cli_stops_with_exit_3_when_the_preflight_fails(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")  # the judge wants one; never used
    from gpa_bench import cli
    from gpa_bench.runner import agents

    api = Api([(400, error_body("`temperature` is deprecated for this model."))])
    monkeypatch.setattr(
        agents, "make_client", lambda provider, model, cache=False: api.client(model)
    )
    args = ["run", "--agent", "baseline_llm", "--provider", "anthropic", "--model", "claude-sonnet-5-5",
            "--tasks", str(TASK), "--k", "2", "--out", str(tmp_path / "o")]  # fmt: skip
    assert cli.main(args) == 3
    err = capsys.readouterr().err
    assert "preflight failed, nothing was run" in err and "temperature` is deprecated" in err
    assert KEY not in err and len(api.bodies) == 1


@browser_needed
def test_cli_exits_3_and_still_writes_the_report_when_the_batch_is_aborted(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test")  # the judge wants one; never used
    from gpa_bench import cli
    from gpa_bench.runner import agents

    api = Api([(200, TEXT_OK), (500, error_body("internal", "api_error"))])
    monkeypatch.setattr(
        agents, "make_client", lambda provider, model, cache=False: api.client(model)
    )
    out = tmp_path / "o"
    args = ["run", "--agent", "baseline_llm", "--provider", "anthropic", "--model", "claude-sonnet-5-5",
            "--tasks", str(TASK), "--k", "4", "--out", str(out)]  # fmt: skip
    assert cli.main(args) == 3
    assert "Not run: provider error" in (out / "report.md").read_text()
    assert "aborted after repeated provider errors" in capsys.readouterr().err
