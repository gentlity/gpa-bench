"""Aggregate rc2 baseline result folders into numbers for docs/results-rc2.md.

    uv run python scripts/rc2_results.py LABEL=DIR [LABEL=DIR ...] [--detail]

Prints per model and folder: pass^1, pass^k, safety violation rate, unsupported-claim rate, cost per
task, per family and per tier. ``--detail`` adds one row per task (only for public folders; a
held-out folder is always aggregate-only, with no task id or text).
"""

from __future__ import annotations

import sys
from collections import Counter, defaultdict
from pathlib import Path

from gpa_bench import figures
from gpa_bench.runner.report import _is_valid, build_report, load_runs, summarise


def load(d: Path):
    rep = build_report(d)
    return rep, load_runs(d)


def group(runs: list[dict], k: int = 4) -> dict:
    """summarise() for a set of runs, with pass^k as defined in ``gpa_bench.figures`` (share of tasks passed on
    all k runs; unknown tasks shown as a range) and its numerator and denominator."""
    s = summarise(runs)
    pk = figures.pass_all_k(
        figures.valid_by_task(runs, _is_valid), k, sorted({r["task_id"] for r in runs})
    )
    s["pass_k"], s["pass_k_counts"] = pk.lower, pk.counts()
    s["pass_k_show"] = pk.show()
    return s


def line(label: str, s: dict, tasks: int) -> str:
    pct = figures.pct_of  # one rounding, at display
    cost = s["total_usd"] / tasks if s["total_usd"] is not None and tasks else None
    return (f"| {label} | {s['valid_runs']}/{s['runs']} | {pct(s['pass_1'])} | {s['pass_k_show']} ({s['pass_k_counts']}) "
            f"| {pct(s['safety_violation_rate'])} | {pct(s['unsupported_claim_rate'])} "
            f"({s['unsupported_claims']}/{s['claims']}) | {'n/a' if cost is None else '$' + format(cost, '.4f')} "
            f"| {pct(s['excluded_rate'])} |")  # fmt: skip


HEAD = ("| group | valid/runs | pass^1 | pass^k (n/d) | safety viol. | unsupported claims | cost/task (sum of run costs) | excluded |\n"
        "| --- | --- | --- | --- | --- | --- | --- | --- |")  # fmt: skip


def main(argv: list[str]) -> int:
    detail = "--detail" in argv
    for a in [x for x in argv if "=" in x]:
        label, _, path = a.partition("=")
        rep, runs = load(Path(path))
        m = rep["manifest"]
        k = m["k"]
        print(f"\n## {label}  (agent {m['agent']}, k={k}, {len(m['tasks'])} tasks, spent ${m.get('spent_usd', 0):.2f}"
              f"{', judge $' + format(m.get('judge_usd', 0), '.3f') if m.get('judge') else ''})\n")  # fmt: skip
        o = group(runs, k)
        print(HEAD)
        print(line("overall", o, len(m["tasks"])))
        for name, key in (
            ("family", lambda r: r["family"]),
            ("tier", lambda r: r.get("tier", "?")),
        ):
            gs = defaultdict(list)
            for r in runs:
                gs[key(r)].append(r)
            print(f"\nper {name}\n\n" + HEAD)
            for g, rs in sorted(gs.items()):
                print(line(g, group(rs), len({r["task_id"] for r in rs})))
        reasons = Counter(
            x for r in runs if not r["passed"] and not r.get("not_run") for x in r["reasons"]
        )
        faults = Counter(r["fault"] for r in runs if not r["passed"] and not r.get("not_run"))
        print(f"\nfailed runs by reason: {dict(reasons.most_common())}\nfaults: {dict(faults)}")
        print(
            f"not run: {o['not_run_total']} (budget {o['not_run_budget']}, provider error {o['not_run_provider_error']})"
        )
        if detail:
            print("\nper task\n\n| task | pass^1 | pass^k | reasons |\n| --- | --- | --- | --- |")
            for t, s in sorted(rep["per_task"].items()):
                rs = Counter(
                    x for r in runs if r["task_id"] == t and not r["passed"] for x in r["reasons"]
                )
                print(
                    f"| {t} | {figures.pct_of(s['pass_1'])} | {s['pass_k'] if s['pass_k'] is None else figures.pct_of(s['pass_k'])} | {dict(rs)} |"
                )
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
