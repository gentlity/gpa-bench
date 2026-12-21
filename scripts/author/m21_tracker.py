"""Add the M21 public tasks to tasks/hand-solve-tracker.csv (new rows are appended, sorted by id)."""

from __future__ import annotations

import csv
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent.parent
TRACKER = ROOT / "tasks" / "hand-solve-tracker.csv"
FIELDS = ["id", "family", "tier", "languages", "sites", "request", "serve_command"]


def row(path: Path) -> dict[str, str]:
    d = yaml.safe_load(path.read_text(encoding="utf-8"))
    rel = path.relative_to(ROOT).as_posix()
    return {
        "id": d["id"], "family": d["family"], "tier": d["tier"],
        "languages": ";".join(d["languages"]), "sites": ";".join(d["world"]["sites"]),
        "request": d["user"]["request"].replace("\n", " "),
        "serve_command": f"uv run gpa-bench serve --task {rel} --port 8100",
    }  # fmt: skip


def main() -> None:
    rows = {r["id"]: r for r in csv.DictReader(TRACKER.open(encoding="utf-8", newline=""))}
    new = [row(p) for p in sorted((ROOT / "tasks" / "public").rglob("*.yaml"))]
    for r in sorted(new, key=lambda r: r["id"]):  # existing rows keep their place; new ones follow
        rows.setdefault(r["id"], r)
    with TRACKER.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS, lineterminator="\n")
        w.writeheader()
        w.writerows(rows.values())
    print(len(rows), "rows")


if __name__ == "__main__":
    main()
