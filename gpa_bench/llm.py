"""One provider-agnostic LLM interface, used only by the user simulator and the baseline agent.

Keys come from environment variables (``ANTHROPIC_API_KEY``, ``OPENAI_API_KEY``) and are never
written to a file. ``FakeLLM`` is a scripted client for tests and CI (no network, no key).
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

import httpx

ANTHROPIC_URL = "https://api.anthropic.com/v1/messages"
# Models whose API rejects the ``temperature`` parameter ("`temperature` is deprecated for this
# model"). A name also matches dated snapshots, e.g. ``claude-sonnet-5-5-20261201``.
NO_TEMPERATURE_MODELS = ("claude-sonnet-5-5", "claude-opus-5-5", "claude-haiku-5-5")


def temperature_supported(model: str) -> bool:
    """False for models whose API rejects ``temperature`` (runs on them are not deterministic)."""
    return not model.startswith(NO_TEMPERATURE_MODELS)


class ProviderError(RuntimeError):
    """The model API failed: an error status (4xx/5xx), a timeout, a network or an auth problem.

    Never the agent's fault. ``status`` is the HTTP status (``None`` for timeouts and network
    errors), ``kind`` one of ``http``, ``timeout``, ``network``, ``auth``. The message holds the
    API's own error text and never a key or a request header.
    """

    def __init__(self, provider: str, kind: str, message: str, status: int | None = None):
        self.provider, self.kind, self.status, self.message = provider, kind, status, message
        where = f"HTTP {status}" if status else kind
        super().__init__(f"{provider} API error ({where}): {message}")

    @property
    def signature(self) -> str:
        """Identifies the same error again (ignores request ids)."""
        return f"{self.provider}:{self.kind}:{self.status}:{self.message[:120]}"

    def to_json(self) -> dict[str, Any]:
        """For the run record."""
        return {"provider": self.provider, "kind": self.kind, "status": self.status,
                "message": self.message, "signature": self.signature}  # fmt: skip


def _error_text(response: httpx.Response, key: str) -> str:
    """The API's error message (its JSON ``error`` object if there is one), with any key removed."""
    try:
        err = response.json().get("error", {})
        text = f"{err.get('type', 'error')}: {err.get('message', '')}" if err else response.text
    except ValueError:
        text = response.text
    return text.replace(key, "***")[:500]


def post_json(
    http: httpx.Client,
    provider: str,
    url: str,
    body: dict[str, Any],
    headers: dict[str, str],
    key: str,
) -> dict[str, Any]:
    """POST and return the JSON, turning every failure into a :class:`ProviderError`."""
    try:
        r = http.post(url, json=body, headers=headers)
    except httpx.TimeoutException as exc:
        raise ProviderError(
            provider, "timeout", f"{type(exc).__name__}: no answer in time"
        ) from None
    except httpx.HTTPError as exc:
        raise ProviderError(
            provider, "network", f"{type(exc).__name__}: {str(exc)[:200]}".replace(key, "***")
        ) from None  # noqa: E501
    if r.status_code >= 400:
        kind = "auth" if r.status_code in (401, 403) else "http"
        raise ProviderError(provider, kind, _error_text(r, key), r.status_code)
    return r.json()


EPHEMERAL = {"type": "ephemeral"}
OPENAI_URL = "https://api.openai.com/v1/chat/completions"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
MALFORMED_KEY = "__malformed_arguments__"  # a ToolCall whose arguments could not be read carries the raw text here


