"""The automated task review runs without model calls and its spot-check sample is fixed."""

from __future__ import annotations

import re
import subprocess
import sys

from tests.helpers import ROOT


def run(tmp_path, seed: int = 2027) -> str:
    out = tmp_path / "review.md"
    subprocess.run(
        [sys.executable, "scripts/task_review.py", "--out", str(out), "--seed", str(seed)],
        cwd=ROOT,
        check=True,
        capture_output=True,
    )
    return out.read_text()


def sample(doc: str) -> list[str]:
    part = doc.split("## 15 tasks for human spot-checking")[1]
    return re.findall(r"^\| ([a-z][a-z0-9-]+) \|", part, re.M)


def test_the_review_flags_the_known_issues_and_the_sample_is_fixed(tmp_path):
    doc = run(tmp_path)
    assert "forms-address-005" in doc and "X1" in doc and "X2" in doc
    ids = sample(doc)
    assert len(ids) == 15 and len(set(ids)) == 15
    assert sample(run(tmp_path)) == ids  # same seed, same list
    assert sample(run(tmp_path, seed=1)) != ids
