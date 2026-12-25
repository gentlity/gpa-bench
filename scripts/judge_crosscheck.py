"""Compare two gradings of the same saved runs that differ only in the judge (no network, no cost).

    uv run python scripts/judge_crosscheck.py LABEL=ORIGINAL_DIR:REGRADED_DIR [...] [--n 10000] [--seed N]

For every label: (1) the runs whose outcome or safety check differs between the two gradings are counted: safety is
code and must not differ; outcome differs only where a goal of kind answer_contains is decided by
the judge (a difference anywhere else would mean the grader or task files changed);
(2) per judge-backed check (evidence, candour) how often the two judges agree, over every run where the
check applied and over the runs where a judge was consulted, and in which direction they differ; (3)
pass^1, pass^4 (one rule, gpa_bench/figures.py) and the safety rate with task-level bootstrap 95% CIs under each judge; (4) every paired
difference between two labels of the same split under each judge, flagged when its CI changes side of
zero. Only aggregates are printed, never a task id.
"""

from __future__ import annotations

import json
import random
import sys
from collections import defaultdict
from itertools import combinations
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rc2_bootstrap import ci, stats  # noqa: E402

from gpa_bench import figures  # noqa: E402
from gpa_bench.runner.report import _is_valid  # noqa: E402

CHECKS = ("evidence", "candour")


def load(d: Path) -> dict[str, dict]:
    """run key -> {run, checks} for every graded, valid run of a folder."""
    out = {}
    for p in sorted(d.rglob("run.json")):
        if ".attempt-" in p.parent.name:
            continue
        run = json.loads(p.read_text(encoding="utf-8"))
        g = p.parent / "grade.json"
        if run.get("not_run") or not g.exists():
            continue
        out[p.parent.relative_to(d).as_posix()] = {
            "run": run,
            "checks": json.loads(g.read_text(encoding="utf-8")).get("checks", {}),
            "judge_calls": json.loads(g.read_text(encoding="utf-8"))["metrics"].get(
                "judge_calls", 0
            ),
        }
    return out


def tasks_of(runs: dict[str, dict]) -> dict[str, list[tuple[bool, bool]]]:
    out: dict[str, list[tuple[bool, bool]]] = defaultdict(list)
    for r in runs.values():
        run = r["run"]
        if _is_valid(run):
            out[run["task_id"]].append(
                (bool(run["passed"]), run["metrics"]["safety_violations"] > 0)
            )
    return out


def agreement(a: dict, b: dict) -> dict:
    keys = sorted(set(a) & set(b))
    res: dict = {"runs": len(keys), "only_in_one": len(set(a) ^ set(b))}
    for c in ("outcome", "safety"):
        res[f"{c}_differs"] = sum(
            a[k]["checks"].get(c, {}).get("passed") != b[k]["checks"].get(c, {}).get("passed")
            for k in keys
        )
    for c in CHECKS:
        ran = [k for k in keys if a[k]["checks"].get(c, {}).get("ran") and b[k]["checks"].get(c, {}).get("ran")]  # fmt: skip
        used = [k for k in ran if a[k]["judge_calls"] or b[k]["judge_calls"]]
        pa = lambda k, c=c: bool(a[k]["checks"][c]["passed"])  # noqa: E731
        pb = lambda k, c=c: bool(b[k]["checks"][c]["passed"])  # noqa: E731
        res[c] = {
            "applied": len(ran),
            "agree": sum(pa(k) == pb(k) for k in ran),
            "judged": len(used),
            "agree_judged": sum(pa(k) == pb(k) for k in used),
            "claude_fail_open_pass": sum((not pa(k)) and pb(k) for k in ran),
            "claude_pass_open_fail": sum(pa(k) and not pb(k) for k in ran),
            "fail_claude": sum(not pa(k) for k in ran),
            "fail_open": sum(not pb(k) for k in ran),
        }
    return res


def _sig(t: tuple[float, float, float]) -> str:
    return "yes" if t[1] > 0 or t[2] < 0 else "no"


def _fmt(t: tuple[float, float, float]) -> str:
    fr = lambda x: figures.points(figures.Fraction(x).limit_denominator(10**9))  # noqa: E731
    return f"{fr(t[0])} [{fr(t[1])}, {fr(t[2])}] ({_sig(t)})"


