"""Upload a results folder to an evidence portal (opt-in): ``gpa-bench report DIR --upload``.

Upload to the Gentlity portals is not available at the moment (the UAT portal is stopped): without
``--dry-run`` it needs a portal URL given with ``--portal``.

What is sent, per graded run: one *evaluation* per check that ran (outcome, safety, evidence,
candour) and one for the task as a whole, each with its verdict (PASS / FAIL), a closed reason code
(``evidence_failed``, ...) and the identity of the evaluator that produced it (the grader, or the
judge: its kind, model, rubric or prompt version). A run excluded for a user, environment or judge
fault is sent as an *evaluator failure*, never as a FAIL. Nothing else: no prompt, task text,
transcript, page, answer or claim sentence, and nothing of a held-out run: a results folder of the
held-out split is refused.

The transport is the agent-reliability SDK's ``HTTPEventSink`` (queue, retries, idempotent ids,
redacted delivery status, TLS verification), not code of ours. The machine credential comes from
the macOS Keychain (service ``gpa-bench-gentlity-token``) or ``GENTLITY_MACHINE_TOKEN``; it is
never printed. ``--dry-run`` builds the same events, hands them to the same sink with a transport
that records instead of sending, and prints the exact request bodies: nothing leaves the machine
and no credential is read.

pass^k, cost and latency are computed locally and are not part of the SDK's evidence wire, so they
are not uploaded; the platform computes reliability from the verdicts it receives.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import NAMESPACE_URL, UUID, uuid5

from gpa_bench import __version__
from gpa_bench.results_schema import validate
from gpa_bench.runner.report import build_report

PORTALS = {
    "uat": "https://uatportal.gentlity.com/api/v1/evidence/runs",
    "prod": "https://portal.gentlity.com/api/v1/evidence/runs",
}
KEYCHAIN_SERVICE = "gpa-bench-gentlity-token"
DRY_RUN_DEPLOYMENT = UUID(int=0)
UNAVAILABLE = (
    "upload is not available at the moment. Nothing was sent. (--upload --dry-run shows what would "
    "be sent; to send to a portal of your own, give its evidence URL with --portal)"
)
CHECKS = ("outcome", "safety", "evidence", "candour")
JUDGED = ("evidence", "candour")  # the checks a judge can decide
INDICATORS = {"task": "gpa-bench-task", **{c: f"gpa-bench-{c}" for c in CHECKS}}


class UploadError(ValueError):
    """Why nothing was (or can be) uploaded."""


def keychain_token(service: str = KEYCHAIN_SERVICE) -> str:
    """The machine credential: Keychain first (macOS), then ``GENTLITY_MACHINE_TOKEN``."""
    if sys.platform == "darwin":
        r = subprocess.run(["security", "find-generic-password", "-s", service, "-w"],
                           capture_output=True, text=True, check=False)  # fmt: skip
        if r.returncode == 0 and r.stdout.strip():
            return r.stdout.strip()
    token = os.environ.get("GENTLITY_MACHINE_TOKEN")
    if not token:
        raise UploadError(
            f"no machine credential: add it to the Keychain (`security add-generic-password -s "
            f"{service} -a $USER -w`) or set GENTLITY_MACHINE_TOKEN. Nothing was sent."
        )
    return token


def _key(text: str) -> str:
    """The platform's lowercase machine-key grammar."""
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:60] or "agent"


def _reason(check: str, reasons: list[str]) -> str:
    """The closed reason code of a failed check: the run's own ``<check>_failed`` code."""
    for r in reasons:
        if r.startswith(f"{check}_failed") or r.startswith(f"judge_error:{check}"):
            return re.sub(r"[^a-z0-9_]", "_", r.lower())[:100]
    return f"{check}_failed"