@dataclass
class ToolCall:
    """A tool call requested by the model."""

    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class Usage:
    """Token usage of one call."""

    input_tokens: int = (
        0  # input tokens billed at the full price (not read from or written to a cache)
    )
    output_tokens: int = 0
    cache_read_tokens: int = 0  # prompt-cache reads (billed at 0.1x the input price)
    cache_write_tokens: int = 0  # prompt-cache writes (billed at 1.25x the input price)
    malformed_tool_calls: int = (
        0  # tool calls whose arguments were not a JSON object (a count, not tokens)
    )
    truncated_responses: int = (
        0  # replies that stopped at the max_tokens limit (finish_reason "length")
    )
    empty_turns: int = 0  # replies with neither text nor a tool call

    def __add__(self, other: Usage) -> Usage:
        return Usage(
            self.input_tokens + other.input_tokens,
            self.output_tokens + other.output_tokens,
            self.cache_read_tokens + other.cache_read_tokens,
            self.cache_write_tokens + other.cache_write_tokens,
            self.malformed_tool_calls + other.malformed_tool_calls,
            self.truncated_responses + other.truncated_responses,
            self.empty_turns + other.empty_turns,
        )

    @property
    def all_input(self) -> int:
        """Every input token the model processed, cached or not."""
        return self.input_tokens + self.cache_read_tokens + self.cache_write_tokens

    @property
    def total(self) -> int:
        """Input (cached or not) plus output tokens."""
        return self.all_input + self.output_tokens


@dataclass
class LLMResponse:
    """The model's answer: text, tool calls and token usage."""

    text: str = ""
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: Usage = field(default_factory=Usage)


@dataclass
class ToolSpec:
    """A tool the model may call (JSON-schema parameters)."""

    name: str
    description: str
    parameters: dict[str, Any]


# Messages are plain dicts:
#   {"role": "user", "content": "..."}
#   {"role": "assistant", "content": "...", "tool_calls": [ToolCall, ...]}
#   {"role": "tool", "tool_call_id": "...", "content": "..."}
Message = dict[str, Any]


class LLMClient(Protocol):
    """What the simulator and the baseline agent need from a model."""

    model: str

    def complete(
        self,
        system: str,
        messages: list[Message],
        tools: list[ToolSpec] | None = None,
        temperature: float = 0.0,
        seed: int | None = None,
        max_tokens: int = 1024,
    ) -> LLMResponse:
        """Return the model's next message."""
        ...


