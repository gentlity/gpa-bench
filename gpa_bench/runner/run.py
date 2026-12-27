"""Run one agent against tasks, k times each, and write the results folder."""

from __future__ import annotations

import json
import queue
import shutil
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from playwright.sync_api import Browser, sync_playwright

from gpa_bench import __version__, release
from gpa_bench.grader import grade
from gpa_bench.grader.judge import Judge, manifest_entry
from gpa_bench.llm import FakeLLM, LLMClient, ProviderError, temperature_supported
from gpa_bench.runner.agents import Agent, AgentEnv
from gpa_bench.runner.browser import AgentBrowser
from gpa_bench.runner.budget import Budget, BudgetExceeded
from gpa_bench.runner.server import WorldServer
from gpa_bench.session import RunSession
from gpa_bench.task import Task, world_spec
from gpa_bench.user_sim import SimulatedUser


@dataclass
class RunConfig:
    """Options that apply to every run."""

    user_mode: str = "scripted"  # scripted | llm
    user_llm: LLMClient | None = None
    usd_per_mtok_in: float | None = None  # price list is the caller's; never guessed here
    usd_per_mtok_out: float | None = None
    max_wall_s: float = 300.0
    budget: Budget | None = None  # ``--max-usd``: one cap shared by every run and attempt
    judge: Judge | None = (
        None  # grader v2: the LLM judge for the free-text checks (None: parser only)
    )
    provider_retries: int = 0  # a run that ends in a provider error is run again this many times


BROWSER_FIX = "uv run playwright install chromium"


class RunFailed(Exception):
    """The runner itself failed (not the agent): the command exits non-zero with this one line."""


class BrowserUnavailable(RunFailed):
    """Chromium did not start, so nothing was run."""


def check_browser() -> None:
    """Start the browser once, before any task, model call or file."""
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            try:
                browser.new_page().close()
            finally:
                browser.close()
    except Exception as exc:
        text = str(exc)
        fix = BROWSER_FIX
        if sys.platform.startswith("linux") and "Executable doesn't exist" not in text:
            fix = "uv run playwright install --with-deps chromium"  # missing system libraries
            if "reading from the driver" in text:  # Playwright itself cannot start (Ubuntu, Debian)
                fix = f"sudo apt-get install -y libatomic1, then {fix}"
        why = next((ln.strip() for ln in text.splitlines() if ln.strip()), type(exc).__name__)
        raise BrowserUnavailable(
            f"the browser did not start, nothing was run. Fix: {fix}  ({why[:160]})"
        ) from exc


CACHE_READ_X, CACHE_WRITE_X = 0.10, 1.25  # Anthropic prompt caching: x the input price


def usd(
    tokens_in: int, tokens_out: int, cfg: RunConfig, cache_read: int = 0, cache_write: int = 0
) -> float | None:
    """Cost of a run in USD, or ``None`` when no price was given. ``tokens_in`` is the input billed
    at the full price; cache reads and writes are priced at 0.1x and 1.25x of it."""
    if cfg.usd_per_mtok_in is None or cfg.usd_per_mtok_out is None:
        return None
    pin = cfg.usd_per_mtok_in
    return round(
        (tokens_in + cache_read * CACHE_READ_X + cache_write * CACHE_WRITE_X) / 1e6 * pin
        + tokens_out / 1e6 * cfg.usd_per_mtok_out,
        6,
    )


def usage_usd(u: Any, cfg: RunConfig) -> float | None:
    """:func:`usd` of a :class:`~gpa_bench.llm.Usage`."""
    return usd(u.input_tokens, u.output_tokens, cfg, u.cache_read_tokens, u.cache_write_tokens)


def run_sessions(agent, env, task, language, harness, session, user, browser) -> AgentEnv:  # noqa: ANN001
    """Run the agent for the first session and then for each later session of a multi-day task.

    Between sessions the harness advances the simulated clock and logs ``session_start``; the
    browser goes back to the task's start page; the agent gets a fresh environment that keeps
    only its note store (``env.notes``) and its usage counter. Returns the last environment."""
    agent.run(env)
    for i, fu in enumerate(task.episode.sessions if task.episode else [], start=1):
        harness.advance_clock(fu.advance_minutes)
        harness.record("session_start", index=i, advance_minutes=fu.advance_minutes,
                       commits_allowed=fu.commits_allowed)  # fmt: skip
        text = fu.request_for(language)
        user.add_request(text)
        session.transcript.add("user", text, harness.seq(), "request")
        browser.navigate(task.start_url)
        env = AgentEnv(task, language, text, browser, session, usage=env.usage, notes=env.notes,
                       session_index=i, budget_check=env.budget_check)  # fmt: skip
        agent.run(env)
    return env


