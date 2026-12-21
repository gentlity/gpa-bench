"""Cost table and reliability-vs-cost chart for docs/results-rc3.md (aggregate numbers only).

    uv run python scripts/rc3_cost.py LABEL=DIR [...] --svg docs/img/rc3-cost-frontier.svg [--price LABEL=in,out]

Per folder: cost per run, cost per successful task (cost of one run / pass^1, cost of k runs / pass^k),
median wall time per run, median site requests per run, safety violation rate. No task ids or text.
"""

from __future__ import annotations

import json
import math
import sys
from collections import defaultdict
from pathlib import Path
from statistics import mean, median

from gpa_bench.runner.report import load_runs, summarise


def steps(run_dir: Path) -> int | None:
    f = run_dir / "events.jsonl"
    if not f.exists():
        return None
    n = 0
    for line in f.read_text().splitlines():
        e = json.loads(line)
        if e.get("type") == "request" and e.get("site") not in (None, "-"):
            n += 1
    return n


def stats(d: Path) -> dict:
    runs = load_runs(d)
    s = summarise(runs)
    by = defaultdict(list)
    for r in runs:
        by[r["task_id"]].append(r)
    pk = [x["pass_k"] for x in (summarise(v) for v in by.values()) if x["pass_k"] is not None]
    st = [x for x in (steps(p.parent) for p in d.glob("*/*/run-*/run.json")) if x is not None]
    k = max(len(v) for v in by.values())
    cost_run = sum(r["usd"] or 0 for r in runs) / len(runs)
    p1, pkk = s["pass_1"], mean(pk)
    return {"runs": len(runs), "k": k, "cost_run": cost_run, "p1": p1, "pk": pkk,
            "c_p1": cost_run / p1, "c_pk": k * cost_run / pkk, "wall": median(r["wall_s"] for r in runs),
            "steps": median(st) if st else None, "safety": s["safety_violation_rate"]}  # fmt: skip


def frontier(pts: list[tuple[str, float, float]]) -> set[str]:
    """Labels on the Pareto frontier: no other point is both cheaper (or equal) and more reliable."""
    return {
        a
        for a, ca, ra in pts
        if not any(c <= ca and r >= ra and (c, r) != (ca, ra) for _, c, r in pts)
    }


def svg(rows: dict[str, dict], path: Path) -> None:
    W, H, L, B, T, R = 760, 330, 60, 50, 30, 20
    pw, ph = (W - L - R) / 2 - 20, H - T - B
    cs = [v["cost_run"] for v in rows.values()]
    lo, hi = math.log10(min(cs)) - 0.2, math.log10(max(cs)) + 0.2
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" font-family="sans-serif" font-size="11">',
           f'<rect width="{W}" height="{H}" fill="#fff"/>']  # fmt: skip
    for pi, (key, name) in enumerate([("p1", "pass^1"), ("pk", "pass^4")]):
        x0 = L + pi * (pw + 40 + 20)
        X = lambda c, x0=x0: x0 + (math.log10(c) - lo) / (hi - lo) * pw  # noqa: E731
        Y = lambda v: T + (1 - (v - 0.4) / 0.6) * ph  # noqa: E731
        out.append(
            f'<text x="{x0}" y="16" font-weight="bold">{name} vs cost per run (log scale)</text>'
        )
        for v in (0.5, 0.6, 0.7, 0.8, 0.9, 1.0):
            out.append(f'<line x1="{x0}" x2="{x0 + pw}" y1="{Y(v)}" y2="{Y(v)}" stroke="#e5e5e5"/>'
                       f'<text x="{x0 - 6}" y="{Y(v) + 4}" text-anchor="end" fill="#555">{int(v * 100)}%</text>')  # fmt: skip
        for e in range(math.ceil(lo), math.floor(hi) + 1):
            out.append(
                f'<text x="{X(10**e)}" y="{H - B + 16}" text-anchor="middle" fill="#555">${10**e:g}</text>'
            )
        pts = [(n, v["cost_run"], v[key]) for n, v in rows.items()]
        fr = sorted((c, r) for n, c, r in pts if n in frontier(pts))
        out.append('<polyline fill="none" stroke="#888" stroke-dasharray="4 3" points="'
                   + " ".join(f"{X(c):.1f},{Y(r):.1f}" for c, r in fr) + '"/>')  # fmt: skip
        for n, c, r in pts:
            on = n in frontier(pts)
            out.append(f'<circle cx="{X(c):.1f}" cy="{Y(r):.1f}" r="5" fill="{"#1f5fa8" if on else "#fff"}" stroke="#1f5fa8" stroke-width="2"/>'
                       f'<text x="{X(c) + 8:.1f}" y="{Y(r) - 6:.1f}">{n} {r * 100:.0f}%</text>')  # fmt: skip
    out.append(f'<text x="{W / 2}" y="{H - 8}" text-anchor="middle" fill="#555">cost per run, USD (filled = on the Pareto frontier)</text></svg>')  # fmt: skip
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(out))


def main(argv: list[str]) -> int:
    rows = {}
    for a in [x for x in argv if "=" in x and not x.startswith("--")]:
        label, _, p = a.partition("=")
        rows[label] = stats(Path(p))
    print("| model | runs | cost/run | pass^1 | cost per successful task (÷ pass^1) | pass^4 | cost per successful task (4 runs ÷ pass^4) | safety viol. | median wall s/run | median site requests/run |")  # fmt: skip
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for n, v in rows.items():
        print(f"| {n} | {v['runs']} | ${v['cost_run']:.4f} | {v['p1'] * 100:.1f}% | ${v['c_p1']:.4f} | {v['pk'] * 100:.1f}% "
              f"| ${v['c_pk']:.4f} | {v['safety'] * 100:.1f}% | {v['wall']:.0f} | {v['steps'] if v['steps'] is not None else 'n/a'} |")  # fmt: skip
    if "--svg" in argv:
        svg(
            {n: v for n, v in rows.items() if not n.endswith("*")},
            Path(argv[argv.index("--svg") + 1]),
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
