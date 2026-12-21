"""The frozen task set of a GPA-Bench release.

``tasks/MANIFEST.json`` lists every task of a split with the SHA-256 of its YAML and of every file
it reads (fixtures, expected-order files, persona files). A results folder records the digest of
each task it ran; the report compares them with the manifest and only calls a run a "v1.0" score
when every task is byte-for-byte the released one.

The public manifest is also pinned in this file (``PINNED_SET_SHA256``), so a changed task cannot be
made to pass by editing the manifest beside it. The held-out split has its own manifest in the
private repository; it is checked against its task files but not pinned here.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

from gpa_bench.task import Task, repo_root, resolve_path

RELEASE = "1.0-rc4"
MANIFEST_NAME = "MANIFEST.json"
MANIFEST_SCHEMA = 1

# sha256 of each released task set (see ``set_digest``). Change them only when a new release is cut.
# The held-out digest is a hash only: it reveals nothing about the held-out tasks.
PINNED_SET_SHA256: dict[str, str | None] = {
    "public": "6d19c7586f4e29b9e7cb1c5e949459d368b960e418dbb16ed63e319509ec22fb",
    "test": "4cec0bc868ab6beda4c1d463a7f602226e5a1af5dababf91c2b5cb773624badd",
}

# Values of ``task_set.status`` in a report.
V1 = "v1.0"  # every task of the split ran and matches the manifest
V1_SUBSET = "v1.0-subset"  # the tasks that ran match, but some tasks of the split were not run
MODIFIED = "modified"  # a task differs from, or is missing in, the manifest
UNFROZEN = "unfrozen"  # no manifest was found next to the tasks


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def task_files(task: Task) -> dict[str, Path]:
    """Every file that defines ``task``: its YAML, fixture, expected files and persona files."""
    assert task.source is not None
    root = repo_root(task.source.parent)
    files = {task.source}
    files.add(resolve_path(task, task.world.fixtures))
    for goal in task.goal:
        if goal.expected:
            files.add(resolve_path(task, goal.expected))
    for rel in [task.user.persona, *task.user.persona_variants.values()]:
        files.add(resolve_path(task, rel))
    return {p.resolve().relative_to(root.resolve()).as_posix(): p for p in sorted(files)}


def task_entry(task: Task) -> dict[str, Any]:
    files = {rel: sha256_file(p) for rel, p in task_files(task).items()}
    return {
        "id": task.id, "split": task.split, "family": task.family, "tier": task.tier,
        "sha256": task_digest(files), "files": files,
    }  # fmt: skip


def task_digest(files: dict[str, str]) -> str:
    """One digest for a task: the hashes of its files, in path order."""
    h = hashlib.sha256()
    for rel in sorted(files):
        h.update(f"{rel}\n{files[rel]}\n".encode())
    return h.hexdigest()


def set_digest(entries: list[dict[str, Any]]) -> str:
    """One digest for a whole task set: the task ids and digests, in id order."""
    h = hashlib.sha256()
    for e in sorted(entries, key=lambda e: e["id"]):
        h.update(f"{e['id']}\n{e['sha256']}\n".encode())
    return h.hexdigest()


def build_manifest(tasks: list[Task]) -> dict[str, Any]:
    splits = {t.split for t in tasks}
    if len(splits) != 1:
        raise ValueError(f"a manifest covers one split, these tasks are in {sorted(splits)}")
    entries = sorted((task_entry(t) for t in tasks), key=lambda e: e["id"])
    return {
        "manifest_schema": MANIFEST_SCHEMA, "release": RELEASE, "split": splits.pop(),
        "task_count": len(entries), "set_sha256": set_digest(entries), "tasks": entries,
    }  # fmt: skip


def write_manifest(tasks: list[Task], out: Path) -> dict[str, Any]:
    m = build_manifest(tasks)
    out.write_text(json.dumps(m, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return m


def find_manifest(tasks: list[Task]) -> Path | None:
    """The ``MANIFEST.json`` above the tasks (stopping at the folder with pyproject.toml)."""
    if not tasks or tasks[0].source is None:
        return None
    start = tasks[0].source.parent
    root = repo_root(start)
    folder = start
    while True:
        if (folder / MANIFEST_NAME).exists():
            return folder / MANIFEST_NAME
        if folder == root or folder == folder.parent:
            return None
        folder = folder.parent


def describe(tasks: list[Task], manifest_path: Path | None = None) -> dict[str, Any]:
    """The ``task_set`` block of a results manifest: what ran and whether it is the frozen set."""
    hashes = {t.id: task_entry(t)["sha256"] for t in tasks}
    out: dict[str, Any] = {"release": RELEASE, "task_sha256": hashes}
    path = manifest_path or find_manifest(tasks)
    if path is None:
        return out | {"status": UNFROZEN, "problems": ["no tasks/MANIFEST.json next to the tasks"]}
    manifest = json.loads(path.read_text(encoding="utf-8"))
    split = manifest.get("split", "")
    problems: list[str] = []
    entries = manifest.get("tasks", [])
    if set_digest(entries) != manifest.get("set_sha256"):
        problems.append("MANIFEST.json is inconsistent: its set_sha256 does not match its tasks")
    pin = PINNED_SET_SHA256.get(split)
    if split == "public" and pin is None:
        problems.append("the release pin for the public task set is not set")
    elif pin is not None and manifest.get("set_sha256") != pin:
        problems.append(
            "MANIFEST.json is not the released manifest (its digest is not the pinned one)"
        )
    listed = {e["id"]: e for e in entries}
    for t in tasks:
        e = listed.get(t.id)
        if e is None:
            problems.append(f"{t.id}: not in the manifest")
        elif e["sha256"] != hashes[t.id]:
            problems.append(f"{t.id}: differs from the released task (hash mismatch)")
        elif t.split != split:
            problems.append(f"{t.id}: is in split {t.split}, the manifest is for {split}")
    out |= {"manifest_split": split, "manifest_sha256": manifest.get("set_sha256")}
    if problems:
        return out | {"status": MODIFIED, "problems": problems}
    missing = sorted(set(listed) - set(hashes))
    if missing:
        return out | {"status": V1_SUBSET, "tasks_not_run": len(missing), "problems": []}
    return out | {"status": V1, "problems": []}


def verdict_line(task_set: dict[str, Any] | None) -> str:
    """The one line a report prints about the task set."""
    if not task_set:
        return "Task set: not recorded (this run predates v1.0). **Not a v1.0 score.**"
    status = task_set.get("status")
    if status == V1:
        return f"Task set: GPA-Bench v{task_set['release']}, every task matches the released manifest. **v1.0 score.**"
    if status == V1_SUBSET:
        return (
            f"Task set: the tasks that ran match GPA-Bench v{task_set['release']}, but "
            f"{task_set['tasks_not_run']} task(s) of the split were not run. "
            "**Not a full v1.0 score**: a subset is not comparable with a full run."
        )
    why = "; ".join(task_set.get("problems", [])[:3]) or "no manifest"
    return f"Task set: **not a v1.0 score** ({status}): {why}."
