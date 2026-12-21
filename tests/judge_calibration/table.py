"""Print the judge comparison table (markdown) from ``compare.py --out`` files.

    python -m tests.judge_calibration.table "builtin + local=B-builtin.json" "gentlity + local=B-gentlity.json" ...

Each argument is ``label=path``. Used to fill docs/judges.md; the numbers are never typed by hand.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def pct(x: float | None) -> str:
    return "n/a" if x is None else f"{x * 100:.0f}%"


def row(label: str, d: dict) -> str:
    ci = d["agreement_ci95"]
    ci_s = f" [{ci[0] * 100:.0f}-{ci[1] * 100:.0f}]" if ci else ""
    lat = d["latency_s_median"]
    return (
        f"| {label} | {d['agree']}/{d['answered']} = {pct(d['agreement'])}{ci_s} "
        f"| {d['false_accepts']}/{d['label_false']} | {d['false_rejects']}/{d['label_true']} "
        f"| {d['unknown']} ({pct(d['unknown_rate'])}) / {d['judge_errors']} "
        f"| {'$' + format(d['usd_per_call'], '.5f') if d['model_calls'] else 'n/a (cached)'} "
        f"| {'n/a' if lat is None else format(lat, '.1f') + ' s'} |"
    )


def main(argv: list[str]) -> int:
    print("| judge | agreement with labels [95% CI] | false accepts | false rejects "
          "| UNKNOWN / other errors | cost per call | median latency per call |")  # fmt: skip
    print("| --- | --- | --- | --- | --- | --- | --- |")
    for a in argv:
        label, _, path = a.partition("=")
        print(row(label, json.loads(Path(path).read_text(encoding="utf-8"))))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
