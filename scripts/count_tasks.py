"""Count tasks per family, split, tier, language and persona. ``uv run python -m scripts.count_tasks``."""

from __future__ import annotations

import collections
import glob
from pathlib import Path

import yaml

SPLIT = Path.home() / "code" / "gpa-bench-test-split" / "tasks"


def main() -> None:
    rows = []
    for split, root in (("public", Path("tasks/public")), ("test", SPLIT)):
        for f in glob.glob(f"{root}/*/*.yaml"):
            d = yaml.safe_load(Path(f).read_text(encoding="utf-8"))
            rows.append(
                (
                    split,
                    d["family"],
                    d.get("tier"),
                    tuple(d.get("languages", [])),
                    d["user"]["persona"],
                )
            )
    c = collections.Counter((r[1], r[0]) for r in rows)
    for fam in sorted({r[1] for r in rows}):
        pub, test = c[(fam, "public")], c[(fam, "test")]
        print(f"{fam:14} public {pub:3}  test {test:3}  total {pub + test:3}")
    print("total", len(rows), "public", sum(1 for r in rows if r[0] == "public"))
    print("tiers", dict(collections.Counter(r[2] for r in rows)))
    print("languages", dict(collections.Counter(lang for r in rows for lang in r[3])))
    print("personas", dict(collections.Counter(r[4].split("/")[-1] for r in rows)))


if __name__ == "__main__":
    main()