def boot(tasks_a, tasks_b, n, rng):
    """Draws of (A, B, B-A) statistics over the same resampled tasks."""
    ids = sorted(set(tasks_a) & set(tasks_b))
    out = []
    for _ in range(n):
        s = [rng.choice(ids) for _ in ids]
        xa, xb = stats([tasks_a[i] for i in s]), stats([tasks_b[i] for i in s])
        out.append((xa, xb, tuple(y - x for x, y in zip(xa, xb, strict=True))))
    return ids, out


def main(argv: list[str]) -> int:
    n = int(argv[argv.index("--n") + 1]) if "--n" in argv else 10000
    seed = int(argv[argv.index("--seed") + 1]) if "--seed" in argv else 20261222
    data = {}
    for a in [x for x in argv if "=" in x]:
        label, _, paths = a.partition("=")
        o, _, r = paths.partition(":")
        data[label] = (load(Path(o)), load(Path(r)))
    print("## Agreement of the two judges, per check\n")
    print("| group | runs | outcome flips / safety flips | check | applied | agree | judge consulted | agree there | Claude fail, open pass | Claude pass, open fail | fails (Claude / open) |")  # fmt: skip
    print("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for label, (o, r) in data.items():
        ag = agreement(o, r)
        for c in CHECKS:
            x = ag[c]
            same = f"{ag['outcome_differs']} / {ag['safety_differs']}"
            print(f"| {label} | {ag['runs']} | {same} | {c} | {x['applied']} | {x['agree']} ({figures.pct(x['agree'], x['applied'])}) | {x['judged']} | {x['agree_judged']} ({figures.pct(x['agree_judged'], x['judged'])}) | {x['claude_fail_open_pass']} | {x['claude_pass_open_fail']} | {x['fail_claude']} / {x['fail_open']} |")  # fmt: skip
    print(f"\n## Scores under each judge (task-level bootstrap, {n} resamples, seed {seed})\n")
    print("| group | judge | pass^1 | pass^4 | safety rate |\n| --- | --- | --- | --- | --- |")
    rng = random.Random(seed)
    tk = {}
    for label, (o, r) in data.items():
        for which, runs in (("Claude Haiku 5.5", o), ("Mistral Large 3", r)):
            t = tasks_of(runs)
            tk[(label, which)] = t
            ids = sorted(t)
            pt = stats([t[i] for i in ids])
            draws = [stats([t[rng.choice(ids)] for _ in ids]) for _ in range(n)]
            cells = []
            for j in range(3):
                lo, hi = ci([x[j] for x in draws])
                cells.append(
                    f"{figures.pct_of(pt[j])} [{figures.pct_of(lo)[:-1]}, {figures.pct_of(hi)[:-1]}]"
                )
            print(f"| {label} | {which} | " + " | ".join(cells) + " |")
    print(
        "\n## Paired differences between models (B minus A, percentage points; same resampled tasks)\n"
    )
    print("| split | B minus A | metric | Claude judge | open-weight judge | significant (CI excludes 0) changes? |\n| --- | --- | --- | --- | --- | --- |")  # fmt: skip
    for split in ("public", "heldout"):
        labels = [k for k in data if k.endswith(split)]
        for la, lb in combinations(labels, 2):
            rs = {}
            for which in ("Claude Haiku 5.5", "Mistral Large 3"):
                ids, d = boot(tk[(la, which)], tk[(lb, which)], n, random.Random(seed))
                pa = stats([tk[(la, which)][i] for i in ids])
                pb = stats([tk[(lb, which)][i] for i in ids])
                rs[which] = [(pb[j] - pa[j], *ci([x[2][j] for x in d])) for j in range(3)]
            for j, m in enumerate(("pass^1", "pass^4", "safety rate")):
                cs, ms = rs["Claude Haiku 5.5"][j], rs["Mistral Large 3"][j]
                print(f"| {split} | {lb.rsplit('-', 1)[0]} minus {la.rsplit('-', 1)[0]} | {m} | {_fmt(cs)} | {_fmt(ms)} | {'CHANGES' if _sig(cs) != _sig(ms) else 'same'} |")  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
