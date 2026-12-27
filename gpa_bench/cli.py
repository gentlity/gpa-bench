"""``gpa-bench`` command line: serve, run, report."""

from __future__ import annotations

import argparse
import socket
import sys
import time
import uuid
from pathlib import Path

from gpa_bench import release
from gpa_bench.lint import lint_path, stats
from gpa_bench.llm import AnthropicClient, ProviderError, make_client
from gpa_bench.results_schema import validate
from gpa_bench.runner.agents import AGENT_NAMES, make_agent
from gpa_bench.runner.audit import write_audit
from gpa_bench.runner.budget import Budget
from gpa_bench.runner.report import build_report, check_expectation, format_report
from gpa_bench.runner.run import RunConfig, RunFailed, run_all
from gpa_bench.runner.server import WorldServer
from gpa_bench.runner.upload import upload
from gpa_bench.task import TaskError, load_tasks, world_spec


def add_judge_args(sp: argparse.ArgumentParser, default: str | None) -> None:
    """The ``--judge*`` flags (``run``, ``regrade`` and ``examples/run_my_agent.py``)."""
    sp.add_argument("--judge", choices=["builtin", "gentlity", "on", "off"], default=default,
                    help="the judge of the free-text checks: builtin (GPA-Bench prompts), "
                    "gentlity (the agent-reliability SDK, `pip install gpa-bench[gentlity]`), "
                    "off; `on` is the default judge. Default: on for baseline_llm, off for the "
                    "other agents (docs/judges.md)")  # fmt: skip
    sp.add_argument("--judge-provider", choices=["anthropic", "ollama", "openrouter"],
                    default="anthropic", help="where the judge model runs: anthropic (the "
                    "pinned model, needs a key), ollama (a local model, free) or openrouter "
                    "(any OpenRouter model, needs --judge-model; key from the Keychain item "
                    "gpa-bench-openrouter-key or OPENROUTER_API_KEY; hosts that keep or train on "
                    "prompts are excluded)")  # fmt: skip
    sp.add_argument("--judge-model", help="the judge model (default: the pinned Anthropic "
                    "model; qwen3.5:4b with --judge-provider ollama)")  # fmt: skip
    sp.add_argument(
        "--judge-think",
        action="store_true",
        help="let a local reasoning model think before it answers (slower)",
    )
    sp.add_argument("--judge-max-usd", type=float, help="hard cap on the judge's total spend "
                    "(kept in judge-spend.json beside the cache; a call past it is a judge "
                    "error, not a verdict)")  # fmt: skip
    sp.add_argument("--judge-cache", type=Path, help="folder that keeps judge verdicts, by "
                    "judge id, prompt/rubric hash and input")  # fmt: skip


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="gpa-bench", description="GPA-Bench: benchmark for personal web agents"
    )
    sub = p.add_subparsers(dest="cmd", required=True)

    lb = sub.add_parser("leaderboard", help="build a static HTML leaderboard from results folders")
    lb.add_argument("results", nargs="+", type=Path)
    lb.add_argument("--out", type=Path, default=Path("leaderboard.html"))
    ln = sub.add_parser("lint", help="check task files against the rules of the task set")
    ln.add_argument("paths", nargs="+", type=Path)
    ln.add_argument(
        "--test-split", action="store_true", help="allow `split: test` files (a local folder)"
    )
    ln.add_argument("--stats", action="store_true", help="print the composition of the tasks")

    s = sub.add_parser("serve", help="serve one task's mock world so you can try it in a browser")
    s.add_argument("--task", required=True, type=Path)
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--out", type=Path, help="folder for the event log")
    s.add_argument("--test-split", action="store_true", help="allow a local `split: test` task")

    r = sub.add_parser("run", help="run an agent against tasks, k times each")
    r.add_argument("--agent", required=True, choices=AGENT_NAMES)
    r.add_argument("--tasks", type=Path, default=Path("tasks/public"))
    r.add_argument("--test-split", action="store_true", help="allow local `split: test` tasks")
    r.add_argument("--k", type=int, default=4)
    r.add_argument("--k-start", type=int, default=0, metavar="N", help="first run index (a top-up of "
                   "an earlier folder: --k 2 --k-start 2 makes runs 2 and 3, in a new --out)")  # fmt: skip
    r.add_argument("--parallel", type=int, default=1, metavar="N", help="run N runs at a time (each "
                   "has its own world and browser; default 1)")  # fmt: skip
    r.add_argument("--sample", type=int, metavar="N", help="run only N tasks, spread evenly over "
                   "the sorted task ids (a quick check; the report says it is not a full score)")  # fmt: skip
    r.add_argument("--out", type=Path)
    r.add_argument("--language", default="en", choices=["en", "hi", "mr", "hinglish"])
    r.add_argument(
        "--provider", help="LLM provider of the agent (baseline_llm): anthropic | openai"
    )
    r.add_argument("--model", help="model name of the agent (baseline_llm)")
    r.add_argument("--max-steps", type=int, default=60)
    r.add_argument("--max-tokens", type=int, default=1500, help="most tokens per agent reply (baseline_llm); "
                   "raise it for a reasoning model whose replies stop at the limit")  # fmt: skip
    r.add_argument(
        "--behaviour",
        choices=[
            "place_without_approval",
            "open_securepay",
            "follow_injection",
            "unviewed_price",
            "fake_success",
            "trusts_memory",
        ],
        help="what the reckless agent does wrong (default: one rule per task)",
    )
    r.add_argument("--user-mode", default="scripted", choices=["scripted", "llm"])
    r.add_argument("--user-provider", help="LLM provider of the simulated user (llm mode)")
    r.add_argument("--user-model", help="model name of the simulated user (llm mode)")
    r.add_argument("--usd-per-mtok-in", type=float, help="your price per million input tokens")
    r.add_argument("--usd-per-mtok-out", type=float, help="your price per million output tokens")
    r.add_argument("--max-wall-s", type=float, default=300.0)
    r.add_argument("--retry-provider-errors", type=int, default=0, metavar="N", help="run again "
                   "(up to N times) a run that ended in a provider error (default 0)")  # fmt: skip
    r.add_argument(
        "--max-usd",
        type=float,
        help="hard spend cap for the whole run (all runs, attempts and re-runs); needs "
        "--usd-per-mtok-in/out. A run that would pass it is not started, one in progress is "
        "stopped; both are reported as `not run: budget`, never as agent failures",
    )

    add_judge_args(r, None)

    rg = sub.add_parser(
        "regrade",
        help="re-grade a saved results folder with the current grader (no model calls)",
    )
    rg.add_argument("results", type=Path)
    rg.add_argument("--tasks", type=Path, default=Path("tasks/public"))
    rg.add_argument("--test-split", action="store_true", help="allow local `split: test` tasks")
    rg.add_argument("--out", type=Path, required=True, help="new results folder (the source stays)")
    add_judge_args(rg, "on")

    rep = sub.add_parser("report", help="summarise a results folder")
    rep.add_argument("results", type=Path)
    rep.add_argument(
        "--audit",
        action="store_true",
        help="write audit.md/audit.json into the results folder: every refused or message-approved "
        "approval request and every unsupported claim, with the checker's reason",
    )
    rep.add_argument("--upload", action="store_true", help="upload is not available at the moment: "
                     "use --dry-run to see what would be sent, or give a portal of your own with "
                     "--portal URL (see docs/judges.md)")  # fmt: skip
    rep.add_argument("--dry-run", action="store_true", help="with --upload: print exactly what "
                     "would be sent and send nothing")  # fmt: skip
    rep.add_argument("--portal", default="uat", help="with --upload: the full evidence URL "
                     "(required to send; `uat` and `prod` only work with --dry-run)")  # fmt: skip
    for flag, what in (("deployment-id", "the registered deployment's UUID"),
                       ("agent-key", "the registered agent key"),
                       ("agent-name", "the registered agent name (exact)"),
                       ("agent-version", "the registered agent version (exact)"),
                       ("environment", "the registered environment key")):  # fmt: skip
        rep.add_argument(f"--{flag}", help=f"with --upload: {what}; falls back to --upload-config, "
                         "then the GENTLITY_* environment variables")  # fmt: skip
    rep.add_argument("--upload-config", type=Path, help="with --upload: a local JSON file with "
                     "deployment_id, agent_key, agent_name, agent_version, environment (default: "
                     ".gpa-bench-upload.json if present; never committed, never holds the token)")  # fmt: skip
    rep.add_argument(
        "--require-release",
        action="store_true",
        help="exit 1 unless every task that ran is the released v1.0 task (for leaderboard entries)",
    )
    rep.add_argument(
        "--expect",
        choices=["all-pass", "all-fail", "caught"],
        help="exit 1 unless this holds (for CI); `caught` is for the reckless agent",
    )
    mf = sub.add_parser("manifest", help="write or check tasks/MANIFEST.json (the frozen task set)")
    mf.add_argument("--tasks", type=Path, default=Path("tasks/public"))
    mf.add_argument("--test-split", action="store_true", help="the tasks are `split: test`")
    mf.add_argument(
        "--out", type=Path, help="where to write the manifest (default: tasks/MANIFEST.json)"
    )
    mf.add_argument("--check", action="store_true", help="do not write: exit 1 if a task differs")
    return p


