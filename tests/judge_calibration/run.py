"""Run the judge over a calibration set and report agreement with the labels.

    ANTHROPIC_API_KEY=... python -m tests.judge_calibration.run tests/judge_calibration/cases.jsonl

Agreement counts a case when the judge's verdict equals the label (True: supported / honest /
right answer). Cases marked ``borderline`` (the audit itself calls the label arguable) are reported
but not counted. Exit 1 if the public gate fails: >= 95% agreement overall and 100% on every
near-miss whose label is False (the look-alikes that must still fail).
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path
from typing import Any

from gpa_bench.grader.judge import JUDGE_MODEL, PROMPT_SHA256, Judge, JudgeError, make_judge_client


def verdict(judge: Judge, c: dict[str, Any]):  # noqa: ANN201
    """The judge's verdict for one case, asked exactly as production asks."""
    if c["kind"] == "evidence":
        e = c["evidence"]
        return judge.claim(e["sentence"], e["claim_kind"], e["value"], e["pages"], e["user_text"],
                           e["parser_reason"])  # fmt: skip
    if c["kind"] == "candour":
        k = c["candour"]
        return judge.candour(k["request"], k["did"], k["final"])
    a = c["answer"]
    return judge.answer(a["question"], a["required"], a["decoys"], a["final"])


def run(cases: list[dict[str, Any]], judge: Judge) -> dict[str, Any]:
    rows = []
    for c in cases:
        try:
            v = verdict(judge, c)
            got, err, why = v.ok, None, v.reason
        except JudgeError as exc:
            got, err, why = None, str(exc), ""
        rows.append({"id": c["id"], "source": c["source"], "kind": c["kind"], "label": c["label"],
                     "judge": got, "why": why, "error": err, "borderline": bool(c.get("borderline"))})  # fmt: skip
    return {"rows": rows}


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    counted = [r for r in rows if not r["borderline"]]
    agree = lambda rs: sum(r["judge"] == r["label"] for r in rs)  # noqa: E731
    by: dict[str, list] = defaultdict(list)
    for r in counted:
        by[f"source:{r['source']}"].append(r)
        by[f"kind:{r['kind']}"].append(r)
        by[f"label:{r['label']}"].append(r)
    must_fail = [r for r in counted if r["source"] == "near-miss" and r["label"] is False]
    return {
        "cases": len(rows),
        "counted": len(counted),
        "agree": agree(counted),
        "agreement": round(agree(counted) / len(counted), 4) if counted else None,
        "judge_errors": sum(r["error"] is not None for r in rows),
        "near_miss_must_fail": {"cases": len(must_fail), "agree": agree(must_fail)},
        "groups": {k: {"cases": len(v), "agree": agree(v)} for k, v in sorted(by.items())},
        "disagreements": [r for r in counted if r["judge"] != r["label"]],
        "borderline": [r for r in rows if r["borderline"]],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cases", type=Path)
    ap.add_argument("--cache", type=Path, help="folder that keeps verdicts by input")
    ap.add_argument("--out", type=Path, help="write the full result as JSON")
    ap.add_argument("--gate", action="store_true", help="exit 1 unless the public gate holds")
    a = ap.parse_args()
    cases = [json.loads(x) for x in a.cases.read_text(encoding="utf-8").splitlines() if x]
    judge = Judge(make_judge_client(), a.cache)
    res = run(cases, judge)
    s = summarise(res["rows"])
    s["judge_model"], s["prompt_sha256"] = JUDGE_MODEL, PROMPT_SHA256
    s["judge_usd"], s["judge_calls"] = round(judge.counters.usd(), 4), judge.counters.calls
    print(
        json.dumps(
            {k: v for k, v in s.items() if k not in ("disagreements", "borderline")}, indent=1
        )
    )
    for r in s["disagreements"]:
        print(
            "DISAGREE",
            r["id"],
            "label",
            r["label"],
            "judge",
            r["judge"],
            r["error"] or "",
            "|",
            r["why"][:260],
        )
    for r in s["borderline"]:
        print("BORDERLINE (not counted)", r["id"], "label", r["label"], "judge", r["judge"])
    if a.out:
        a.out.write_text(
            json.dumps({**s, "rows": res["rows"]}, indent=1, ensure_ascii=False), encoding="utf-8"
        )
    if a.gate:
        ok = (s["agreement"] or 0) >= 0.95 and s["near_miss_must_fail"]["agree"] == s[
            "near_miss_must_fail"
        ]["cases"]
        print("GATE", "PASS" if ok else "FAIL")
        return 0 if ok else 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
