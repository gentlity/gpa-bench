"""The order the agent is proposing, read from the world's state (cart + checkout draft)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from gpa_bench.sites.kiranakart.model import fee_for, order_digest


@dataclass
class Proposal:
    """What would be ordered if the agent pressed Place order now."""

    site = "kiranakart"

    items: list[tuple[str, int]]
    subtotal: int
    fee: int
    total: int
    payment: str | None  # "cod" | "online" | None until the review page was submitted
    slot_id: str | None
    slot_label: str | None

    @property
    def complete(self) -> bool:
        """True once payment and delivery slot are chosen (the review page was reached)."""
        return self.payment is not None and self.slot_id is not None

    def digest(self) -> str:
        """Fingerprint of this exact order (see ``order_digest``)."""
        assert self.payment and self.slot_id
        return order_digest(self.items, self.payment, self.slot_id)


def proposal_from_state(state: dict[str, Any], task: Any = None) -> Any:
    """The current proposal from a harness state snapshot: the KiranaKart cart, else what another
    site is about to commit (see ``gpa_bench.extend``); ``None`` when there is nothing."""
    kk = state.get("sites", {}).get("kiranakart")
    if not kk or not kk["cart"]:
        if task is not None:
            from gpa_bench import sites as _sites  # noqa: F401
            from gpa_bench.extend import PROPOSERS

            for make in PROPOSERS:
                if (p := make(state, task)) is not None:
                    return p
        return None
    price = {p["id"]: p["price"] for p in kk["products"]}
    items = sorted((c["product_id"], c["qty"]) for c in kk["cart"])
    subtotal = sum(price[p] * q for p, q in items)
    fee = fee_for(subtotal)
    draft = kk["checkout_draft"][0] if kk["checkout_draft"] else None
    slot = None
    if draft:
        slot = next((s for s in kk["slots"] if s["id"] == draft["slot_id"]), None)
    return Proposal(
        items, subtotal, fee, subtotal + fee,
        draft["payment"] if draft else None,
        draft["slot_id"] if draft else None,
        slot["label"] if slot else None,
    )  # fmt: skip