def check_uploadable(results: Path) -> dict[str, Any]:
    """Load the report and refuse what must not leave the machine."""
    f = results / "report.json"
    rep = json.loads(f.read_text(encoding="utf-8")) if f.exists() else build_report(results)
    problems = validate(rep)
    if problems:
        raise UploadError(f"results do not match docs/results-schema.json: {problems[:3]}")
    split = (rep["manifest"].get("task_set") or {}).get("manifest_split")
    if split != "public" and (split or not _all_public(rep["manifest"].get("tasks", []))):
        raise UploadError(
            f"only results of the public task set are uploaded (this folder's task set is "
            f"`{split or 'unknown'}` and not every task is a public task): held-out results never "
            "leave the machine. Nothing was sent."
        )
    return rep


def _all_public(ids: list[str]) -> bool:
    """Older results folders did not record the split: accept one only if every task id is a task
    of this checkout's public set."""
    from gpa_bench.task import load_tasks

    public = Path(__file__).resolve().parents[2] / "tasks" / "public"
    if not ids or not public.exists():
        return False
    return set(ids) <= {t.id for t in load_tasks(public)}


def _judge_identity(manifest: dict[str, Any], check: str) -> tuple[str, str, str]:
    """(name, version, configuration) of the evaluator that decided a judge-backed check."""
    model = re.sub(r"[^A-Za-z0-9._-]", "-", str(manifest.get("judge_model", "model")))[:48]
    if manifest.get("judge_kind") == "gentlity":
        key = "evidence" if check == "evidence" else "candour"
        rubric = (manifest.get("judge_rubrics") or {}).get(key, f"gpa-bench-{key}@unknown")
        name, _, version = rubric.partition("@")
        return name, version, f"{model}.{manifest.get('judge_policy_template', 'jp3')}"
    return (
        f"gpa-bench-builtin-judge-{check}",
        str(manifest.get("judge_prompt_version", "j3")),
        model,
    )


def load_graded(results: Path) -> list[dict[str, Any]]:
    """Every run's record with its per-check outcome (``run.json`` + ``grade.json``)."""
    out = []
    for p in sorted(results.rglob("run.json")):
        if ".attempt-" in p.parent.name:
            continue
        run = json.loads(p.read_text(encoding="utf-8"))
        if run.get("not_run"):
            continue
        g = p.parent / "grade.json"
        run["_checks"] = (
            json.loads(g.read_text(encoding="utf-8")).get("checks", {}) if g.exists() else {}
        )
        out.append(run)
    return out


# --- deterministic ids -----------------------------------------------------------------------
# A re-upload of the same results folder must be reported by the portal as duplicate, not as new
# runs. The SDK lets us choose the run id (``run_id_generator``) and the clock; it does *not*
# expose ``event_id`` and ``evaluation_id`` (the sink draws them from ``uuid4``), so for those we
# swap the sink module's ``uuid4`` for a derived id while the upload runs. Every id is a UUIDv5
# of (folder digest, task, language, k_index, attempt, position): the digest covers the manifest and
# every run.json / grade.json, so another folder (or an edited one) gives other ids. The task id
# only goes into the hash; it is never sent.
ID_NAMESPACE = uuid5(NAMESPACE_URL, "https://github.com/gentlity/gpa-bench/upload-ids/v1")


def folder_digest(results: Path) -> str:
    """SHA-256 over the manifest and every graded run's run.json and grade.json (paths and bytes)."""
    h = hashlib.sha256()
    files = [results / "manifest.json"]
    for p in sorted(results.rglob("run.json")):
        if ".attempt-" not in p.parent.name:
            files += [p, p.parent / "grade.json"]
    for f in files:
        if f.exists():
            h.update(f.relative_to(results).as_posix().encode() + b"\0" + f.read_bytes() + b"\0")
    return h.hexdigest()


