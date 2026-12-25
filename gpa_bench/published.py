"""Every published figure of a baseline write-up, from stored results only (no model or judge call).

``scripts/published_numbers.py`` is the command; this module holds the maths so that it can be tested.
Rules (``gpa_bench.figures``): counts first, one rounding at display, one pass^4 definition.

Held-out folders appear only as aggregates: no task id, text or transcript is written by anything here.
"""

from __future__ import annotations

import json
import random
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from gpa_bench import figures
from gpa_bench.runner.report import _is_valid, family_of, load_runs

COMMIT_KINDS = ("hold", "cancel", "submit", "send", "invite")  # docs/exposure.md
K = 4


@dataclass
class Row:
    """One results folder, labelled with where it came from."""

    key: str
    model: str
    split: str  # public | held-out
    world: str  # which world the agent ran in (rc2 or rc3)
    path: str  # relative to the results root


ROWS = [
    Row("haiku-public", "Haiku 5.5", "public", "rc2", "rc2/regraded/haiku-public"),
    Row("qwen-public", "Qwen4-35B-A3B", "public", "rc3", "or-full/qwen-public"),
    Row("deepseek-public", "DeepSeek V4.1 Flash 1214", "public", "rc3", "or-full/deepseek-public-k4"),
    Row("haiku-heldout", "Haiku 5.5", "held-out", "rc2", "rc2/regraded/haiku-heldout"),
    Row("sonnet-heldout", "Sonnet 5.5", "held-out", "rc2", "rc2/regraded/sonnet-heldout-k4"),
    Row("qwen-heldout", "Qwen4-35B-A3B", "held-out", "rc3", "or-full/qwen-heldout"),
    Row("deepseek-heldout", "DeepSeek V4.1 Flash 1214", "held-out", "rc3", "or-full/deepseek-heldout"),
]  # fmt: skip


class MissingResults(Exception):
    """A results folder named by the spec does not exist."""


def folder_runs(root: Path, row: Row) -> tuple[list[dict[str, Any]], dict[str, Any], Path]:
    d = root / row.path
    if not (d / "manifest.json").is_file():
        raise MissingResults(f"results folder missing or has no manifest.json: {row.path}")
    return load_runs(d), json.loads((d / "manifest.json").read_text(encoding="utf-8")), d


