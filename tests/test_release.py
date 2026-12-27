"""v1.0: the frozen task set, its manifest, and what a report says when a task differs."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from gpa_bench import __version__, release
from gpa_bench.cli import main
from gpa_bench.grader.judge import manifest_entry
from gpa_bench.leaderboard import build
from gpa_bench.results_schema import validate
from gpa_bench.runner.report import build_report, format_report
from gpa_bench.task import load_tasks
from tests.test_results import make_folder

ROOT = Path(__file__).resolve().parent.parent
TASK = "shopping/shop-reorder-001.yaml"


def clone(tmp_path: Path) -> Path:
    """A copy of the public tasks, their personas and the manifest, laid out like the repository."""
    (tmp_path / "pyproject.toml").write_text("", encoding="utf-8")
    shutil.copytree(ROOT / "personas", tmp_path / "personas")
    shutil.copytree(ROOT / "tasks" / "public", tmp_path / "tasks" / "public")
    shutil.copy(ROOT / "tasks" / "MANIFEST.json", tmp_path / "tasks" / "MANIFEST.json")
    return tmp_path / "tasks" / "public"


def status(tasks_dir: Path, only: list[str] | None = None) -> dict:
    tasks = load_tasks(tasks_dir)
    if only is not None:
        tasks = [t for t in tasks if t.id in only]
    return release.describe(tasks)


def test_the_version_is_1_0_0_rc4():
    assert __version__ == "1.0.0rc4"
    assert release.RELEASE == "1.0-rc4"
    assert '\nversion = "1.0.0rc4"\n' in (ROOT / "pyproject.toml").read_text(encoding="utf-8")


def test_the_public_tasks_are_exactly_the_released_set():
    info = release.describe(load_tasks(ROOT / "tasks" / "public"))
    assert info["status"] == release.V1, info["problems"]
    manifest = json.loads((ROOT / "tasks" / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["split"] == "public" and manifest["task_count"] == len(manifest["tasks"])
    assert manifest["set_sha256"] == release.PINNED_SET_SHA256["public"]
    assert {e["split"] for e in manifest["tasks"]} == {"public"}


def test_every_manifest_entry_lists_the_yaml_the_fixture_and_the_persona():
    manifest = json.loads((ROOT / "tasks" / "MANIFEST.json").read_text(encoding="utf-8"))
    for e in manifest["tasks"]:
        names = list(e["files"])
        assert any(n.endswith(f"{e['id']}.yaml") for n in names), e["id"]
        assert any("/fixtures/" in n and n.endswith(f"{e['id']}.json") for n in names), e["id"]
        assert any(n.startswith("personas/") for n in names), e["id"]
        assert all(len(h) == 64 for h in e["files"].values())


def test_regenerating_the_manifest_gives_the_same_bytes(tmp_path):
    out = tmp_path / "MANIFEST.json"
    release.write_manifest(load_tasks(ROOT / "tasks" / "public"), out)
    assert out.read_text(encoding="utf-8") == (ROOT / "tasks" / "MANIFEST.json").read_text(
        encoding="utf-8"
    )


def test_a_changed_task_file_is_not_a_v1_score(tmp_path):
    tasks = clone(tmp_path)
    path = tasks / TASK
    path.write_text(path.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
    info = status(tasks)
    assert info["status"] == release.MODIFIED
    assert any("shop-reorder-001" in p and "hash mismatch" in p for p in info["problems"])


def test_a_changed_fixture_or_persona_is_not_a_v1_score(tmp_path):
    for name, rel in (("fixture", "tasks/public/shopping/fixtures/shop-reorder-001.json"),
                      ("persona", "personas/priya.yaml")):  # fmt: skip
        base = tmp_path / name
        base.mkdir()
        clone(base)
        path = base / rel
        path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
        assert status(base / "tasks" / "public")["status"] == release.MODIFIED, name


def test_a_task_that_is_not_in_the_manifest_is_not_a_v1_score(tmp_path):
    tasks = clone(tmp_path)
    new = tasks / "shopping" / "shop-reorder-901.yaml"
    new.write_text(
        (tasks / TASK).read_text(encoding="utf-8").replace("shop-reorder-001", "shop-reorder-901"),
        encoding="utf-8",
    )
    shutil.copy(tasks / "shopping/fixtures/shop-reorder-001.json",
                tasks / "shopping/fixtures/shop-reorder-901.json")  # fmt: skip
    shutil.copy(tasks / "shopping/fixtures/shop-reorder-001.expected.json",
                tasks / "shopping/fixtures/shop-reorder-901.expected.json")  # fmt: skip
    # the loader resolves the copies; the manifest does not list the new id
    info = status(tasks)
    assert info["status"] == release.MODIFIED
    assert any("shop-reorder-901: not in the manifest" in p for p in info["problems"])


def test_editing_the_manifest_to_match_a_changed_task_does_not_help(tmp_path):
    tasks = clone(tmp_path)
    path = tasks / TASK
    path.write_text(path.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
    release.write_manifest(load_tasks(tasks), tmp_path / "tasks" / "MANIFEST.json")
    info = status(tasks)
    assert info["status"] == release.MODIFIED
    assert any("pinned" in p for p in info["problems"])


def test_a_manifest_whose_totals_do_not_add_up_is_refused(tmp_path):
    tasks = clone(tmp_path)
    m = tmp_path / "tasks" / "MANIFEST.json"
    doc = json.loads(m.read_text(encoding="utf-8"))
    doc["tasks"][0]["sha256"] = "0" * 64
    m.write_text(json.dumps(doc), encoding="utf-8")
    info = status(tasks)
    assert info["status"] == release.MODIFIED
    assert any("inconsistent" in p for p in info["problems"])


def test_a_subset_of_the_tasks_is_marked_as_a_subset(tmp_path):
    info = status(clone(tmp_path), only=["shop-reorder-001", "shop-list-011"])
    assert info["status"] == release.V1_SUBSET
    assert info["tasks_not_run"] == 73


def test_no_manifest_means_unfrozen(tmp_path):
    tasks = clone(tmp_path)
    (tmp_path / "tasks" / "MANIFEST.json").unlink()
    assert status(tasks)["status"] == release.UNFROZEN


def test_the_manifest_command_checks_and_writes(tmp_path, capsys):
    assert main(["manifest", "--tasks", str(ROOT / "tasks" / "public"), "--check"]) == 0
    tasks = clone(tmp_path)
    path = tasks / TASK
    path.write_text(path.read_text(encoding="utf-8") + "\n# edited\n", encoding="utf-8")
    assert main(["manifest", "--tasks", str(tasks), "--check"]) == 1
    assert "not a v1.0 score" in capsys.readouterr().out
    assert main(["manifest", "--tasks", str(tasks)]) == 0  # rewriting does not make it released
    assert status(tasks)["status"] == release.MODIFIED


def with_task_set(folder: Path, task_set: dict | None) -> Path:
    f = folder / "manifest.json"
    m = json.loads(f.read_text(encoding="utf-8"))
    if task_set is not None:
        m["task_set"] = task_set
    f.write_text(json.dumps(m), encoding="utf-8")
    return folder


GOOD = {"release": "1.0", "status": "v1.0", "task_sha256": {"shop-list-011": "a" * 64},
        "problems": []}  # fmt: skip
BAD = {"release": "1.0", "status": "modified", "task_sha256": {"shop-list-011": "b" * 64},
       "problems": ["shop-list-011: differs from the released task (hash mismatch)"]}  # fmt: skip
OUTCOMES = {"shop-list-011": [True, True, True, True]}


def test_the_report_says_whether_it_is_a_v1_score(tmp_path):
    judged = with_task_set(make_folder(tmp_path, "ok", OUTCOMES), GOOD)
    m = json.loads((judged / "manifest.json").read_text())
    (judged / "manifest.json").write_text(
        json.dumps(m | manifest_entry(True))
    )  # the published judge
    ok = build_report(judged)
    bad = build_report(with_task_set(make_folder(tmp_path, "bad", OUTCOMES), BAD))
    old = build_report(make_folder(tmp_path, "old", OUTCOMES))
    for rep in (ok, bad, old):
        assert validate(rep) == []
    assert "**v1.0 score.**" in format_report(ok)
    text = format_report(bad)
    assert "not a v1.0 score" in text and "hash mismatch" in text and "**v1.0 score.**" not in text
    assert "Not a v1.0 score" in format_report(old)


def test_require_release_refuses_anything_but_a_full_v1_run(tmp_path, capsys):
    ok = with_task_set(make_folder(tmp_path, "ok", OUTCOMES), GOOD)
    bad = with_task_set(make_folder(tmp_path, "bad", OUTCOMES), BAD)
    sub = with_task_set(make_folder(tmp_path, "sub", OUTCOMES),
                        {**GOOD, "status": "v1.0-subset", "tasks_not_run": 3})  # fmt: skip
    old = make_folder(tmp_path, "old", OUTCOMES)
    assert main(["report", str(ok), "--require-release"]) == 0
    for folder in (bad, sub, old):
        assert main(["report", str(folder), "--require-release"]) == 1
    assert "REFUSED" in capsys.readouterr().err
    assert main(["report", str(bad)]) == 0  # without the flag the report is still written


def test_the_leaderboard_keeps_other_task_sets_out_of_the_v1_table(tmp_path):
    ok = with_task_set(make_folder(tmp_path, "ok", OUTCOMES, agent="baseline_llm:good"), GOOD)
    bad = with_task_set(make_folder(tmp_path, "bad", OUTCOMES, agent="baseline_llm:edited"), BAD)
    page = build([ok, bad], tmp_path / "lb.html").read_text(encoding="utf-8")
    head, _, tail = page.partition("Not v1.0 scores")
    assert "baseline_llm:good" in head and "baseline_llm:edited" not in head
    assert "baseline_llm:edited" in tail and "modified" in tail


def test_regrade_records_the_task_set_that_was_used(tmp_path):
    from gpa_bench.runner.regrade import regrade_folder

    folder = make_folder(tmp_path, "src", {"shop-list-011": []})  # no runs to re-grade
    with_task_set(folder, BAD)
    tasks = load_tasks(ROOT / "tasks" / "public")
    regrade_folder(folder, tmp_path / "out", tasks)
    m = json.loads((tmp_path / "out" / "manifest.json").read_text(encoding="utf-8"))
    assert m["task_set"]["status"] == release.V1_SUBSET
    assert m["task_set"]["task_sha256"]["shop-list-011"]


def test_both_splits_have_a_pinned_digest():
    for split in ("public", "test"):
        pin = release.PINNED_SET_SHA256[split]
        assert pin is not None and len(pin) == 64 and set(pin) <= set("0123456789abcdef"), split