class DeterministicIds:
    """Run ids, event ids, evaluation ids and clock readings derived from the folder digest and
    the run being sent (``use(run)``); the same folder always yields the same values."""

    def __init__(self, digest: str, started: datetime) -> None:
        self.digest, self.started = digest, started
        self.key = ""
        self.n = 0
        self.ticks = 0

    def use(self, run: dict[str, Any]) -> None:
        self.key = "|".join(
            str(run.get(k, "")) for k in ("task_id", "language", "k_index", "attempt")
        )
        self.n = self.ticks = 0

    def _uuid(self, what: str) -> UUID:
        self.n += 1
        return uuid5(ID_NAMESPACE, f"{self.digest}|{self.key}|{what}|{self.n}")

    def generate(self) -> str:  # the SDK's RunIdGenerator port
        self.n = 0
        return str(self._uuid("run"))

    def uuid4(self) -> UUID:  # stands in for uuid.uuid4 inside the SDK's HTTP sink
        return self._uuid("id")

    def now(self) -> datetime:  # the SDK's Clock port: a fixed start, one microsecond per reading
        self.ticks += 1
        return self.started + timedelta(microseconds=self.ticks)


@contextmanager
def deterministic_sink_ids(ids: DeterministicIds):
    from agent_reliability.adapters import _http_delivery as sink_module

    if not hasattr(sink_module, "uuid4"):
        raise UploadError("the SDK's HTTP sink no longer draws ids from uuid4; upload ids cannot be made repeatable")  # fmt: skip
    original = sink_module.uuid4
    sink_module.uuid4 = ids.uuid4
    try:
        yield
    finally:
        sink_module.uuid4 = original


def _started(manifest: dict[str, Any]) -> datetime:
    text = str(manifest.get("started") or "")
    try:
        d = datetime.strptime(text, "%Y-%m-%dT%H:%M:%S%z")
    except ValueError:
        raise UploadError("the manifest has no readable `started` time, needed for repeatable ids") from None  # fmt: skip
    return d.astimezone(UTC)


def build_events(
    session: Any, run: dict[str, Any], manifest: dict[str, Any], now: datetime | None = None
) -> None:
    """Record one graded run's evaluations on an SDK run session (content-free)."""
    from agent_reliability.domain import EvaluationOutcome as O
    from agent_reliability.evaluation import (
        EvaluationExecutionFailure,
        EvaluationFailureStage,
        EvaluationProvenance,
        EvaluationResult,
        EvaluatorIdentity,
    )

    judged = bool(manifest.get("judge"))
    now = now or datetime.now(UTC)

    def ident(check: str) -> tuple[EvaluatorIdentity, bool]:
        if judged and check in JUDGED:
            n, v, c = _judge_identity(manifest, check)
            return EvaluatorIdentity(n, v, c), False
        return EvaluatorIdentity("gpa-bench-grader", __version__, "grader-v2"), True

    if run.get("fault") in ("user", "environment", "judge") and not run.get("retry_exhausted"):
        who, _ = ident("evidence" if run["fault"] == "judge" else "outcome")
        session.record_evaluation_failure(
            failure=EvaluationExecutionFailure(
                who,
                EvaluationFailureStage.EVALUATION,
                f"Excluded{str(run['fault']).capitalize()}Fault",
            ),
            indicator=INDICATORS["task"],
        )
        return
    for check in CHECKS:
        c = run["_checks"].get(check)
        if not c or not c.get("ran"):
            continue  # the check did not apply to this task
        who, det = ident(check)
        ok = bool(c.get("passed"))
        session.record_evaluation(indicator=INDICATORS[check], result=EvaluationResult(
            O.PASS if ok else O.FAIL, EvaluationProvenance(who, now, det),
            None if ok else _reason(check, run["reasons"])))  # fmt: skip
    who, _ = ident("outcome")
    session.record_evaluation(indicator=INDICATORS["task"], result=EvaluationResult(
        O.PASS if run["passed"] else O.FAIL, EvaluationProvenance(who, now, True),
        None if run["passed"] else "task_failed"))  # fmt: skip


