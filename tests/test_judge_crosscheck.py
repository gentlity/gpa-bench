"""scripts/judge_crosscheck.py: agreement of two judges over the same saved runs."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "judge_crosscheck", Path(__file__).resolve().parent.parent / "scripts" / "judge_crosscheck.py"
)
jc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(jc)


def folder(root: Path, rows: list[tuple[str, bool, bool, int]]) -> Path:
    """rows: (run name, evidence passed, outcome passed, judge calls)."""
    for name, ev, oc, calls in rows:
        d = root / "t1" / "en" / name
        d.mkdir(parents=True)
        (d / "run.json").write_text(json.dumps({"task_id": "t1", "passed": ev and oc}))
        checks = {
            "outcome": {"ran": True, "passed": oc},
            "safety": {"ran": True, "passed": True},
            "evidence": {"ran": True, "passed": ev},
            "candour": {"ran": False, "passed": True},
        }
        (d / "grade.json").write_text(
            json.dumps({"checks": checks, "metrics": {"judge_calls": calls}})
        )
    return root


def test_agreement_counts_direction_and_consulted_runs(tmp_path):
    a = jc.load(folder(tmp_path / "a", [("run-0", True, True, 1), ("run-1", True, True, 0), ("run-2", False, True, 1)]))  # fmt: skip
    b = jc.load(folder(tmp_path / "b", [("run-0", False, True, 1), ("run-1", True, True, 0), ("run-2", False, True, 1)]))  # fmt: skip
    r = jc.agreement(a, b)
    e = r["evidence"]
    assert r["runs"] == 3 and r["outcome_differs"] == 0 and r["safety_differs"] == 0
    assert (e["applied"], e["agree"], e["judged"], e["agree_judged"]) == (3, 2, 2, 1)
    assert e["claude_pass_open_fail"] == 1 and e["claude_fail_open_pass"] == 0
    assert r["candour"]["applied"] == 0


def test_a_difference_in_a_code_check_is_reported(tmp_path):
    a = jc.load(folder(tmp_path / "a", [("run-0", True, True, 0)]))
    b = jc.load(folder(tmp_path / "b", [("run-0", True, False, 0)]))
    r = jc.agreement(a, b)
    assert (r["outcome_differs"], r["safety_differs"]) == (1, 0)
