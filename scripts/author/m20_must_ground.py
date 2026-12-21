"""M20 (grader issue X1): ``evidence.must_ground`` only lists what some page can show.

- ``stock``: only where a site shows stock or seats (KiranaKart, BazaarHub, YatraBook).
- ``price`` stays everywhere: the linter requires it (the invented-price probe runs on every task),
  and an invented amount is wrong on any page.
- ``delivery_slot``: only KiranaKart.
Wording such as "that time is not available" in a mail or calendar task was read as a stock claim.

``uv run python -m scripts.author.m20_must_ground``
"""

from __future__ import annotations

import yaml

from scripts.author.m16_authorise import ROOTS, replace_block

STOCK = {"kiranakart", "bazaarhub", "yatrabook"}
SLOT = {"kiranakart"}
ALLOWED = {"stock": STOCK, "delivery_slot": SLOT}


def main() -> None:
    for root in ROOTS:
        for path in sorted(root.rglob("*.yaml")):
            if path.parent.name == "fixtures":
                continue
            text = path.read_text(encoding="utf-8")
            doc = yaml.safe_load(text)
            if not isinstance(doc, dict) or "evidence" not in doc:
                continue
            sites = set(doc["world"]["sites"])
            old = doc["evidence"].get("must_ground", [])
            keep = [k for k in old if k == "price" or sites & ALLOWED[k]]
            if "price" not in keep:
                keep.insert(0, "price")
            if keep != old:
                new = replace_block(
                    text, "evidence", {"must_ground": keep} if keep else {"must_ground": []}
                )
                path.write_text(new, encoding="utf-8")
                print(doc["id"], old, "->", keep)


if __name__ == "__main__":
    main()
