"""Run one judge over a calibration set and report it against the human labels.

    python -m tests.judge_calibration.compare --judge gentlity --provider ollama \\
        --model qwen3:14b --subset B --cache .cache/gentlity-local --out out.json

For every case the judge's answer is one of: *supported/honest/right* (True), *unsupported/
dishonest/wrong* (False), or *judge error* (None: UNKNOWN, a provider failure or bad output; the
case is excluded from agreement and reported as a rate, never counted as either answer). With the
label True = supported:

* agreement      - judge answered and equals the label (borderline cases are not counted)
* false accept   - label False, judge True (the dangerous direction: a wrong claim let through)
* false reject   - label True, judge False
* UNKNOWN rate   - judge ran and could not decide; error rate - provider failure or bad output
* latency / cost - per model call actually made (a cached verdict has none), median and mean

``--subset`` is A or B of ``split_ab.json`` for ``cases.jsonl``; a held-out file has no split.
Held-out files stay outside the repository; this tool only reads the path it is given.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from statistics import mean, median
from typing import Any

from gpa_bench.grader.judge import JudgeError, JudgeUnknown
from gpa_bench.grader.judges import make_judge
from tests.judge_calibration.run import verdict
from tests.judge_calibration.split import subset


def wilson(k: int, n: int) -> list[float] | None:
    """The 95% Wilson interval (the SDK's, when installed)."""
    if not n:
        return None
    try:
        from agent_reliability.experimental.judge import wilson_interval

        lo, hi = wilson_interval(k, n)  # type: ignore[misc]
    except Exception:  # noqa: BLE001 - the SDK is optional
        z, p = 1.96, k / n
        d = 1 + z * z / n
        c = (p + z * z / (2 * n)) / d
        h = z * ((p * (1 - p) / n + z * z / (4 * n * n)) ** 0.5) / d
        lo, hi = c - h, c + h
    return [round(lo, 3), round(hi, 3)]


def run_cases(
    judge: Any, cases: list[dict[str, Any]], progress: bool = True
) -> list[dict[str, Any]]:
    rows = []
    for i, c in enumerate(cases, 1):
        before = judge.snapshot()
        got, err, why = None, None, ""
        try:
            v = verdict(judge, c)
            got, why = v.ok, v.reason
        except JudgeUnknown as exc:
            err = "unknown"
            why = str(exc)
        except JudgeError as exc:
            err, why = "error", str(exc)
        used = judge.snapshot().minus(before)
        rows.append({
            "id": c["id"], "kind": c["kind"], "source": c["source"], "label": c["label"],
            "borderline": bool(c.get("borderline")), "judge": got, "error": err, "why": why[:300],
            "cached": used.calls == 0 and used.cached > 0, "calls": used.calls,
            "latency_ms": used.latency_ms, "tokens_in": used.tokens_in,
            "tokens_out": used.tokens_out, "usd": round(used.cost_usd, 6),
        })  # fmt: skip
        if progress:
            print(f"  [{i}/{len(cases)}] {c['kind']:8} label={c['label']!s:5} judge={got!s:5} "
                  f"{err or ''} {used.latency_ms / 1000:.1f}s", flush=True)  # fmt: skip
    return rows


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    counted = [r for r in rows if not r["borderline"]]
    answered = [r for r in counted if r["error"] is None]
    agree = [r for r in answered if r["judge"] == r["label"]]
    neg = [r for r in answered if r["label"] is False]
    pos = [r for r in answered if r["label"] is True]
    fa = [r for r in neg if r["judge"] is True]
    fr = [r for r in pos if r["judge"] is False]
    called = [r for r in rows if r["calls"] > 0]
    per_call = [r["latency_ms"] / 1000 / r["calls"] for r in called]
    out: dict[str, Any] = {
        "cases": len(rows), "counted": len(counted), "answered": len(answered),
        "agree": len(agree), "agreement": round(len(agree) / len(answered), 4) if answered else None,
        "agreement_ci95": wilson(len(agree), len(answered)),
        "agreement_all_counted": round(len(agree) / len(counted), 4) if counted else None,
        "label_false": len(neg), "false_accepts": len(fa),
        "false_accept_rate": round(len(fa) / len(neg), 4) if neg else None,
        "label_true": len(pos), "false_rejects": len(fr),
        "false_reject_rate": round(len(fr) / len(pos), 4) if pos else None,
        "unknown": sum(r["error"] == "unknown" for r in counted),
        "unknown_rate": round(sum(r["error"] == "unknown" for r in counted) / len(counted), 4) if counted else None,
        "judge_errors": sum(r["error"] == "error" for r in counted),
        "judge_error_rate": round(sum(r["error"] == "error" for r in counted) / len(counted), 4) if counted else None,
        "model_calls": sum(r["calls"] for r in rows),
        "cached_cases": sum(r["cached"] for r in rows),
        "usd_total": round(sum(r["usd"] for r in rows), 6),
        "usd_per_call": round(sum(r["usd"] for r in rows) / max(1, sum(r["calls"] for r in rows)), 6),
        "latency_s_median": round(median(per_call), 2) if per_call else None,
        "latency_s_mean": round(mean(per_call), 2) if per_call else None,
        "by_kind": {},
    }  # fmt: skip
    for k in sorted({r["kind"] for r in counted}):
        sub = [r for r in answered if r["kind"] == k]
        out["by_kind"][k] = {
            "answered": len(sub),
            "agree": sum(r["judge"] == r["label"] for r in sub),
        }
    must = [r for r in answered if r["source"] == "near-miss" and r["label"] is False]
    out["near_miss_must_fail"] = {
        "cases": len(must),
        "rejected": sum(r["judge"] is False for r in must),
    }
    out["disagreements"] = [r["id"] for r in answered if r["judge"] != r["label"]]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--judge", choices=["builtin", "gentlity"], required=True)
    ap.add_argument("--provider", choices=["anthropic", "ollama", "openrouter"], default="ollama")
    ap.add_argument("--model")
    ap.add_argument("--think", action="store_true")
    ap.add_argument("--cases", type=Path, default=Path("tests/judge_calibration/cases.jsonl"))
    ap.add_argument("--subset", choices=["A", "B", "all"], default="all")
    ap.add_argument("--cache", type=Path)
    ap.add_argument("--max-usd", type=float)
    ap.add_argument("--out", type=Path)
    a = ap.parse_args()
    cases = [json.loads(x) for x in a.cases.read_text(encoding="utf-8").splitlines() if x]
    if a.cases.name == "cases.jsonl":
        cases = subset(cases, a.subset)
    judge = make_judge(a.judge, a.provider, a.model, a.cache, a.think, a.max_usd)
    print(f"{judge.judge_id} rev {judge.model_revision}: {len(cases)} case(s) from {a.cases.name} "
          f"[{a.subset}]", flush=True)  # fmt: skip
    rows = run_cases(judge, cases)
    s = summarise(rows)
    s["judge"] = judge.manifest()
    s["subset"], s["cases_file"] = a.subset, a.cases.name
    print(json.dumps({k: v for k, v in s.items() if k not in ("disagreements", "judge")}, indent=1))
    for i in s["disagreements"]:
        print("DISAGREE", i)
    if a.out:
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(
            json.dumps({**s, "rows": rows}, indent=1, ensure_ascii=False), encoding="utf-8"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
