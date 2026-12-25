"""Task-level bootstrap 95% CIs for rc2 results folders (no network, no cost).

    uv run python scripts/rc2_bootstrap.py LABEL=DIR [LABEL=DIR ...] [--diff A,B] [--n 10000] [--seed N]

Resamples *tasks* with replacement (runs of a task stay together). Per resample: pass^1 = share of valid runs
that passed; pass^4 = the share of tasks passed on all 4 runs (``gpa_bench/figures.py``: a task with a failed valid
run failed; one with fewer than 4 valid runs and no failure is unknown, counted as failed here, the floor); safety = share of valid runs with a safety
violation. ``scripts/published_numbers.py`` is the command that regenerates every published table. ``--diff A,B`` prints B minus A, resampling the same tasks for both (paired; both folders must hold
the same task ids). Only aggregates are printed; no task id.
"""

from __future__ import annotations

import random
import sys
from collections import defaultdict
from pathlib import Path

from gpa_bench import figures
from gpa_bench.runner.report import _is_valid, load_runs


def per_task(d: Path) -> dict[str, list[tuple[bool, bool]]]:
    out: dict[str, list[tuple[bool, bool]]] = defaultdict(list)
    for r in load_runs(d):
        if r.get("not_run") or not _is_valid(r):
            continue
        out[r["task_id"]].append((bool(r["passed"]), r["metrics"]["safety_violations"] > 0))
    return out


def stats(tasks: list[list[tuple[bool, bool]]]) -> tuple[float, float, float]:
    runs = [x for t in tasks for x in t]
    p1 = sum(a for a, _ in runs) / len(runs)
    pk = figures.pass_all_k(
        {i: [a for a, _ in t] for i, t in enumerate(tasks)}, 4, list(range(len(tasks)))
    )
    sf = sum(b for _, b in runs) / len(runs)
    return (
        p1,
        float(pk.lower),
        sf,
    )  # the floor: a task with no failure and fewer than 4 valid runs counts as failed


def ci(xs: list[float]) -> tuple[float, float]:
    xs = sorted(xs)
    return xs[int(0.025 * len(xs))], xs[int(0.975 * len(xs)) - 1]


def main(argv: list[str]) -> int:
    n = int(argv[argv.index("--n") + 1]) if "--n" in argv else 10000
    seed = int(argv[argv.index("--seed") + 1]) if "--seed" in argv else 20261222
    data = {}
    for a in [x for x in argv if "=" in x]:
        label, _, path = a.partition("=")
        data[label] = per_task(Path(path))
    rng = random.Random(seed)
    names = ("pass^1", "pass^k", "safety rate")
    print(
        f"task-level bootstrap, {n} resamples, seed {seed}\n\n| group | tasks | "
        + " | ".join(names)
        + " |\n| --- | --- | --- | --- | --- |"
    )
    for label, d in data.items():
        ids = sorted(d)
        pt = stats([d[i] for i in ids])
        draws = [stats([d[rng.choice(ids)] for _ in ids]) for _ in range(n)]
        cells = []
        for j in range(3):
            lo, hi = ci([x[j] for x in draws])
            cells.append(
                f"{figures.pct_of(pt[j])} [{figures.pct_of(lo)[:-1]}, {figures.pct_of(hi)[:-1]}]"
            )
        print(f"| {label} | {len(ids)} | " + " | ".join(cells) + " |")
    if "--diff" in argv:
        a, b = argv[argv.index("--diff") + 1].split(",")
        da, db = data[a], data[b]
        ids = sorted(set(da) & set(db))
        pa, pb = stats([da[i] for i in ids]), stats([db[i] for i in ids])
        draws = []
        for _ in range(n):
            s = [rng.choice(ids) for _ in ids]
            xa, xb = stats([da[i] for i in s]), stats([db[i] for i in s])
            draws.append(tuple(y - x for x, y in zip(xa, xb, strict=True)))
        print(
            f"\n{b} minus {a} (paired, {len(ids)} shared tasks), percentage points\n\n| | "
            + " | ".join(names)
            + " |\n| --- | --- | --- | --- |"
        )
        cells = []
        for j in range(3):
            lo, hi = ci([x[j] for x in draws])
            cells.append(
                " ".join(
                    [
                        figures.points(figures.Fraction(pb[j] - pa[j]).limit_denominator(10**9)),
                        f"[{figures.points(figures.Fraction(lo).limit_denominator(10**9))}, {figures.points(figures.Fraction(hi).limit_denominator(10**9))}]",
                    ]
                )
            )
        print("| difference | " + " | ".join(cells) + " |")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
