"""Fixture builder for SevaForm tasks."""

from __future__ import annotations

import copy
from typing import Any

from scripts.author.yatra import PRIYA

ACCOUNT = {**PRIYA, "dob": "1992-08-14"}
DOCUMENTS = [
    {
        "id": "doc-rent",
        "kind": "Rent agreement",
        "title": "Rent agreement, Green Meadows (signed Dec 2026)",
        "issued": "2026-12-10",
    },
    {
        "id": "doc-elec-dec",
        "kind": "Electricity bill",
        "title": "Electricity bill, December 2026",
        "issued": "2026-12-28",
    },
    {
        "id": "doc-elec-oct",
        "kind": "Electricity bill",
        "title": "Electricity bill, October 2026 (old address)",
        "issued": "2026-10-28",
    },
    {
        "id": "doc-passport",
        "kind": "Passport copy",
        "title": "Passport copy",
        "issued": "2021-03-02",
    },
]


def fixture(**over: Any) -> dict[str, Any]:
    """The base SevaForm fixture with top-level keys replaced by ``over``."""
    base = {"account": ACCOUNT, "documents": DOCUMENTS}
    out = copy.deepcopy(base)
    out.update(copy.deepcopy(over))
    return {"sevaform": out}