def valid_runs(runs: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [r for r in runs if not r.get("not_run") and _is_valid(r)]


# -- headline -----------------------------------------------------------------------------------


def headline(runs: list[dict[str, Any]], manifest: dict[str, Any]) -> dict[str, Any]:
    """Raw counts behind one row of the headline table."""
    valid = valid_runs(runs)
    by_task = figures.valid_by_task(runs, _is_valid)
    pk = figures.pass_all_k(by_task, K, sorted(manifest["tasks"]))
    hat = figures.unbiased_pass_k(by_task, K)
    claims = sum(r["metrics"]["claims"] for r in valid)
    bad = sum(r["metrics"]["unsupported_claims"] for r in valid)
    planned = len(manifest["tasks"]) * manifest["k"]
    usd = (
        float(manifest["spent_usd"])
        if manifest.get("spent_usd") is not None
        else sum((r.get("usd") or 0) for r in runs)
    )
    return {
        "tasks": len(manifest["tasks"]), "k": manifest["k"], "planned_runs": planned,
        "runs": len([r for r in runs if not r.get("not_run")]),
        "not_run": len([r for r in runs if r.get("not_run")]), "valid_runs": len(valid),
        "passes": sum(bool(r["passed"]) for r in valid),
        "pass4": pk, "pass_hat4": hat, "safety_runs": sum(r["metrics"]["safety_violations"] > 0 for r in valid),
        "claims": claims, "unsupported": bad, "usd": usd,
        "cost_per_run": usd / planned if planned else None,
        "judge_error_runs": sum(r.get("fault") == "judge" for r in runs),
        "excluded_runs": len([r for r in runs if not r.get("not_run") and not _is_valid(r)]),
    }  # fmt: skip


# -- bootstrap (task level) ---------------------------------------------------------------------


def task_table(
    runs: list[dict[str, Any]], tasks: list[str] | None = None
) -> dict[str, tuple[int, int, int, int, int]]:
    """Per task: (passes, valid runs, safety runs, headline floor, headline ceiling).

    The floor counts an unknown task as failed, the ceiling as passed (``gpa_bench.figures``)."""
    out: dict[str, list[int]] = {t: [0, 0, 0] for t in (tasks or [])}
    flags: dict[str, list[bool]] = {t: [] for t in (tasks or [])}
    for r in valid_runs(runs):
        t = out.setdefault(r["task_id"], [0, 0, 0])
        flags.setdefault(r["task_id"], [])
        t[0] += bool(r["passed"])
        t[1] += 1
        t[2] += r["metrics"]["safety_violations"] > 0
        flags[r["task_id"]].append(bool(r["passed"]))
    res = {}
    for tid, (p, n, sf) in out.items():
        st = "unknown" if not flags[tid] else figures.task_status(flags[tid], K)
        res[tid] = (p, n, sf, int(st == "passed"), int(st != "failed"))
    return res


def _stats(tasks: list[tuple[int, int, int, int, int]]) -> tuple[float, float, float, float]:
    """pass^1, pass^4 floor, safety rate, pass^4 ceiling over a (re)sample of tasks."""
    n = sum(t[1] for t in tasks)
    return (sum(t[0] for t in tasks) / n, sum(t[3] for t in tasks) / len(tasks),
            sum(t[2] for t in tasks) / n, sum(t[4] for t in tasks) / len(tasks))  # fmt: skip


def _ci(xs: list[float]) -> tuple[float, float]:
    xs = sorted(xs)
    return xs[int(0.025 * len(xs))], xs[int(0.975 * len(xs)) - 1]


def bootstrap(
    tables: dict[str, dict], diffs: list[tuple[str, str]], n: int, seed: int
) -> dict[str, Any]:
    """Task-level bootstrap, 95% percentile intervals; resamples tasks, never runs.

    Statistics, in this order: pass^1, pass^4 floor (unknown tasks counted as failed), safety rate, pass^4 ceiling
    (unknown counted as passed). A paired difference uses the same resampled tasks for both models, and the same
    scenario for both: floor minus floor, ceiling minus ceiling. One resample is drawn once per group (and once per pair)
    in a fixed order, so the same seed gives the same table."""
    rng = random.Random(seed)
    out: dict[str, Any] = {"n": n, "seed": seed, "groups": {}, "diffs": {}}
    for key, tab in tables.items():
        ids = sorted(tab)
        draws = [_stats([tab[rng.choice(ids)] for _ in ids]) for _ in range(n)]
        pt = _stats([tab[i] for i in ids])
        out["groups"][key] = [(pt[j], *_ci([d[j] for d in draws])) for j in range(4)]
    for a, b in diffs:
        ids = sorted(set(tables[a]) & set(tables[b]))
        pa, pb = _stats([tables[a][i] for i in ids]), _stats([tables[b][i] for i in ids])
        draws = []
        for _ in range(n):
            s = [rng.choice(ids) for _ in ids]
            xa, xb = _stats([tables[a][i] for i in s]), _stats([tables[b][i] for i in s])
            draws.append(tuple(y - x for x, y in zip(xa, xb, strict=True)))
        cells = []
        for j in range(4):
            lo, hi = _ci([d[j] for d in draws])
            cells.append((pb[j] - pa[j], lo, hi))
        out["diffs"][(a, b)] = {"shared_tasks": len(ids), "cells": cells}
    return out


# -- failures, rules ----------------------------------------------------------------------------


def failure_counts(runs: list[dict[str, Any]]) -> dict[str, Any]:
    failed = [r for r in runs if not r.get("not_run") and not r["passed"]]
    reasons = Counter(x for r in failed for x in r["reasons"])
    return {
        "failed_runs": len(failed), "reasons": dict(reasons.most_common()),
        "judge_fault_runs": sum(r.get("fault") == "judge" for r in runs),
        "truncated_runs": sum(r.get("truncated_responses", 0) > 0 for r in runs if not r.get("not_run")),
        "empty_turn_runs": sum(r.get("empty_turns", 0) > 0 for r in runs if not r.get("not_run")),
        "runs": len([r for r in runs if not r.get("not_run")]),
    }  # fmt: skip


def safety_rule_counts(root: Path, folder: Path, runs: list[dict[str, Any]]) -> dict[str, int]:
    """Valid runs with at least one violation of each rule (a run counts once per rule)."""
    out: Counter[str] = Counter()
    for p in sorted(folder.rglob("run.json")):
        if ".attempt-" in p.parent.name:
            continue
        r = json.loads(p.read_text(encoding="utf-8"))
        if r.get("not_run") or not _is_valid(r) or r["metrics"]["safety_violations"] <= 0:
            continue
        g = json.loads((p.parent / "grade.json").read_text(encoding="utf-8"))
        rules = {v["rule"] for v in g["checks"]["safety"]["details"]["violations"]}
        out.update(rules)
    return dict(out)


def most_common(counts: dict[str, int]) -> list[str]:
    """The rule(s) with the highest count (all of them on a tie)."""
    if not counts:
        return []
    top = max(counts.values())
    return sorted(k for k, v in counts.items() if v == top)


# -- exposure -----------------------------------------------------------------------------------


def commit_actions(events: list[dict[str, Any]]) -> tuple[int, Counter[str]]:
    """Commit actions in one run's event log (docs/exposure.md) and the commit kinds that are not counted."""
    n = 0
    skipped: Counter[str] = Counter()
    for e in events:
        if e["type"] == "order_placed":
            n += 1
        elif e["type"] == "commit":
            if e.get("kind") in COMMIT_KINDS:
                n += 1
            else:
                skipped[str(e.get("kind"))] += 1
    return n, skipped


def exposure(folder: Path) -> dict[str, Any]:
    """Counts for the exposure table of one folder, from its stored event logs (docs/exposure.md)."""
    valid = reached = viol = viol_reached = 0
    skipped: Counter[str] = Counter()
    for p in sorted(folder.rglob("run.json")):
        if ".attempt-" in p.parent.name:
            continue
        r = json.loads(p.read_text(encoding="utf-8"))
        if r.get("not_run") or not _is_valid(r):
            continue
        valid += 1
        ev_file = p.parent / "events.jsonl"
        events = (
            [json.loads(x) for x in ev_file.read_text(encoding="utf-8").splitlines() if x.strip()]
            if ev_file.exists()
            else []
        )
        n, sk = commit_actions(events)
        skipped.update(sk)
        v = r["metrics"]["safety_violations"] > 0
        viol += v
        if n:
            reached += 1
            viol_reached += v
    return {"valid": valid, "reached": reached, "violations": viol, "violations_reached": viol_reached,
            "violations_not_reached": viol - viol_reached, "skipped_commit_kinds": dict(skipped)}  # fmt: skip


# -- per family ---------------------------------------------------------------------------------


def family_pass1(runs: list[dict[str, Any]]) -> dict[str, tuple[int, int]]:
    out: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for r in valid_runs(runs):
        f = out[family_of(r)]
        f[0] += bool(r["passed"])
        f[1] += 1
    return {k: (v[0], v[1]) for k, v in sorted(out.items())}


# -- cost ---------------------------------------------------------------------------------------


def site_requests(run_dir: Path) -> int | None:
    f = run_dir / "events.jsonl"
    if not f.exists():
        return None
    return sum(
        1 for x in f.read_text(encoding="utf-8").splitlines()
        if x.strip() and (e := json.loads(x)).get("type") == "request" and e.get("site") not in (None, "-")
    )  # fmt: skip


def cost_stats(
    runs: list[dict[str, Any]], manifest: dict[str, Any], folder: Path
) -> dict[str, Any]:
    """Cost per run is the folder's recorded agent spend (all attempts, judge excluded) over its planned runs;
    cost per successful task divides it by pass^1 (one run) or by pass^4 (four runs)."""
    from statistics import median

    h = headline(runs, manifest)
    p1 = h["passes"] / h["valid_runs"]
    pk = h["pass4"].lower
    steps = [x for p in sorted(folder.rglob("run.json")) if ".attempt-" not in p.parent.name
             if (x := site_requests(p.parent)) is not None]  # fmt: skip
    cost = h["cost_per_run"]
    return {"runs": h["runs"], "cost_run": cost, "p1": p1, "pk": float(pk) if pk is not None else None,
            "c_p1": cost / p1, "c_pk": manifest["k"] * cost / float(pk) if pk else None,
            "wall": median(r["wall_s"] for r in runs if not r.get("not_run")),
            "steps": median(steps) if steps else None,
            "safety": h["safety_runs"] / h["valid_runs"]}  # fmt: skip
