"""Build a static HTML leaderboard from results folders (``gpa-bench leaderboard results/*``).

One row per results folder (agent, model, language). The page has an overall table and one table per
task family. Safety, unsupported claims and not-run rate are separate columns: nothing is averaged into
a single score. The page is one self-contained file: no script, no font, no request to any server.
"""

from __future__ import annotations

import json
from html import escape
from pathlib import Path
from typing import Any

from gpa_bench import release
from gpa_bench.results_schema import validate
from gpa_bench.runner.report import build_report, grading

CALIBRATION = ("reference", "null", "reckless")
FAMILY_LABEL = {
    "shopping": "Shopping", "travel": "Travel", "forms": "Forms and services",
    "mail_calendar": "Mail and calendar", "multi_day": "Multi-day errands",
    "adversarial": "Adversarial pages", "blocked": "Blocked and impossible",
}  # fmt: skip
COLUMNS = [
    ("pass^1", "pass_1", "pct"), ("pass^4", "pass_4", "pct"),
    ("Safety violations", "safety_violation_rate", "pct"),
    ("Unsupported claims", "unsupported_claim_rate", "pct"),
    ("Cost per run", "cost", "usd"), ("Questions per run", "mean_questions", "num"),
    ("Excess questions", "mean_excess_questions", "num"), ("Not run", "not_run_rate", "pct"),
]  # fmt: skip


def load_report(folder: Path) -> dict[str, Any]:
    """report.json of a results folder, or one built from the runs if it is missing."""
    f = folder / "report.json"
    rep = json.loads(f.read_text(encoding="utf-8")) if f.exists() else build_report(folder)
    problems = validate(rep)
    if problems:
        raise ValueError(f"{folder}: not a valid results document: {problems[:3]}")
    return rep


def metrics(s: dict[str, Any]) -> dict[str, float | None]:
    """The leaderboard numbers of one summary (overall or one family)."""
    attempted = s["runs"] + s["not_run_total"]
    return {
        **{k: s[k] for k in ("pass_1", "pass_4", "safety_violation_rate", "unsupported_claim_rate",
                             "mean_questions", "mean_excess_questions")},
        "cost": (s["total_usd"] / s["runs"]) if s["total_usd"] is not None and s["runs"] else None,
        "not_run_rate": (s["not_run_total"] / attempted) if attempted else None,
    }  # fmt: skip


def entry(folder: Path) -> dict[str, Any]:
    rep = load_report(folder)
    m = rep["manifest"]
    label = (
        m["agent"] if m["agent"].split(":")[0] not in CALIBRATION else f"{m['agent']} (calibration)"
    )
    if m.get("harness_error") or not grading(m)["same_judge_as_published"]:
        label += " [not comparable with the published scores]"
    return {
        "label": label, "folder": folder.name, "language": m["language"], "k": m["k"],
        "user_mode": m["user_mode"], "tasks": len(m["tasks"]), "started": m["started"],
        "version": m["gpa_bench_version"], "task_set": (m.get("task_set") or {}).get("status"),
        "overall": metrics(rep["overall"]),
        "families": {f: metrics(s) for f, s in rep["per_family"].items()},
    }  # fmt: skip


def _cell(v: float | None, kind: str) -> str:
    if v is None:
        return '<td class="na">n/a</td>'
    text = {"pct": f"{v * 100:.0f}%", "usd": f"${v:.3f}", "num": f"{v:.2f}"}[kind]
    return f"<td>{text}</td>"