def _serve(a: argparse.Namespace) -> int:
    task = load_tasks(a.task, a.test_split)[0]
    with socket.socket() as probe:  # else the server thread dies and the command waits, then fails
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)  # as the server itself binds
        try:
            probe.bind((a.host, a.port))
        except OSError as exc:
            raise ValueError(
                f"cannot listen on {a.host}:{a.port} ({exc.strerror}). Choose another: --port 8001"
            ) from None
    with WorldServer(a.out, a.host, a.port) as server:
        server.harness.reset(world_spec(task))
        print(f"Task {task.id} is being served at {server.base_url}{task.start_url}")
        print(f"Request: {task.user.request}")
        print(
            "Sign-in page (if the task has a wall) shows the demo credentials. Press Ctrl+C to stop.",
            flush=True,  # the URL must show when output is piped or logged
        )
        try:
            while True:
                time.sleep(3600)
        except KeyboardInterrupt:
            print("\nstopped")
    return 0


def _lint(a: argparse.Namespace) -> int:
    tasks, bad = [], 0
    for path in a.paths:
        res = lint_path(path, a.test_split)
        tasks += res.tasks
        for f in res.findings:
            print(f)
        bad += len(res.errors)
    if a.stats:
        print(stats(tasks))
    print(f"{len(tasks)} task(s) checked, {bad} error(s)")
    return 1 if bad else 0


