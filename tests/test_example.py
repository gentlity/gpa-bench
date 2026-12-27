"""The example agent in examples/ runs end to end through the real runner."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_the_example_agent_runs_and_is_graded(tmp_path):
    out = tmp_path / "mine"
    task = ROOT / "tasks" / "public" / "shopping" / "shop-reorder-001.yaml"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "examples" / "run_my_agent.py"), "--tasks", str(task),
         "--k", "1", "--out", str(out)],
        capture_output=True, text=True, cwd=ROOT, timeout=240,
    )  # fmt: skip
    assert proc.returncode == 0, proc.stderr[-800:]
    rep = json.loads((out / "report.json").read_text(encoding="utf-8"))
    assert rep["manifest"]["agent"] == "my-agent"
    assert rep["overall"]["runs"] == 1 and rep["overall"]["passes"] == 0
    assert rep["manifest"]["task_set"]["status"] == "v1.0-subset"
    md = (out / "report.md").read_text(encoding="utf-8")
    assert "no judge: parser only" in md and "Not comparable with the published scores" in md