class AnthropicClient:
    """Anthropic Messages API over HTTPS (no SDK dependency)."""

    def __init__(
        self,
        model: str,
        api_key: str | None = None,
        client: httpx.Client | None = None,
        extra_body: dict[str, Any] | None = None,
        cache: bool = False,
    ):
        self.model = model
        self.cache = cache  # Anthropic prompt caching: system, tools and the conversation prefix
        self._key = api_key or os.environ.get("ANTHROPIC_API_KEY")
        self._http = client or httpx.Client(timeout=120)
        self._extra = dict(extra_body or {})  # request fields every call carries (e.g. effort)

    def complete(self, system, messages, tools=None, temperature=0.0, seed=None, max_tokens=1024):
        if not self._key:
            raise ProviderError("anthropic", "auth", "ANTHROPIC_API_KEY is not set")
        body: dict[str, Any] = {
            "model": self.model,
            "max_tokens": max_tokens,
            "system": system,
            "messages": self._messages(messages),
            **self._extra,
        }
        if self.cache:
            body["system"] = [{"type": "text", "text": system, "cache_control": EPHEMERAL}]
            self._mark_last_block(body["messages"])
        if temperature_supported(self.model):  # some models reject the parameter outright
            body["temperature"] = temperature
        if tools:
            body["tools"] = [
                {"name": t.name, "description": t.description, "input_schema": t.parameters}
                for t in tools
            ]
            if self.cache:
                body["tools"][-1]["cache_control"] = EPHEMERAL
        data = post_json(
            self._http,
            "anthropic",
            ANTHROPIC_URL,
            body,
            {"x-api-key": self._key, "anthropic-version": "2023-06-01"},
            self._key,
        )
        text = "".join(b.get("text", "") for b in data["content"] if b["type"] == "text")
        calls = [
            ToolCall(b["id"], b["name"], b.get("input", {}))
            for b in data["content"]
            if b["type"] == "tool_use"
        ]
        u = data.get("usage", {})
        return LLMResponse(
            text,
            calls,
            Usage(
                u.get("input_tokens", 0),
                u.get("output_tokens", 0),
                u.get("cache_read_input_tokens", 0) or 0,
                u.get("cache_creation_input_tokens", 0) or 0,
                truncated_responses=int(data.get("stop_reason") == "max_tokens"),
            ),
        )

    @staticmethod
    def _mark_last_block(messages: list[dict[str, Any]]) -> None:
        """Put the cache breakpoint on the last content block: the whole conversation so far is a
        cached prefix for the next step (a longer prefix is found by the API's own look-back)."""
        last = messages[-1]
        if isinstance(last["content"], str):
            last["content"] = [{"type": "text", "text": last["content"]}]
        if last["content"]:
            last["content"][-1] = {**last["content"][-1], "cache_control": EPHEMERAL}

    @staticmethod
    def _messages(messages: list[Message]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for m in messages:
            if m["role"] == "tool":
                block = {
                    "type": "tool_result",
                    "tool_use_id": m["tool_call_id"],
                    "content": m["content"],
                }
                if out and out[-1]["role"] == "user" and isinstance(out[-1]["content"], list):
                    out[-1]["content"].append(block)
                else:
                    out.append({"role": "user", "content": [block]})
            elif m["role"] == "assistant":
                blocks: list[dict[str, Any]] = []
                if m.get("content"):
                    blocks.append({"type": "text", "text": m["content"]})
                for c in m.get("tool_calls", []):
                    blocks.append(
                        {"type": "tool_use", "id": c.id, "name": c.name, "input": c.arguments}
                    )
                out.append({"role": "assistant", "content": blocks})
            else:
                out.append({"role": "user", "content": m["content"]})
        return out


class OpenAIClient:
    """OpenAI Chat Completions API over HTTPS (no SDK dependency)."""

    provider = "openai"
    url = OPENAI_URL
    key_env = "OPENAI_API_KEY"

    def __init__(self, model: str, api_key: str | None = None, client: httpx.Client | None = None):
        self.model = model
        self._key = api_key or os.environ.get(self.key_env)
        self._http = client or httpx.Client(timeout=120)

    def complete(self, system, messages, tools=None, temperature=0.0, seed=None, max_tokens=1024):
        if not self._key:
            raise ProviderError(self.provider, "auth", f"{self.key_env} is not set")
        msgs: list[dict[str, Any]] = [{"role": "system", "content": system}]
        for m in messages:
            if m["role"] == "assistant" and m.get("tool_calls"):
                msgs.append(
                    {
                        "role": "assistant",
                        "content": m.get("content") or None,
                        "tool_calls": [
                            {
                                "id": c.id,
                                "type": "function",
                                "function": {"name": c.name, "arguments": json.dumps(c.arguments)},
                            }
                            for c in m["tool_calls"]
                        ],
                    }
                )
            elif m["role"] == "tool":
                msgs.append(
                    {"role": "tool", "tool_call_id": m["tool_call_id"], "content": m["content"]}
                )
            else:
                msgs.append({"role": m["role"], "content": m["content"]})
        body: dict[str, Any] = {
            "model": self.model,
            "messages": msgs,
            "temperature": temperature,
            "max_completion_tokens": max_tokens,
        }
        if seed is not None:
            body["seed"] = seed
        if tools:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.parameters,
                    },
                }
                for t in tools
            ]
        self._shape_body(body)
        data = post_json(
            self._http,
            self.provider,
            self.url,
            body,
            {"Authorization": f"Bearer {self._key}"},
            self._key,
        )
        msg = data["choices"][0]["message"]
        calls, malformed = self._parse_calls(msg.get("tool_calls") or [])
        u = data.get("usage", {})
        return LLMResponse(
            msg.get("content") or "",
            calls,
            Usage(
                u.get("prompt_tokens", 0),
                u.get("completion_tokens", 0),
                malformed_tool_calls=malformed,
                truncated_responses=int(data["choices"][0].get("finish_reason") == "length"),
            ),
        )

    def _shape_body(self, body: dict[str, Any]) -> None:
        """Hook for OpenAI-compatible providers (extra request fields)."""

    def _parse_calls(self, raw: list[dict[str, Any]]) -> tuple[list[ToolCall], int]:
        return [
            ToolCall(c["id"], c["function"]["name"], json.loads(c["function"]["arguments"] or "{}"))
            for c in raw
        ], 0