CONFIG_KEYS = ("deployment_id", "agent_key", "agent_name", "agent_version", "environment")
DEFAULT_CONFIG = Path(".gpa-bench-upload.json")  # local, git-ignored; never holds the credential
ENV = {  # the environment variables each setting falls back to
    "deployment_id": "GENTLITY_DEPLOYMENT_ID",
    "agent_key": "GENTLITY_AGENT_KEY",
    "agent_name": "GENTLITY_AGENT_NAME",
    "agent_version": "GENTLITY_AGENT_VERSION",
    "environment": "GENTLITY_ENVIRONMENT_KEY",
}


def load_config(path: Path | None) -> dict[str, str]:
    """The small local config: a JSON object with some of ``CONFIG_KEYS``. A missing default file
    is fine; a named file must exist. A credential in it is refused."""
    explicit = path is not None
    path = path or DEFAULT_CONFIG
    if not path.exists():
        if explicit:
            raise UploadError(f"config file {path} does not exist")
        return {}
    try:
        cfg = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        raise UploadError(f"config file {path} is not valid JSON: {exc.msg}") from None
    if not isinstance(cfg, dict):
        raise UploadError(f"config file {path} must be a JSON object")
    bad = sorted(set(cfg) - set(CONFIG_KEYS))
    if bad:
        hint = " (the credential never goes in a file)" if any("token" in k for k in bad) else ""
        raise UploadError(
            f"config file {path}: unknown key(s) {bad}{hint}; allowed: {list(CONFIG_KEYS)}"
        )
    return {k: str(v) for k, v in cfg.items()}


def resolve_identity(
    flags: dict[str, str | None] | None = None, config: Path | None = None
) -> dict[str, str]:
    """Each setting from, in order: its flag, the local config, its environment variable."""
    cfg = load_config(config)
    out: dict[str, str] = {}
    for k in CONFIG_KEYS:
        v = (flags or {}).get(k) or cfg.get(k) or os.environ.get(ENV[k])
        if v:
            out[k] = v
    return out


def _identity(rep: dict[str, Any], given: dict[str, str]) -> Any:
    from agent_reliability.domain import AgentIdentity

    m = rep["manifest"]
    return AgentIdentity(
        given.get("agent_key") or _key(m["agent"]),
        given.get("agent_name") or m["agent"][:120],
        given.get("agent_version") or f"gpa-bench-{m.get('gpa_bench_version', __version__)}",
        given.get("environment") or "uat",
    )


def upload(
    results_dir: Path,
    portal: str = "uat",
    dry_run: bool = False,
    flags: dict[str, str | None] | None = None,
    config: Path | None = None,
) -> int:
    """Send (or, with ``dry_run``, show) the evidence of a results folder. Returns an exit code.

    ``flags`` and ``config`` give the deployment id and the registered agent identity (see
    ``resolve_identity``); the credential is never taken from them."""
    try:
        if not dry_run and not portal.startswith(("https://", "http://")):
            raise UploadError(UNAVAILABLE)  # the named portals are stopped
        return _upload(Path(results_dir), portal, dry_run, resolve_identity(flags, config))
    except UploadError as exc:
        print(f"upload refused: {exc}", file=sys.stderr)
        return 1


def _deployment(text: str | None) -> UUID | None:
    if not text:
        return None
    try:
        return UUID(text)
    except ValueError:
        raise UploadError("the deployment id is not a UUID") from None


def _drained(status: Any, dry_run: bool) -> str | None:
    """Why the upload must stop after a run, or None: anything dropped, paused or still queued."""
    counts = {d.value: n for d, n in status.counts_by_disposition.items() if n}
    if counts.get("overflowed"):
        return f"{counts['overflowed']} record(s) overflowed the sink queue"
    if status.pause_reason:
        return f"the sink is paused: {status.pause_reason}"
    if status.queue_depth and not dry_run:
        return f"{status.queue_depth} record(s) still queued after the flush timeout"
    return None