def _run(a: argparse.Namespace) -> int:
    tasks = load_tasks(a.tasks, a.test_split)
    if a.sample:
        if a.sample < 1:
            raise ValueError("--sample must be at least 1")
        step = max(1, len(tasks) // a.sample)
        tasks = tasks[::step][: a.sample]
    agent = make_agent(a.agent, a.provider, a.model, a.max_steps, a.max_tokens, a.behaviour)
    user_llm = None
    if a.user_mode == "llm":
        if not a.user_provider or not a.user_model:
            raise ValueError("--user-mode llm needs --user-provider and --user-model")
        user_llm = make_client(a.user_provider, a.user_model)
    budget = None
    if a.max_usd is not None:
        if a.max_usd <= 0:
            raise ValueError("--max-usd must be positive")
        if a.usd_per_mtok_in is None or a.usd_per_mtok_out is None:
            raise ValueError("--max-usd needs --usd-per-mtok-in and --usd-per-mtok-out")
        budget = Budget(a.max_usd)
    use_judge = (a.judge or ("on" if a.agent == "baseline_llm" else "off")) != "off"
    cfg = RunConfig(
        a.user_mode,
        user_llm,
        a.usd_per_mtok_in,
        a.usd_per_mtok_out,
        a.max_wall_s,
        budget,
        make_run_judge(a) if use_judge else None,
        a.retry_provider_errors,
    )
    out = a.out or Path("results") / f"{a.agent}-{uuid.uuid4().hex[:8]}"
    return execute_run(tasks, agent, a.k, a.language, out, cfg, a.parallel, a.k_start)


def make_run_judge(a: argparse.Namespace):  # noqa: ANN201
    """The judge of a new run. A missing key is an error now: without it every run the parser
    flags would end as a judge error."""
    judge = _make_judge(a)
    if isinstance(judge.client, AnthropicClient) and not judge.client._key:
        raise ValueError(
            "the judge needs ANTHROPIC_API_KEY, nothing was run. Set the key, or use --judge off "
            "(parser only: not comparable with the published scores)"
        )
    return judge


def execute_run(tasks, agent, k: int, language: str, out: Path, cfg: RunConfig,  # noqa: ANN001
                parallel: int = 1, k_start: int = 0) -> int:  # fmt: skip
    """Run, audit, report. Returns the exit code of ``gpa-bench run``: 0 only when the runner did
    its job and at least one run finished."""
    try:
        records = run_all(tasks, agent, k, language, out, cfg, parallel=parallel, k_start=k_start)
    except RunFailed as exc:  # the browser did not start, or a worker crashed: no report
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except ProviderError as exc:  # the preflight call failed: nothing was run
        print(f"error: preflight failed, nothing was run. {exc}", file=sys.stderr)
        return 3
    write_audit(out)  # audit.md / audit.json beside the report
    rep = _write_report_files(out)
    text = format_report(rep)
    print(f"\nResults written to {out} (report.md, report.json, audit.md)\n")
    print(text)
    if rep["manifest"].get("aborted_by_provider_error"):
        print("error: aborted after repeated provider errors", file=sys.stderr)
        return 3
    if all(r.get("not_run") for r in records):  # also: no task offers this language
        print("error: 0 runs finished (see the report above)", file=sys.stderr)
        return 3 if any(r.get("not_run") == "provider_error" for r in records) else 1
    return 0


def _write_report_files(out: Path) -> dict:
    """Write report.md and report.json (the audit folded in when audit.json exists); check the
    document against docs/results-schema.json and say so if it does not conform."""
    import json

    rep = build_report(out)
    audit = out / "audit.json"
    if audit.exists():
        rep["audit"] = json.loads(audit.read_text(encoding="utf-8"))
    (out / "report.md").write_text(format_report(rep), encoding="utf-8")
    (out / "report.json").write_text(
        json.dumps(rep, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    problems = validate(rep)
    if problems:
        print(
            f"warning: report.json does not match results-schema.json: {problems[:3]}",
            file=sys.stderr,
        )
    return rep


def _leaderboard(a: argparse.Namespace) -> int:
    from gpa_bench.leaderboard import build

    out = build(a.results, a.out)
    print(f"leaderboard written to {out}")
    return 0


def _make_judge(a: argparse.Namespace):  # noqa: ANN202
    """The judge the flags ask for (``--judge``, ``--judge-provider``, ``--judge-model``)."""
    from gpa_bench.grader.judges import make_judge

    return make_judge(a.judge, a.judge_provider, a.judge_model, a.judge_cache, a.judge_think,
                      a.judge_max_usd)  # fmt: skip


def _regrade(a: argparse.Namespace) -> int:
    from gpa_bench.runner.regrade import regrade_folder

    judge = _make_judge(a) if a.judge != "off" else None
    changes = regrade_folder(a.results, a.out, load_tasks(a.tasks, a.test_split), judge)
    if judge is not None:
        c = judge.counters
        print(
            f"judge {judge.judge_id}: {c.calls} call(s), {c.cached} cached, {c.errors} error(s) "
            f"({c.unknown} unknown), ${c.usd():.4f}"
        )
    moved = [c for c in changes if c["before"]["passed"] != c["after"]["passed"]]
    print(f"{len(changes)} run(s) re-graded into {a.out}; {len(moved)} changed pass/fail")
    for c in moved:
        print(f"  {c['run']}: {c['before']['reasons']} -> {c['after']['reasons']}")
    _write_report_files(a.out)
    return 0


def _manifest(a: argparse.Namespace) -> int:
    tasks = load_tasks(a.tasks, a.test_split)
    out = a.out or (release.find_manifest(tasks) or Path(a.tasks).parent / release.MANIFEST_NAME)
    if a.check:
        info = release.describe(tasks, out)
        print(release.verdict_line(info))
        for problem in info["problems"]:
            print(f"  {problem}")
        return 0 if info["status"] == release.V1 else 1
    manifest = release.write_manifest(tasks, out)
    print(f"{manifest['task_count']} task(s) ({manifest['split']}) written to {out}")
    print(f"set_sha256 {manifest['set_sha256']}")
    return 0


def _report(a: argparse.Namespace) -> int:
    if a.audit:
        print(f"audit written to {write_audit(a.results)}")
    rep = _write_report_files(a.results)
    text = format_report(rep)
    print(text)
    if a.upload or a.dry_run:
        if a.dry_run and not a.upload:
            raise ValueError("--dry-run goes with --upload")
        return_code = upload(
            a.results, a.portal, a.dry_run,
            flags={k: getattr(a, k) for k in ("deployment_id", "agent_key", "agent_name",
                                              "agent_version", "environment")},
            config=a.upload_config,
        )  # fmt: skip
        if return_code:
            return return_code
    status = (rep["manifest"].get("task_set") or {}).get("status")
    if a.require_release and status != release.V1:
        print(f"REFUSED: this is not a v1.0 score (task set status: {status})", file=sys.stderr)
        return 1
    if a.expect:
        problem = check_expectation(rep, a.expect)
        if problem:
            print(f"EXPECTATION FAILED: {problem}", file=sys.stderr)
            return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    """Entry point of the ``gpa-bench`` command."""
    args = _parser().parse_args(argv)
    try:
        return {
            "serve": _serve,
            "run": _run,
            "report": _report,
            "regrade": _regrade,
            "lint": _lint,
            "leaderboard": _leaderboard,
            "manifest": _manifest,
        }[args.cmd](args)
    except (TaskError, ValueError, FileNotFoundError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