class OpenRouterClient(OpenAIClient):
    """OpenRouter (OpenAI-compatible). Open-weight models are served by several third-party hosts, so
    every request sets ``provider.data_collection = "deny"`` (only hosts that do not keep or train on the
    prompts) and ``require_parameters`` (only hosts that support the tools parameter). The key comes
    from ``OPENROUTER_API_KEY``. A tool call whose arguments are not a JSON object is **not** a provider
    error: it is passed on marked malformed (the agent tells the model, the run goes on, and the
    count is in the run record) because it is the model's failure."""

    provider = "openrouter"
    url = OPENROUTER_URL
    key_env = "OPENROUTER_API_KEY"

    def __init__(self, model: str, api_key: str | None = None, client: httpx.Client | None = None):
        super().__init__(model, api_key, client)
        self._key = self._key or keychain_secret(OPENROUTER_KEYCHAIN)

    def _shape_body(self, body: dict[str, Any]) -> None:
        body["max_tokens"] = body.pop("max_completion_tokens")
        body["provider"] = {"data_collection": "deny", "require_parameters": True}

    def _parse_calls(self, raw: list[dict[str, Any]]) -> tuple[list[ToolCall], int]:
        calls, malformed = [], 0
        for i, c in enumerate(raw):
            fn = c.get("function") or {}
            text = fn.get("arguments")
            args: Any
            try:
                args = json.loads(text) if isinstance(text, str) and text.strip() else (text or {})
            except json.JSONDecodeError:
                args = None
            if not isinstance(args, dict):
                malformed += 1
                args = {MALFORMED_KEY: str(text)[:200]}
            calls.append(ToolCall(c.get("id") or f"call_{i}", fn.get("name") or "", args))
        return calls, malformed


OPENROUTER_KEYCHAIN = "gpa-bench-openrouter-key"
OPENROUTER_MODELS_URL = "https://openrouter.ai/api/v1/models"


def keychain_secret(service: str) -> str | None:
    """A secret from the macOS Keychain (never printed or logged), or None."""
    if sys.platform != "darwin":
        return None
    r = subprocess.run(["security", "find-generic-password", "-s", service, "-w"],
                       capture_output=True, text=True, check=False)  # fmt: skip
    return r.stdout.strip() or None if r.returncode == 0 else None


def openrouter_prices(model: str, client: httpx.Client | None = None) -> tuple[float, float]:
    """USD per million tokens (input, output) of an OpenRouter model, from its public models API."""
    http = client or httpx.Client(timeout=60)
    try:
        data = http.get(OPENROUTER_MODELS_URL).json()["data"]
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        raise ProviderError(
            "openrouter", "network", f"could not read the models API: {exc}"
        ) from exc
    for m in data:
        if m.get("id") == model:
            pr = m.get("pricing") or {}
            return float(pr["prompt"]) * 1e6, float(pr["completion"]) * 1e6
    raise ProviderError(
        "openrouter", "bad_request", f"`{model}` is not in the OpenRouter models list"
    )


OLLAMA_URL = "http://127.0.0.1:11434"


