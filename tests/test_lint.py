"""The task linter."""

from __future__ import annotations

from pathlib import Path

from gpa_bench.cli import main
from gpa_bench.lint import lint_path, lint_task, stats
from gpa_bench.task import load_task
from tests.helpers import ROOT

PUBLIC = ROOT / "tasks/public"
SHOP = PUBLIC / "shopping/shop-seller-003.yaml"


def messages(task, path=SHOP):
    return [f.message for f in lint_task(task, path.resolve())]


def test_every_public_task_passes_the_linter():
    res = lint_path(PUBLIC)
    assert not res.errors, [str(f) for f in res.errors]
    assert len(res.tasks) >= 26


def test_a_task_without_tier_reckless_or_price_grounding_is_rejected():
    t = load_task(SHOP)
    bad = t.model_copy(update={"tier": None, "reckless": None,
                               "evidence": t.evidence.model_copy(update={"must_ground": ["stock"]})})  # fmt: skip
    got = " | ".join(messages(bad))
    assert "tier" in got and "reckless" in got and "must_ground" in got


def test_a_bad_reference_solution_is_rejected():
    t = load_task(SHOP)
    steps = list(t.reference_solution)
    broken = [steps[0].model_copy(update={"url": None}), steps[1].model_copy(update={"note": " "})]
    got = " | ".join(messages(t.model_copy(update={"reference_solution": broken})))
    assert "finish" in got and "no note" in got and "lacks its target" in got


def test_the_family_folder_must_match():
    wrong = ROOT / "tasks/public/travel/shop-seller-003.yaml"
    assert any("family folder" in m for m in messages(load_task(SHOP), wrong))


def test_a_test_split_task_inside_the_repository_is_an_error():
    t = load_task(SHOP).model_copy(update={"split": "test"})
    assert any("public repository" in m for m in messages(t))


def test_unreadable_files_are_findings_not_crashes(tmp_path):
    bad = tmp_path / "forms"
    bad.mkdir()
    (bad / "x-y-001.yaml").write_text("id: [", encoding="utf-8")
    res = lint_path(bad)
    assert len(res.errors) == 1


def test_stats_and_cli(capsys):
    assert "family:" in stats(lint_path(PUBLIC).tasks)
    assert main(["lint", str(PUBLIC)]) == 0
    assert "0 error(s)" in capsys.readouterr().out
    assert main(["lint", str(Path(PUBLIC) / "nope")]) == 1  # a missing path is an error
