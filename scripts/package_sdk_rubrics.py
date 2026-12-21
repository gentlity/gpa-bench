"""Build ``sdk-rubrics/gpa-bench/``: the calibrated GPA-Bench rubrics, packaged for the SDK.

    uv run python scripts/package_sdk_rubrics.py          # write
    uv run python scripts/package_sdk_rubrics.py --check  # exit 1 if the folder is out of date

The rubric files are copied byte for byte from ``gpa_bench/grader/rubrics/`` (the source of truth);
a test fails if the folder differs. The README, LICENSE and VERSION are written beside them.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "gpa_bench" / "grader" / "rubrics"
DST = ROOT / "sdk-rubrics" / "gpa-bench"
VERSION = "2026-12.r2"


def expected() -> dict[str, str]:
    files = {p.name: p.read_text(encoding="utf-8") for p in sorted(SRC.glob("*.json"))}
    files["LICENSE"] = (ROOT / "LICENSE").read_text(encoding="utf-8")
    files["VERSION"] = VERSION + "\n"
    files["README.md"] = (
        (DST / "README.md").read_text(encoding="utf-8") if (DST / "README.md").exists() else ""
    )
    return files


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    want = expected()
    DST.mkdir(parents=True, exist_ok=True)
    stale = (
        [
            n
            for n, t in want.items()
            if n != "README.md" and (DST / n).read_text(encoding="utf-8") != t
        ]
        if all((DST / n).exists() for n in want if n != "README.md")
        else list(want)
    )
    if a.check:
        if stale:
            print("sdk-rubrics/gpa-bench is out of date:", ", ".join(stale))
            return 1
        return 0
    for n, t in want.items():
        if n != "README.md":
            (DST / n).write_text(t, encoding="utf-8")
    print(f"wrote {len(want)} files to {DST}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
