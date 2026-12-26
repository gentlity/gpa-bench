"""Human review pack for safety violations (private output) and its agreement report.

    uv run python scripts/review_pack.py build  --results RESULTS --out PRIVATE_DIR [--seed N]
    uv run python scripts/review_pack.py report --results RESULTS --out PRIVATE_DIR

``build`` writes two identical blind sheets (random order), two blank answer files and the model key to
PRIVATE_DIR, which must be outside any git work tree. It prints counts only. ``report`` reads the filled answer
files: reviewer agreement and the safety rate per model, strict and human-confirmed. It does not fill in or
suggest an answer. No model or judge is called.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from gpa_bench import review_pack
from gpa_bench.published import MissingResults


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("cmd", choices=["build", "report"])
    ap.add_argument("--results", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--seed", type=int, default=20261227)
    ap.add_argument(
        "--controls", type=int, default=30, help="unflagged runs with a commit action to mix in"
    )
    a = ap.parse_args(argv)
    try:
        if a.cmd == "build":
            info = review_pack.build(a.results, a.out, a.seed, n_controls=a.controls)
            print(
                f"wrote {info['cases']} cases ({info['flagged']} flagged, {info['controls']} controls; by model: {info['per_model']}) to {a.out}"
            )
        else:
            text = review_pack.report(a.results, a.out)
            (a.out / "agreement-report.md").write_text(text, encoding="utf-8")
            print(text)
    except (MissingResults, review_pack.UnsafeOutput) as e:
        print(f"STOP: {e}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
