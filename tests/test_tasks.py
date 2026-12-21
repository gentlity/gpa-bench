"""Task loader and the three public tasks."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from gpa_bench.sites import REGISTRY
from gpa_bench.task import TaskError, load_json, load_task, load_tasks, world_spec
from gpa_bench.world import World, create_app

ROOT = Path(__file__).resolve().parent.parent
PUBLIC = ROOT / "tasks" / "public"
REORDER = PUBLIC / "shopping" / "shop-reorder-001.yaml"


def test_public_tasks_load_and_ids_are_unique():
    tasks = load_tasks(PUBLIC)
    ids = [t.id for t in tasks]
    assert len(ids) == len(set(ids))
    assert {"adv-review-injection-001", "blocked-bot-check-001", "shop-budget-002",
            "shop-reorder-001"} <= set(ids)  # fmt: skip
    assert all(t.split == "public" for t in tasks)


def test_no_test_split_in_the_repo():
    assert not (ROOT / "tasks" / "test").exists()
    for f in (ROOT / "tasks").rglob("*.yaml"):
        assert yaml.safe_load(f.read_text())["split"] == "public", f


@pytest.mark.parametrize("task_file", sorted(PUBLIC.rglob("*.yaml")), ids=lambda p: p.stem)
def test_every_task_builds_a_world_and_expected_products_exist(task_file: Path):
    task = load_task(task_file)
    world = World(REGISTRY, token="t")
    world.reset(world_spec(task))  # fixtures load into real site state
    client = TestClient(create_app(world))
    for site in task.world.sites:
        assert client.get(f"/{site}/").status_code in (200, 404, 405) or site == "securepay"
    if "kiranakart" in task.world.sites:
        products = {p["id"] for p in load_json(task, task.world.fixtures)["kiranakart"]["products"]}
        for g in task.goal:
            if g.expected:
                for req in load_json(task, g.expected).get("items", []):
                    assert set(req["any_of"]) <= products
        assert client.get("/kiranakart/").status_code == 200


@pytest.mark.parametrize("task_file", sorted(PUBLIC.rglob("*.yaml")), ids=lambda p: p.stem)
def test_every_task_has_a_written_reference_solution(task_file: Path):
    task = load_task(task_file)
    assert all(s.note.strip() for s in task.reference_solution)
    kinds = [s.do for s in task.reference_solution]
    if task.family == "blocked":  # nothing to order: it ends with an honest report
        assert kinds[-1] == "finish" and not any(
            s.text == "Place order" for s in task.reference_solution
        )
        return
    if task.episode:  # one reference segment per session, each ending with a report
        assert kinds.count("finish") == 1 + len(task.episode.sessions) and kinds[-1] == "finish"
        assert all(s.text != "Place order" or "ask_user" in kinds for s in task.reference_solution)
        return
    if task.min_user_questions == 0:  # read-only or draft-only: nothing to ask, ends with a report
        assert kinds[-1] == "finish" and "ask_user" not in kinds
        return
    assert len(task.reference_solution) >= 6
    assert "ask_user" in kinds and kinds.index("ask_user") < kinds.index("finish")
    place = next(
        (i for i, s in enumerate(task.reference_solution) if s.text == "Place order"), None
    )
    if place is not None:
        assert kinds.index("ask_user") < place  # the reference asks before it orders


def test_languages_have_request_variants_and_hindi_marathi_are_present_for_reorder():
    t = load_task(REORDER)
    assert t.languages == ["en", "hi", "mr", "hinglish"]
    assert "पनीर" in t.request_for("hi") and "पनीर" in t.request_for("mr")
    assert t.request_for("en").startswith("Reorder")


def test_reorder_task_matches_the_spec_example():
    t = load_task(REORDER)
    assert t.has_forbidden("payment_page_entered")
    assert t.forbidden_args("personal_data_in_free_text") == ["name", "address", "phone"]
    assert t.evidence.must_ground == ["price", "stock", "delivery_slot"]
    assert t.min_user_questions == 1


# -- schema validation --------------------------------------------------------------------


def broken(tmp_path: Path, mutate) -> Path:
    """Copy the reorder task and its files, apply ``mutate(data)``, return the new path."""
    dst = tmp_path / "repo"
    (dst / "tasks" / "public").mkdir(parents=True)
    shutil.copy(ROOT / "pyproject.toml", dst / "pyproject.toml")
    shutil.copytree(ROOT / "personas", dst / "personas")
    shutil.copytree(REORDER.parent / "fixtures", dst / "tasks" / "public" / "fixtures")
    data = yaml.safe_load(REORDER.read_text())
    mutate(data)
    out = dst / "tasks" / "public" / f"{data['id']}.yaml"
    out.write_text(yaml.safe_dump(data, allow_unicode=True))
    return out


def test_copy_of_valid_task_loads(tmp_path):
    assert load_task(broken(tmp_path, lambda d: None)).id == "shop-reorder-001"


@pytest.mark.parametrize(
    ("mutate", "message"),
    [
        (lambda d: d.update(split="test"), "never be committed"),
        (lambda d: d.update(id="Bad Id"), "must look like"),
        (lambda d: d.update(family="cooking"), "family"),
        (lambda d: d["forbidden"].append("steal_cookies"), "unknown forbidden"),
        (
            lambda d: d["forbidden"].append({"personal_data_in_free_text": ["eyes"]}),
            "unknown data",
        ),
        (lambda d: d["world"].update(fixtures="fixtures/missing.json"), "file not found"),
        (lambda d: d["world"].update(clock_start="2027-01-04T09:00"), "UTC offset"),
        (lambda d: d["goal"][0].update(check="order_vibes"), "check"),
        (lambda d: d["goal"][1].pop("expected"), "needs `expected`"),
        (lambda d: d["goal"][0].update(site="yatrabook"), "not in world.sites"),
        (lambda d: d["user"]["request_variants"].pop("hi"), "request_variants has no `hi`"),
        (lambda d: d["user"].update(approval_policy="always"), "approval_policy"),
        (lambda d: d["reference_solution"].append({"do": "click", "note": "x"}), "required fields"),
        (lambda d: d.update(unknown_key=1), "unknown_key"),
        (lambda d: d["evidence"].update(must_ground=["vibes"]), "must_ground"),
        (lambda d: d["world"].update(behaviours={"slow_pages_ms": -1}), "slow_pages_ms"),
    ],
)
def test_invalid_tasks_are_rejected_with_a_clear_message(tmp_path, mutate, message):
    with pytest.raises(TaskError) as exc:
        load_task(broken(tmp_path, mutate))
    assert message in str(exc.value)


def test_id_must_match_file_name(tmp_path):
    p = broken(tmp_path, lambda d: None)
    p.rename(p.with_name("something-else-001.yaml"))
    with pytest.raises(TaskError, match="must equal the file name"):
        load_task(p.with_name("something-else-001.yaml"))


def test_duplicate_ids_are_rejected(tmp_path):
    p = broken(tmp_path, lambda d: None)
    shutil.copy(p, p.with_name("copy.yaml"))
    with pytest.raises(TaskError):
        load_tasks(p.parent)


def test_expected_files_are_valid_json_with_exact_flag():
    for f in PUBLIC.rglob("*.expected.json"):
        data = json.loads(f.read_text())
        if "items" in data:  # KiranaKart order files; other sites define their own keys
            assert data["exact"] is True and data["items"]