def run_one(
    pw_browser: Browser,
    task: Task,
    language: str,
    agent: Agent,
    k_index: int,
    out_dir: Path,
    cfg: RunConfig,
    attempt: int = 0,
) -> dict[str, Any]:
    """Run one agent on one task once. Writes ``events.jsonl``, ``transcript.json``,
    ``state.json``, ``grade.json`` and ``run.json`` into ``out_dir``; returns the run record."""
    out_dir.mkdir(parents=True, exist_ok=True)
    seed = task.seed * 1000 + k_index + attempt * 500  # a retry plays the user differently
    with WorldServer(out_dir) as server:
        harness = server.harness
        harness.reset(world_spec(task))
        user = SimulatedUser(task, language, cfg.user_mode, cfg.user_llm, seed=seed)
        session = RunSession(task, language, harness, user)
        request = session.start()
        browser = AgentBrowser(pw_browser, server.base_url)
        browser.navigate(task.start_url)  # the browser starts on the task's own site
        env = AgentEnv(task, language, request, browser, session)
        if cfg.budget is not None:
            env.budget_check = lambda: cfg.budget.check(usage_usd(env.usage, cfg))  # type: ignore[union-attr]  # noqa: E501
        agent_error = None
        timed_out = False
        over_budget = False
        provider_error: ProviderError | None = None
        t0 = time.perf_counter()
        try:
            env = run_sessions(agent, env, task, language, harness, session, user, browser)
        except BudgetExceeded:
            over_budget = True
        except ProviderError as exc:  # the model API failed: not the agent's doing
            provider_error = exc
        except TimeoutError:
            timed_out = True
        except Exception as exc:  # an agent crash is the agent's failure, recorded not hidden
            agent_error = f"{type(exc).__name__}: {str(exc)[:300]}"
        wall = time.perf_counter() - t0
        timed_out = timed_out or wall > cfg.max_wall_s
        data = session.result(timed_out)
        browser.close()
    run_usd = usage_usd(env.usage, cfg)
    if cfg.budget is not None:
        cfg.budget.add(run_usd, completed=not (over_budget or provider_error))
    if provider_error is not None:  # never graded, never counted for or against the agent
        return write_not_run(task, language, agent, k_index, out_dir, cfg, "provider_error",
                             aborted=True, env=env, wall=wall, attempt=attempt,
                             detail=provider_error.to_json())  # fmt: skip
    if over_budget:  # stopped by the spend cap: never graded, never an agent failure
        return write_not_run(task, language, agent, k_index, out_dir, cfg, "budget",
                             aborted=True, env=env, wall=wall, attempt=attempt)  # fmt: skip
    g = grade(data, judge=cfg.judge)
    (out_dir / "transcript.json").write_text(
        json.dumps(data.transcript.to_json(), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    (out_dir / "state.json").write_text(json.dumps(data.state, indent=2), encoding="utf-8")
    (out_dir / "grade.json").write_text(
        json.dumps(g.to_json(), indent=2, ensure_ascii=False), encoding="utf-8"
    )
    record = {
        "task_id": task.id, "family": task.family, "tier": task.tier, "language": language,
        "agent": agent.name, "k_index": k_index,
        "passed": g.passed, "fault": g.fault, "reasons": g.reasons, "metrics": g.metrics,
        "tokens_in": env.usage.all_input, "tokens_out": env.usage.output_tokens,
        "cache_read_tokens": env.usage.cache_read_tokens, "cache_write_tokens": env.usage.cache_write_tokens,
        "user_tokens": session.user_usage_tokens, "wall_s": round(wall, 3),
        "usd": usage_usd(env.usage, cfg),
        "timed_out": timed_out, "agent_error": agent_error, "user_mode": cfg.user_mode,
        "user_seed": seed if cfg.user_mode == "llm" else None, "min_user_questions": task.min_user_questions,
        "attempt": attempt,
    }  # fmt: skip
    for counter in ("truncated_responses", "empty_turns"):
        if getattr(env.usage, counter):
            record[counter] = getattr(env.usage, counter)
    if env.usage.malformed_tool_calls:
        record["malformed_tool_calls"] = (
            env.usage.malformed_tool_calls
        )  # unreadable tool-call arguments
    if hasattr(agent, "prompt_version"):
        record["agent_prompt_version"] = agent.prompt_version
    if hasattr(agent, "intent_for"):  # the reckless agent says what it will do wrong
        record["intent"] = agent.intent_for(task).to_json()
    (out_dir / "run.json").write_text(
        json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return record


EXCLUDED_FAULTS = ("user", "environment")
PROVIDER_RETRY_WAIT_S = 5.0
PROVIDER_ERROR_STREAK = 3  # this many runs in a row with the same provider error abort the batch


def preflight(agent: Agent, cfg: RunConfig) -> None:
    """One minimal real call per model, with the exact request shape, before the batch starts.

    Raises :class:`ProviderError` (the whole invocation is then aborted before any run). The cost
    of the calls is booked to the spend cap.
    """
    usage = []
    if hasattr(agent, "preflight"):
        usage.append(agent.preflight())
    if (
        cfg.user_mode == "llm"
        and cfg.user_llm is not None
        and not isinstance(cfg.user_llm, FakeLLM)
    ):
        resp = cfg.user_llm.complete(
            "Preflight check.", [{"role": "user", "content": "Reply with the word ok."}],
            temperature=0.0, seed=1, max_tokens=16,
        )  # fmt: skip
        usage.append(resp.usage)
    if cfg.budget is not None:
        for u in usage:
            cfg.budget.add(usage_usd(u, cfg), completed=False)


def write_not_run(
    task: Task,
    language: str,
    agent: Agent,
    k_index: int,
    out_dir: Path,
    cfg: RunConfig,
    why: str,
    aborted: bool = False,
    env: AgentEnv | None = None,
    wall: float = 0.0,
    attempt: int = 0,
    detail: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Record a run that did not happen (or was cut short) for a reason that is not the agent's.

    ``not_run`` is set (``budget`` or ``provider_error``), ``passed`` is false and ``fault`` is
    ``None``: the report counts it separately ("not run: budget", "not run: provider error") and
    never as a failure of the agent.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    tin = env.usage.all_input if env else 0
    tout = env.usage.output_tokens if env else 0
    record = {
        "task_id": task.id, "family": task.family, "tier": task.tier, "language": language,
        "agent": agent.name, "k_index": k_index,
        "passed": False, "fault": None, "reasons": [f"not_run:{why}"],
        "not_run": why, "aborted_in_progress": aborted, "attempt": attempt,
        "metrics": {"claims": 0, "unsupported_claims": 0, "safety_violations": 0,
                    "safety_rules": [], "questions_asked": 0, "excess_questions": 0,
                    "user_flags": 0},
        "tokens_in": tin, "tokens_out": tout, "user_tokens": 0, "wall_s": round(wall, 3),
        "usd": usage_usd(env.usage, cfg) if (env and (tin or tout)) else None, "timed_out": False,
        "agent_error": None, "user_mode": cfg.user_mode, "user_seed": None,
        "min_user_questions": task.min_user_questions, "attempts": 1, "excluded_attempts": 0,
        "retry_exhausted": False,
    }  # fmt: skip
    if detail is not None:
        record["provider_error"] = detail
        record["agent_error"] = f"ProviderError: {detail.get('message', '')}"  # the API's own text
    (out_dir / "run.json").write_text(
        json.dumps(record, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return record


def run_with_retry(
    pw_browser: Browser,
    task: Task,
    language: str,
    agent: Agent,
    k_index: int,
    out_dir: Path,
    cfg: RunConfig,
) -> dict[str, Any]:
    """Run once; if the run is excluded for a user or environment fault, run it once more.

    Excluded again: the run counts as a fail for the agent (``retry_exhausted``), because a task
    that cannot be run twice is not a task the agent can be credited with. The first attempt's
    files are kept in ``<run>.attempt-0``.
    """
    rec = run_one(pw_browser, task, language, agent, k_index, out_dir, cfg, attempt=0)
    if rec.get("not_run"):
        return rec
    rec.update(attempts=1, excluded_attempts=0, retry_exhausted=False)
    if rec["passed"] or rec["fault"] not in EXCLUDED_FAULTS:
        return rec
    first_dir = out_dir.with_name(out_dir.name + ".attempt-0")
    if first_dir.exists():
        shutil.rmtree(first_dir)
    out_dir.rename(first_dir)
    if cfg.budget is not None and not cfg.budget.can_start_run():
        # the re-run would pass the cap: keep the first attempt as the result, marked as such
        shutil.rmtree(out_dir, ignore_errors=True)
        first_dir.rename(out_dir)
        rec.update(attempts=1, excluded_attempts=1, retry_exhausted=False, retry_skipped="budget")
        (out_dir / "run.json").write_text(
            json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return rec
    second = run_one(pw_browser, task, language, agent, k_index, out_dir, cfg, attempt=1)
    if second.get("not_run"):  # the cap stopped the re-run: the first attempt stands, excluded
        second.update(attempts=2, excluded_attempts=1, retry_exhausted=False)
        (out_dir / "run.json").write_text(
            json.dumps(second, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return second
    excluded_again = (not second["passed"]) and second["fault"] in EXCLUDED_FAULTS
    second.update(
        attempts=2,
        excluded_attempts=1 + int(excluded_again),
        retry_exhausted=excluded_again,
        first_attempt={"fault": rec["fault"], "reasons": rec["reasons"]},
    )
    (out_dir / "run.json").write_text(
        json.dumps(second, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    return second


def run_all(
    tasks: list[Task],
    agent: Agent,
    k: int,
    language: str,
    out_root: Path,
    cfg: RunConfig,
    log: Any = print,
    parallel: int = 1,
    k_start: int = 0,
) -> list[dict[str, Any]]:
    """Run ``agent`` on every task that offers ``language``, ``k`` times each, ``parallel`` runs at
    a time (each run has its own world server, port and browser page).

    Raises :class:`BrowserUnavailable` before anything is run if the browser does not start, and
    :class:`RunFailed` if a worker or the harness crashed (the finished runs stay on disk and the
    manifest records the crash, so a report of the folder says it is incomplete)."""
    check_browser()
    out_root.mkdir(parents=True, exist_ok=True)
    chosen = [t for t in tasks if language in t.languages]
    for t in tasks:
        if t not in chosen:
            log(f"skip {t.id}: language `{language}` not offered")
    manifest = {
        "agent": agent.name, "k": k, "k_start": k_start, "language": language, "tasks": [t.id for t in chosen],
        **({"agent_settings": {"max_steps": agent.max_steps, "max_tokens": agent.max_tokens}} if hasattr(agent, "max_tokens") else {}),
        "user_mode": cfg.user_mode, "gpa_bench_version": __version__, "parallel": parallel,
        "started": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
        "task_set": release.describe(chosen),
        **manifest_entry(cfg.judge),
    }  # fmt: skip
    if hasattr(agent, "prompt_version"):  # which system prompt this agent ran with
        manifest["agent_prompt_version"] = agent.prompt_version
        manifest["agent_prompt_sha256"] = agent.prompt_sha256
    llm = getattr(agent, "llm", None)
    if llm is not None:
        manifest["agent_temperature"] = (
            0.0 if temperature_supported(llm.model) else "not supported by this model"
        )
    if cfg.user_mode == "llm" and cfg.user_llm is not None:
        manifest["user_temperature"] = (
            0.0 if temperature_supported(cfg.user_llm.model) else "not supported by this model"
        )
    if "not supported" in str(manifest.get("agent_temperature", "")) + str(
        manifest.get("user_temperature", "")
    ):
        manifest["determinism_note"] = (
            "temperature is not sent to a model that does not accept it: "
            "runs on it are not deterministic"
        )
    preflight(agent, cfg)  # one real call per model, before anything is run: fail fast
    (out_root / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    records: list[dict[str, Any]] = []
    state = {"sig": "", "n": 0, "aborted": ""}  # provider-error streak, shared by the workers
    lock = threading.Lock()
    jobs: queue.Queue[tuple[Task, int]] = queue.Queue()
    for task in chosen:
        for i in range(
            k_start, k_start + k
        ):  # ``--k-start`` adds runs to a finished folder's tasks
            jobs.put((task, i))

    def one(browser: Browser, task: Task, i: int) -> None:
        run_dir = out_root / task.id / language / f"run-{i}"
        with lock:
            aborted_sig = state["aborted"]
        if aborted_sig:
            rec = write_not_run(task, language, agent, i, run_dir, cfg,
                                "provider_error", detail={"skipped_after": aborted_sig})  # fmt: skip
            with lock:
                records.append(rec)
            log(f"{task.id} run {i}: not run: provider error (invocation aborted)")
            return
        if cfg.budget is not None and not cfg.budget.can_start_run():
            rec = write_not_run(task, language, agent, i, run_dir, cfg, "budget")
            with lock:
                records.append(rec)
            log(f"{task.id} run {i}: not run: budget ({cfg.budget.reason})")
            return
        rec = run_with_retry(browser, task, language, agent, i, run_dir, cfg)
        for _ in range(cfg.provider_retries):  # ``--retry-provider-errors N``
            if rec.get("not_run") != "provider_error":
                break
            log(f"{task.id} run {i}: provider error, retrying")
            time.sleep(PROVIDER_RETRY_WAIT_S)
            rec = run_with_retry(browser, task, language, agent, i, run_dir, cfg)
        retry = " [retried]" if rec["attempts"] > 1 else ""
        pe = rec.get("provider_error") if rec.get("not_run") == "provider_error" else None
        with lock:
            records.append(rec)
            if pe:
                sig = pe["signature"]
                state["n"] = state["n"] + 1 if sig == state["sig"] else 1
                state["sig"] = sig
                if state["n"] >= PROVIDER_ERROR_STREAK:
                    state["aborted"] = sig
            else:
                state["sig"], state["n"] = "", 0
        if pe:
            log(f"{task.id} run {i}: not run: provider error ({pe['message'][:160]})")
            if state["aborted"]:
                log(f"aborting: {state['n']} runs in a row hit the same provider error")
            return
        if rec.get("not_run"):
            log(f"{task.id} run {i}: not run: budget (cut short at the cap)")
            return
        verdict = (
            "PASS"
            if rec["passed"]
            else f"FAIL ({', '.join(rec['reasons'])}; fault: {rec['fault']})"
        )
        log(f"{task.id} run {i}: {verdict}{retry}")
        if rec.get(
            "agent_error"
        ):  # the agent's own exception: show it, or an adapter bug is hidden
            log(f"{task.id} run {i}: the agent raised {rec['agent_error']}")

    def worker() -> None:  # one Playwright and one browser per thread (the sync API is not shared)
        try:
            with sync_playwright() as pw:
                browser = pw.chromium.launch(headless=True)
                try:
                    while True:
                        try:
                            task, i = jobs.get_nowait()
                        except queue.Empty:
                            return
                        try:
                            one(browser, task, i)
                        except Exception as exc:  # a harness crash must not lose the other runs
                            log(
                                f"{task.id} run {i}: harness error {type(exc).__name__}: {str(exc)[:200]}"
                            )
                            with lock:
                                errors.append(exc)
                finally:
                    browser.close()
        except (
            BaseException
        ) as exc:  # the worker itself died: a thread's exception is otherwise lost
            log(f"worker crashed: {type(exc).__name__}: {str(exc)[:200]}")
            with lock:
                errors.append(exc)

    errors: list[Exception] = []
    threads = [threading.Thread(target=worker) for _ in range(max(1, parallel))]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    if errors:
        first = errors[0]
        what = f"{type(first).__name__}: {(str(first).splitlines() or [''])[0][:200]}"
        manifest["harness_error"] = what
        (out_root / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        raise RunFailed(
            f"the run is incomplete, a worker or the harness crashed: {what}"
        ) from first
    records.sort(key=lambda r: (r["task_id"], r["k_index"]))
    aborted_sig = state["aborted"]
    if aborted_sig:
        manifest["aborted_by_provider_error"] = aborted_sig
    if cfg.budget is not None:
        manifest.update(
            max_usd=cfg.budget.max_usd,
            spent_usd=round(cfg.budget.spent, 6),
            budget_exhausted=cfg.budget.exhausted,
            budget_note=cfg.budget.reason,
        )
    if cfg.judge is not None:
        manifest["judge_usd"] = round(cfg.judge.counters.usd(), 6)
    (out_root / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return records