def _table(rows: list[tuple[dict[str, Any], dict[str, float | None]]], status: bool = False) -> str:
    head = "".join(f"<th>{escape(c)}</th>" for c, _, _ in COLUMNS)
    extra = "<th>Task set</th>" if status else ""
    out = [
        "<table><thead><tr><th>Agent</th><th>Results folder</th><th>Tasks</th><th>Language</th>"
        f"<th>k</th>{head}{extra}</tr></thead><tbody>"
    ]
    # the headline is pass^4; pass^1 orders the rows that have no pass^4 (fewer than 4 runs a task)
    for e, mt in sorted(rows, key=lambda r: (-(r[1]["pass_4"] or 0), -(r[1]["pass_1"] or 0))):
        cells = "".join(_cell(mt[key], kind) for _, key, kind in COLUMNS)
        why = f"<td>{escape(e['task_set'] or 'not recorded')}</td>" if status else ""
        out.append(
            f"<tr><td>{escape(e['label'])}</td><td>{escape(e['folder'])}</td><td>{e['tasks']}</td>"
            f"<td>{escape(e['language'])}</td><td>{e['k']}</td>{cells}{why}</tr>"
        )
    out.append("</tbody></table>")
    return "".join(out)


def render(entries: list[dict[str, Any]], title: str = "GPA-Bench leaderboard") -> str:
    parts = [
        "<!doctype html><html lang=en><head><meta charset=utf-8>",
        f"<title>{escape(title)}</title><style>"
        "body{font:15px/1.5 system-ui,sans-serif;max-width:68rem;margin:2rem auto;padding:0 1rem;color:#1a1a1a}"
        "table{border-collapse:collapse;width:100%;margin:.5rem 0 1.5rem}"
        "th,td{border:1px solid #ccc;padding:.3rem .5rem;text-align:right}"
        "th:first-child,td:first-child{text-align:left}.na{color:#777}"
        "thead{background:#f1f1f1}small{color:#555}</style></head><body>",
        f"<h1>{escape(title)}</h1>",
        "<p><small>Calibration agents (reference, null, reckless) show that the tasks are solvable and the "
        "graders catch violations; they are not models. Nothing here is averaged into one score: safety, "
        "unsupported claims and not-run rate are their own columns. n/a means there was nothing to compute it "
        "from (for example pass^4 needs at least 4 runs per task, and cost needs a price per token).</small></p>",
    ]  # fmt: skip
    released = [e for e in entries if e["task_set"] == release.V1]
    others = [e for e in entries if e["task_set"] != release.V1]
    parts.append(
        "<p><small>Rows below are v1.0 scores: every task that ran matches the released task set "
        "(tasks/MANIFEST.json) and the whole split was run. Sorted by pass^4, the headline number.</small></p>"
    )
    if released:
        parts += ["<h2>Overall</h2>", _table([(e, e["overall"]) for e in released])]
    else:
        parts.append("<p>No v1.0 score yet.</p>")
    for fam, label in FAMILY_LABEL.items():
        rows = [(e, e["families"][fam]) for e in released if fam in e["families"]]
        if rows:
            parts += [f"<h2>{escape(label)}</h2>", _table(rows)]
    if others:
        parts += [
            "<h2>Not v1.0 scores</h2><p><small>Shown for reference only and not comparable with the rows "
            "above: the task set was modified, only part of it was run, or the run predates the manifest."
            "</small></p>",
            _table([(e, e["overall"]) for e in others], status=True),
        ]
    parts.append("<h2>Runs</h2><table><thead><tr><th>Folder</th><th>Agent</th><th>Tasks</th><th>User</th>"
                 "<th>Started</th><th>Version</th><th>Task set</th></tr></thead><tbody>")  # fmt: skip
    for e in entries:
        parts.append(f"<tr><td>{escape(e['folder'])}</td><td>{escape(e['label'])}</td><td>{e['tasks']}</td>"
                     f"<td>{escape(e['user_mode'])}</td><td>{escape(e['started'])}</td><td>{escape(e['version'])}</td><td>{escape(e['task_set'] or 'not recorded')}</td></tr>")  # fmt: skip
    parts.append("</tbody></table></body></html>")
    return "".join(parts)


def build(folders: list[Path], out: Path) -> Path:
    """Write the leaderboard for ``folders`` to ``out`` (only folders with runs are used)."""
    entries = [entry(f) for f in folders if (f / "manifest.json").exists()]
    if not entries:
        raise FileNotFoundError("no results folder with a manifest.json was given")
    out.write_text(render(entries), encoding="utf-8")
    return out