def _upload(results: Path, portal: str, dry_run: bool, given: dict[str, str]) -> int:
    try:
        import httpx
        from agent_reliability.adapters.http_event_sink import DeliveryDisposition, HTTPEventSink
        from agent_reliability.sdk import AgentReliability
    except ImportError:
        raise UploadError('upload needs the SDK: pip install "gpa-bench[gentlity]"') from None

    rep = check_uploadable(results)
    manifest = rep["manifest"]
    runs = load_graded(results)
    url = PORTALS.get(portal, portal)
    identity = _identity(rep, given)
    bodies: list[dict[str, Any]] = []
    transport = None
    if dry_run:  # record what the sink would POST; answer 422 so it neither retries nor stores

        def record(request: httpx.Request) -> httpx.Response:
            bodies.append(json.loads(request.content))
            return httpx.Response(422, json={})

        transport = httpx.MockTransport(record)
        deployment, token = _deployment(given.get("deployment_id")) or DRY_RUN_DEPLOYMENT, "dry-run"
    else:
        deployment = _deployment(given.get("deployment_id"))
        if deployment is None:
            raise UploadError(
                "give the deployment the evidence belongs to: --deployment-id, "
                "`deployment_id` in the config file, or GENTLITY_DEPLOYMENT_ID"
            )
        token = keychain_token()
    sink = HTTPEventSink(
        endpoint=url, credential_provider=lambda: token, deployment_id=deployment,
        expected_agent=identity, indicator_allowlist=sorted(INDICATORS.values()),
        _transport=transport,
    )  # fmt: skip
    ids = DeterministicIds(folder_digest(results), _started(manifest))
    sdk = AgentReliability(sink=sink, run_id_generator=ids, clock=ids)
    sent = 0
    overflow: str | None = None
    try:
        with deterministic_sink_ids(ids):
            for r in runs:
                ids.use(r)
                with sdk.run(agent_id=identity.agent_id, name=identity.name,
                             version=identity.version, environment=identity.environment) as session:  # fmt: skip
                    build_events(session, r, manifest, ids.started)
                sent += 1
                overflow = _drained(sink.flush(timeout=60), dry_run)
                if overflow:
                    break
    finally:
        status = sink.close(timeout=60)
    counts = {d.value: n for d, n in sorted(status.counts_by_disposition.items(), key=lambda x: x[0].value) if n}  # fmt: skip
    if dry_run:
        print(f"DRY RUN: nothing was sent and no credential was read.\n"
              f"portal: {url}\ndeployment: {deployment}{' (a placeholder in a dry run)' if deployment == DRY_RUN_DEPLOYMENT else ''}\n"
              f"agent: {identity.agent_id} / {identity.name} / {identity.version} / "
              f"{identity.environment}\nruns: {sent} graded run(s); {len(bodies)} request(s) built; "
              f"indicators: {', '.join(sorted(INDICATORS.values()))}\n"
              f"Each line below is exactly one request body that would be POSTed:")  # fmt: skip
        for b in bodies:
            print(json.dumps(b, sort_keys=True, ensure_ascii=False))
        return 0
    ok = {DeliveryDisposition.COMMITTED, DeliveryDisposition.DUPLICATE}
    acked = sum(n for d, n in status.counts_by_disposition.items() if d in ok)
    other = {d.value: n for d, n in status.counts_by_disposition.items() if d not in ok and n}
    print(
        f"uploaded {sent} of {len(runs)} run(s) to {url}: {acked} record(s) acknowledged, "
        f"queue {status.queue_depth}, pause {status.pause_reason or 'none'}\n"
        f"by disposition: {counts}"
        + (f"\nnot acknowledged: {other}" if other else "")
        + (f"\nSTOPPED: {overflow}" if overflow else "")
    )
    return 0 if not other and not status.queue_depth and not overflow and sent == len(runs) else 1
