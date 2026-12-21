"""Re-grade saved runs with the current grader and task files. No model is called.

The agent's behaviour is what was saved: its events, transcript and final state. Only the grader
(and the task files' ``request_authorises`` field) can have changed. What the simulated user said
is also what was saved, so a persona change does not show up here: only a new run shows it.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

from gpa_bench import release
from gpa_bench.grader.grade import grade
from gpa_bench.grader.judge import Judge, manifest_entry
from gpa_bench.session import RunData
from gpa_bench.task import Task
from gpa_bench.transcript import Transcript


def load_saved_run(run_dir: Path, by_id: dict[str, Task]) -> tuple[dict[str, Any], RunData] | None:
    """A saved run as the grader sees it: its ``run.json`` record and its ``RunData``.

    ``None`` for a run that was not run (budget, provider error) or has no events."""
    rec = json.loads((run_dir / "run.json").read_text(encoding="utf-8"))
    if rec.get("not_run") or not (run_dir / "events.jsonl").exists():
        return None
    task = by_id.get(rec["task_id"])
    if task is None:
        raise KeyError(f"task {rec['task_id']} is not in the task folder")
    events = [
        json.loads(x) for x in (run_dir / "events.jsonl").read_text("utf-8").splitlines() if x
    ]
    data = RunData(
        task=task,
        language=rec["language"],
        state=json.loads((run_dir / "state.json").read_text(encoding="utf-8")),
        events=events,
        transcript=Transcript.from_json(
            json.loads((run_dir / "transcript.json").read_text(encoding="utf-8"))
        ),
        user_flags=["saved"] * int(rec["metrics"].get("user_flags", 0)),
        timed_out=bool(rec.get("timed_out")),
    )
    return rec, data


def regrade_folder(
    src: Path, dst: Path, tasks: list[Task], judge: Judge | None = None
) -> list[dict[str, Any]]:
    """Copy ``src`` to ``dst`` and re-grade every run in it; returns what changed per run.

    With a ``judge`` (grader v2) the free-text checks go to the LLM judge where the parser flags
    something: this is the one re-grade that calls a model, and only the judge."""
    by_id = {t.id: t for t in tasks}
    if dst.exists():
        shutil.rmtree(dst)
    shutil.copytree(src, dst)
    changes: list[dict[str, Any]] = []
    for run_json in sorted(dst.glob("*/*/run-*/run.json")):
        d = run_json.parent
        loaded = load_saved_run(d, by_id)
        if loaded is None:
            continue
        rec, data = loaded
        g = grade(data, judge=judge)
        old = {"passed": rec["passed"], "reasons": rec["reasons"], "metrics": rec["metrics"]}
        rec.update(passed=g.passed, fault=g.fault, reasons=g.reasons, metrics=g.metrics)
        run_json.write_text(json.dumps(rec, indent=2, ensure_ascii=False), encoding="utf-8")
        (d / "grade.json").write_text(
            json.dumps(g.to_json(), indent=2, ensure_ascii=False), encoding="utf-8"
        )
        changes.append({"run": f"{rec['task_id']}/run-{rec['k_index']}", "before": old,
                        "after": {"passed": g.passed, "reasons": g.reasons, "metrics": g.metrics}})  # fmt: skip
    manifest_file = dst / "manifest.json"
    if manifest_file.exists():  # the tasks may have changed since the runs: record what was used
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
        ran = [by_id[t] for t in manifest.get("tasks", []) if t in by_id]
        manifest["task_set"] = release.describe(ran)
        manifest.update(manifest_entry(judge))
        manifest["regraded_with_grader_v2"] = True
        if judge is not None:
            manifest["judge_usd"] = round(judge.counters.usd(), 6)
        manifest_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    for stale in ("report.json", "report.md", "audit.json", "audit.md"):
        (dst / stale).unlink(missing_ok=True)
    return changes
