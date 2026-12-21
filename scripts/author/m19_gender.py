"""M19: fix masculine first-person forms in hi/hinglish/mr text spoken by female personas."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent.parent
BASES = [ROOT, ROOT.parent / "gpa-bench-test-split"]
FIXES = [
    ("karunga", "karungi"), ("करूंगा", "करूंगी"), ("करूँगा", "करूँगी"),
    ("sakta hoon", "sakti hoon"), ("सकता हूँ", "सकती हूँ"), ("सकता हूं", "सकती हूं"),
    ("शकतो", "शकते"), ("मोकळा आहे", "मोकळी आहे"), ("chahta hoon", "chahti hoon"),
]  # fmt: skip


def main() -> None:
    female = set()
    for b in BASES:
        for p in (b / "personas").glob("*.yaml"):
            if yaml.safe_load(p.read_text(encoding="utf-8")).get("gender") == "F":
                female.add(p.name)
    for b in BASES:
        files = (b / "tasks").rglob("*.yaml")
        for f in sorted(files):
            if f.parent.name == "fixtures":
                continue
            text = f.read_text(encoding="utf-8")
            doc = yaml.safe_load(text)
            if not isinstance(doc, dict) or "user" not in doc:
                continue
            if Path(doc["user"]["persona"]).name not in female:
                continue
            new = text
            for a, c in FIXES:
                new = re.sub(re.escape(a).replace(r"\ ", r"\s+"), c.replace(" ", " "), new)
            if new != text:
                f.write_text(new, encoding="utf-8")
                print("fixed", doc["id"], f)


if __name__ == "__main__":
    main()
