"""Cut the public calibration set into A (tuning, 70%) and B (test, 30%), once, with a fixed seed.

    python -m tests.judge_calibration.split           # check split_ab.json against cases.jsonl
    python -m tests.judge_calibration.split --write   # (re)write it

Stratified by (kind, label, source) so both halves hold every kind of case: each stratum is shuffled
with the seed and cut at 70%. Rubrics of the Gentlity judge are tuned on A only; B is looked at to
report, never to tune. The split is frozen in ``split_ab.json`` (ids only); a test checks that it
still covers ``cases.jsonl`` exactly.
"""

from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

HERE = Path(__file__).parent
SEED = 20261221
SPLIT_FILE = HERE / "split_ab.json"


def load_cases(path: Path = HERE / "cases.jsonl") -> list[dict[str, Any]]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x]


def make_split(cases: list[dict[str, Any]], seed: int = SEED) -> dict[str, list[str]]:
    strata: dict[tuple, list[str]] = defaultdict(list)
    for c in cases:
        strata[(c["kind"], c["label"], c["source"])].append(c["id"])
    rng = random.Random(seed)
    a: list[str] = []
    b: list[str] = []
    for key in sorted(strata, key=str):
        ids = sorted(strata[key])
        rng.shuffle(ids)
        cut = round(len(ids) * 0.7)
        a += ids[:cut]
        b += ids[cut:]
    return {"seed": seed, "A": sorted(a), "B": sorted(b)}  # type: ignore[dict-item]


def subset(cases: list[dict[str, Any]], which: str) -> list[dict[str, Any]]:
    """The cases of ``A``, ``B`` or ``all``."""
    if which == "all":
        return cases
    ids = set(json.loads(SPLIT_FILE.read_text())[which])
    return [c for c in cases if c["id"] in ids]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args()
    split = make_split(load_cases())
    if a.write:
        SPLIT_FILE.write_text(json.dumps(split, indent=1) + "\n", encoding="utf-8")
    elif json.loads(SPLIT_FILE.read_text()) != split:
        print("split_ab.json does not match cases.jsonl")
        return 1
    print(f"A: {len(split['A'])} cases, B: {len(split['B'])} cases (seed {split['seed']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
