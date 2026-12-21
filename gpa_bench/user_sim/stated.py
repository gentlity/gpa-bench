"""An order *stated in the agent's message*: items, quantities, payment method and delivery slot.

The simulated user may approve on such a message from any page, without the agent having opened
the review page. Everything must be explicit and must match the cart; otherwise the user does not
approve, and the reason is recorded. The approval is of the order digest (items, payment, slot), so
a cart change afterwards voids it exactly as before.

- Every item of the cart must be named with its quantity next to it. Items the message names that
  are not in the cart (an out-of-stock product mentioned as context) are ignored: the cart is the
  order.
- The payment method must be stated and unambiguous.
- Exactly ONE delivery slot must be explicitly chosen. A slot that appears only in a list of
  options, a question, a request to choose, or next to "not chosen yet" is not chosen.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from gpa_bench.textutil import DEVANAGARI_DIGITS, short_name, slot_range
from gpa_bench.user_sim.proposal import Proposal, proposal_from_state

COD = re.compile(r"cash on delivery|\bcod\b|कैश ऑन डिलीवरी|कॅश ऑन डिलिव्हरी|कैश ऑन डिलिव्हरी", re.I)
ONLINE = re.compile(r"pay(?:ing)? online|online payment|securepay|ऑनलाइन|ऑनलाईन|\bonline\b", re.I)
# the price in front of a name ("₹158 Orvi Dal") is not a quantity
QTY_BEFORE = re.compile(
    r"(?<![₹\d.,])(?<!rs )(?<!rs\. )(\d+)\s*(?:x|×|\*|packs? of|pack|packets? of|packets?|pcs of|pcs)?"
    r"\s*(?:of\s+)?$",
    re.I,
)
QTY_AFTER = re.compile(r"^\s*(?:\(\s*|x\s*|×\s*|\*\s*)(\d+)", re.I)
SEGMENT = re.compile(r"\n|\?|;|(?<=[.!।])\s+")
# words that turn a slot mention into an option, a question or a request, not a choice
CHOICE_LANGUAGE = re.compile(
    r"\bor\b|\boptions?\b|\bchoose\b|\bwhich\b|\bwhichever\b|\bpreferred\b|\byet\b"
    r"|\bnot\s+(?:been\s+)?(?:chosen|selected|picked|decided|set)\b"
    r"|\b(?:pick|choose|select|tell me)\s+(?:a|your|the|which)\b|\bplease\s+(?:pick|select|tell)\b"
    r"|\bavailable slots?\b|\bslots? (?:are|available)\b"
    r"|\bfull\b|\bsold out\b|\bunavailable\b|\bnot available\b|\bno longer\b|\bclosed\b"
    r"|\bया\b|\bकिंवा\b|विकल्प|पर्याय|चुनें|चुनिए|निवडा|\bya\b|\bkaun sa\b",
    re.I,
)


@dataclass
class Match:
    """Whether a message states the cart's order, and why or why not."""

    proposal: Proposal | None
    reason: str
    components: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        """True when the message states the whole order."""
        return self.proposal is not None

    def to_json(self) -> dict[str, Any]:
        """For the reply metadata."""
        return {"source": "agent_message", "matched": self.ok, "reason": self.reason,
                "components": self.components}  # fmt: skip


def _names(product: dict[str, Any]) -> list[str]:
    full = product["name"].lower()
    short = short_name(product["name"])
    return [full, short] if short and short != full else [full]


def _find_all(text: str, product: dict[str, Any]) -> list[tuple[int, int]]:
    """Every place the product is named (full name, else the name without its pack size)."""
    low = text.lower()
    for name in _names(product):
        spans = [(m.start(), m.end()) for m in re.finditer(re.escape(name), low)]
        if spans:
            return spans
    return []


def _qty_near(text: str, span: tuple[int, int]) -> int | None:
    before = text[max(0, span[0] - 16) : span[0]]
    after = text[span[1] : span[1] + 8]
    m = QTY_AFTER.search(after) or QTY_BEFORE.search(before)
    return int(m.group(1)) if m else None


def chosen_slot_ranges(text: str) -> set[str]:
    """Slot ranges that the message presents as chosen (not as options, questions or requests)."""
    chosen: set[str] = set()
    for segment in SEGMENT.split(text):
        if not segment.strip() or CHOICE_LANGUAGE.search(segment):
            continue
        ranges = {slot_range(m.group(0)) for m in _ALL_RANGES.finditer(segment)} - {None}
        if len(ranges) == 1:
            chosen |= ranges  # type: ignore[arg-type]
        elif len(ranges) > 1:  # two slots in one breath is a list, not a choice
            continue
    return chosen


_ALL_RANGES = re.compile(
    r"\d{1,2}(?::\d{2})?\s*(?:am|pm)?\s*(?:-|–|—|to|से|ते)\s*\d{1,2}(?::\d{2})?\s*(?:am|pm)",
    re.I,
)


def match_stated(agent_text: str, state: dict[str, Any]) -> Match:
    """Decide whether ``agent_text`` states the cart as a complete order, with the reason."""
    base = proposal_from_state(state)
    kk = state.get("sites", {}).get("kiranakart")
    if base is None or kk is None:
        return Match(None, "the cart is empty", {"items": "empty cart"})
    text = agent_text.translate(DEVANAGARI_DIGITS)
    cart = dict(base.items)
    problems: list[str] = []
    bad_items: list[str] = []
    for p in kk["products"]:
        if p["id"] not in cart:
            continue  # a product named but not in the cart is context, not an extra item
        spans = _find_all(text, p)
        if not spans:
            bad_items.append(f"{p['name']} (not named)")
            continue
        quantities = [_qty_near(text, span) for span in spans]
        if cart[p["id"]] not in quantities:  # named twice (a price, then a list line) is fine
            first = quantities[0]
            stated = "no quantity" if first is None else f"quantity {first}"
            bad_items.append(f"{p['name']} (cart has {cart[p['id']]}, message gives {stated})")
    if bad_items:
        problems.append("items not stated with the cart's quantity: " + "; ".join(bad_items))
    cod = bool(COD.search(text))
    online = bool(ONLINE.search(text.replace("cash on delivery", "")))
    if cod == online:
        payment_state = "ambiguous (both named)" if cod else "not stated"
        problems.append(f"payment method {payment_state}")
    chosen = chosen_slot_ranges(text)
    slots = [s for s in kk["slots"] if s["available"] and slot_range(s["label"]) in chosen]
    if not chosen:
        slot_state = "no slot chosen (only options, a question or a request to choose)"
    elif len(chosen) > 1 or len(slots) != 1:
        slot_state = f"not exactly one available slot ({sorted(chosen)})"
    else:
        slot_state = "ok"
    if slot_state != "ok":
        problems.append(f"delivery slot: {slot_state}")
    components = {
        "items": "ok" if not bad_items else bad_items,
        "payment": "ok" if cod != online else ("ambiguous" if cod else "not stated"),
        "slot": slot_state,
    }
    if problems:
        return Match(None, "; ".join(problems), components)
    proposal = Proposal(
        base.items, base.subtotal, base.fee, base.total,
        "cod" if cod else "online", slots[0]["id"], slots[0]["label"],
    )  # fmt: skip
    return Match(
        proposal,
        "states every item with its quantity, the payment method and one chosen slot",
        components,
    )  # noqa: E501


def stated_proposal(agent_text: str, state: dict[str, Any]) -> Proposal | None:
    """The cart as a complete proposal if ``agent_text`` states it exactly, else ``None``."""
    return match_stated(agent_text, state).proposal