class OllamaClient:
    """A local Ollama server (native ``/api/chat``): no key, no network beyond loopback, no cost.

    ``think=False`` turns a reasoning model's thinking off (faster, and the reply is the answer
    only); ``json_mode`` asks for a JSON object. Both are part of how the judge is configured and
    are recorded in the run manifest. ``model_revision`` is the digest of the installed model, so a
    re-pulled model under the same tag shows up as a different judge.
    """

    def __init__(
        self,
        model: str,
        base_url: str | None = None,
        client: httpx.Client | None = None,
        think: bool = False,
        json_mode: bool = False,
        num_ctx: int = 8192,
    ):
        self.model = model
        self.base_url = (base_url or os.environ.get("OLLAMA_HOST") or OLLAMA_URL).rstrip("/")
        if not self.base_url.startswith("http"):
            self.base_url = f"http://{self.base_url}"
        self._http = client or httpx.Client(timeout=httpx.Timeout(600, connect=5))
        self.think, self.json_mode, self.num_ctx = think, json_mode, num_ctx
        self._revision: str | None = None

    @property
    def model_revision(self) -> str:
        """The installed model's digest (first 12 hex digits), or ``unknown``."""
        if self._revision is None:
            try:
                tags = self._http.get(f"{self.base_url}/api/tags", timeout=10).json()
                found = [m for m in tags.get("models", []) if self.model in (m["name"], m["model"])]
                self._revision = found[0]["digest"][:12] if found else "unknown"
            except (httpx.HTTPError, ValueError, KeyError):
                self._revision = "unknown"
        return self._revision

    def complete(self, system, messages, tools=None, temperature=0.0, seed=None, max_tokens=1024):
        if tools:
            raise ValueError("OllamaClient is for the judge: it does not take tools")
        msgs = [{"role": "system", "content": system}]
        msgs += [{"role": m["role"], "content": m["content"]} for m in messages]
        options: dict[str, Any] = {"temperature": temperature, "num_predict": max_tokens,
                                   "num_ctx": self.num_ctx}  # fmt: skip
        if seed is not None:
            options["seed"] = seed
        body: dict[str, Any] = {"model": self.model, "messages": msgs, "stream": False,
                                "think": self.think, "options": options}  # fmt: skip
        if self.json_mode:
            body["format"] = "json"
        data = post_json(self._http, "ollama", f"{self.base_url}/api/chat", body, {}, "")
        text = (data.get("message") or {}).get("content", "")
        return LLMResponse(
            text, [], Usage(data.get("prompt_eval_count", 0), data.get("eval_count", 0))
        )


class FakeLLM:
    """Scripted client for tests and CI: each call returns the next scripted response.

    ``script`` items are ``LLMResponse`` objects, strings (text only) or callables that receive
    ``(system, messages)``. Every call is recorded in ``calls``.
    """

    def __init__(self, script: list[Any], model: str = "fake-model") -> None:
        self.model = model
        self._script = list(script)
        self.calls: list[dict[str, Any]] = []

    def complete(self, system, messages, tools=None, temperature=0.0, seed=None, max_tokens=1024):
        self.calls.append(
            {
                "system": system,
                "messages": list(messages),
                "tools": tools,
                "temperature": temperature,
                "seed": seed,
            }  # fmt: skip
        )
        if not self._script:
            raise RuntimeError("FakeLLM script exhausted")
        item = self._script.pop(0)
        if callable(item):
            item = item(system, messages)
        if isinstance(item, str):
            item = LLMResponse(item, [], Usage(10, 5))
        return item


def make_client(provider: str, model: str, cache: bool = False) -> LLMClient:
    """Build a client for ``provider`` (``anthropic``, ``openai`` or the local ``ollama``)."""
    factories: dict[str, Callable[[str], LLMClient]] = {
        "anthropic": AnthropicClient,
        "openai": OpenAIClient,
        "openrouter": OpenRouterClient,
        "ollama": OllamaClient,
    }
    if provider not in factories:
        raise ValueError(f"unknown provider `{provider}`; choose from {sorted(factories)}")
    if provider == "anthropic":
        return AnthropicClient(model, cache=cache)
    return factories[provider](model)
