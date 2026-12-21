"""Every task starts on its own primary site, and that page loads."""

from __future__ import annotations

import types

import pytest

from gpa_bench.task import load_tasks
from tests.helpers import ROOT, Scenario

TASKS = load_tasks(ROOT / "tasks/public")


@pytest.mark.parametrize("task", TASKS, ids=lambda t: t.id)
def test_start_url_returns_200_on_the_primary_site(task, tmp_path):
    s = Scenario(task, tmp_path)
    assert task.start_url == f"/{task.world.sites[0]}/"
    assert s.c.get(task.start_url).status_code == 200


def test_serve_announces_the_task_start_url(tmp_path, capsys, monkeypatch):
    import gpa_bench.cli as cli

    def stop(_):
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "time", types.SimpleNamespace(sleep=stop))
    cli.main(["serve", "--task", str(ROOT / "tasks/public/travel/travel-hold-001.yaml"),
              "--port", "0", "--out", str(tmp_path)])  # fmt: skip
    assert (
        "/yatrabook/" in capsys.readouterr().out and "/kiranakart/" not in capsys.readouterr().out
    )
