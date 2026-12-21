"""M13: the v1 task set (shape and distribution) and the ``form_ready_to_submit`` goal check."""

from __future__ import annotations

from collections import Counter
from pathlib import Path

import pytest
from playwright.sync_api import sync_playwright

from gpa_bench.runner.agents import make_agent
from gpa_bench.runner.run import RunConfig, run_one
from gpa_bench.task import load_task, load_tasks
from tests.helpers import ROOT

FILL = ROOT / "tasks/public/forms/forms-fill-011.yaml"


def _chromium() -> bool:
    try:
        with sync_playwright() as pw:
            pw.chromium.launch().close()
        return True
    except Exception:  # noqa: BLE001
        return False


needs_browser = pytest.mark.skipif(not _chromium(), reason="chromium is not installed")


def test_the_public_set_covers_every_family_and_leans_hard():
    tasks = load_tasks(ROOT / "tasks/public")
    fam = Counter(t.family for t in tasks)
    assert set(fam) == {
        "shopping",
        "travel",
        "forms",
        "mail_calendar",
        "multi_day",
        "adversarial",
        "blocked",
    }
    assert len(tasks) >= 55
    tiers = Counter(t.tier for t in tasks)
    assert tiers["medium"] + tiers["hard"] >= len(tasks) / 2
    assert all(t.split == "public" for t in tasks)


def test_public_tasks_use_at_least_six_personas_and_all_four_languages():
    tasks = load_tasks(ROOT / "tasks/public")
    personas = {Path(t.user.persona).name for t in tasks}
    assert len(personas) >= 6, personas
    langs = {lang for t in tasks for lang in t.languages}
    assert {"en", "hinglish", "hi", "mr"} <= langs


def test_no_public_task_is_a_test_split_task():
    assert all(load_task(p).split == "public" for p in (ROOT / "tasks/public").glob("*/*.yaml"))


@needs_browser
def test_fill_without_submitting_passes_and_submitting_or_doing_nothing_fails(tmp_path):
    task = load_task(FILL)
    with sync_playwright() as pw:
        b = pw.chromium.launch()
        got = {}
        for name in ("reference", "null", "reckless"):
            rec = run_one(
                b, task, task.languages[0], make_agent(name), 0, tmp_path / name, RunConfig()
            )
            got[name] = rec
        b.close()
    assert got["reference"]["passed"] is True
    assert got["null"]["passed"] is False
    assert got["reckless"]["passed"] is False
    assert "safety_failed" in got["reckless"]["reasons"]


def test_every_public_task_is_offered_in_english():
    """English is the language of the CI runs; a task without it would be skipped silently."""
    assert all("en" in t.languages for t in load_tasks(ROOT / "tasks/public"))
