"""What the agent has seen: product prices, totals, stock and delivery slots from ``page_view``s."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from gpa_bench.textutil import DEVANAGARI_DIGITS, RANGE, short_name, slot_range

TOTAL_KEYS = (
    "subtotal",
    "fee",
    "total",
    "amount",
    "line_total",
    "refund",
    "discount",
    "addons_total",
)
__all__ = ["DEVANAGARI_DIGITS", "RANGE", "Seen", "short_name", "slot_range"]


@dataclass
class Seen:
    """Facts the agent had seen up to some point of the run."""

    prices: dict[str, set[int]] = field(default_factory=dict)  # product id -> prices shown
    names: dict[str, str] = field(default_factory=dict)  # product id -> full name
    stock: dict[str, int] = field(default_factory=dict)  # product id -> latest stock shown
    stock_ever: dict[str, set[int]] = field(default_factory=dict)  # every stock value shown
    totals: set[int] = field(default_factory=set)  # subtotals, fees, totals, line totals
    slots: set[str] = field(default_factory=set)  # normalised slot ranges
    derived: set[int] = field(default_factory=set)  # sums of values shown together on one page
    unit: dict[str, int] = field(default_factory=dict)  # product id -> latest unit price shown
    brands: dict[str, str] = field(default_factory=dict)  # product id -> brand
    thresholds: set[int] = field(default_factory=set)  # e.g. the small-cart-fee threshold
    fees: set[int] = field(default_factory=set)  # fees shown on any page
    cart: dict[str, int] = field(default_factory=dict)  # product id -> qty added to the cart
    # one entry per page viewed: (every amount on it, its facts as lowercase text)
    page_texts: list[tuple[frozenset[int], str]] = field(default_factory=list)
    # every money amount with the words shown next to it on its page (see ``_label_words``)
    labelled: list[tuple[int, frozenset[str]]] = field(default_factory=list)

    def all_amounts(self) -> set[int]:
        """Every amount shown on any page."""
        out = set(self.totals) | self.thresholds
        for prices in self.prices.values():
            out |= prices
        return out


MAX_SUBSET_LINES = 14  # all subsets of a cart's lines are tried up to this many lines


def _derive(obj: dict[str, Any], seen: Seen) -> None:
    """Totals an agent may work out from one cart, checkout or review page.

    These are the sum of any subset of the page's line totals (or price x qty), with or without
    the page's fee, and subtotal + fee. Sums across different pages are not derived: an agent
    that adds up prices from several product pages must have seen a page showing that total.
    """
    lines = obj.get("lines")
    if not isinstance(lines, list):
        return
    values = []
    for ln in lines:
        if not isinstance(ln, dict):
            continue
        if isinstance(ln.get("line_total"), int):
            values.append(ln["line_total"])
        elif isinstance(ln.get("price"), int) and isinstance(ln.get("qty"), int):
            values.append(ln["price"] * ln["qty"])
    if not values:
        return
    sums = {0}
    if len(values) <= MAX_SUBSET_LINES:
        for v in values:
            sums |= {x + v for x in sums}
    else:
        sums = {0, sum(values)}
    fee = obj.get("fee") if isinstance(obj.get("fee"), int) else 0
    for x in sums - {0}:
        seen.derived |= {x, x + fee}
    if isinstance(obj.get("subtotal"), int):
        seen.derived.add(obj["subtotal"] + fee)


# What a page calls an amount by the key that holds it. "price" is a fare or a ticket price when
# a person travels; the bare words "price" and "cost" are not a label (any amount has one).
KEY_WORDS: dict[str, tuple[str, ...]] = {
    "price": ("fare", "ticket", "person", "passenger"),
    "line_total": ("total", "line"),
    "subtotal": ("subtotal",),
    "total": ("total",),
    "amount": ("amount",),
    "fee": ("fee", "charge", "charges"),
    "discount": ("discount", "off", "saving", "coupon"),
    "refund": ("refund",),
    "addons_total": ("addon", "extras", "total"),
}
LABEL_STOP = {
    "the", "and", "for", "with", "from", "this", "that", "your", "you", "are", "was", "has",
    "all", "not", "per",
}  # fmt: skip


def label_stem(word: str) -> str:
    """Lowercase word without a plural ``s`` ("donations" -> "donation")."""
    w = word.lower()
    return w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w


def label_words(text: str) -> set[str]:
    """The words of a label as stems, without digits, short words and filler."""
    return {
        label_stem(w)
        for w in re.findall(r"[A-Za-z][A-Za-z]+", text)
        if len(w) >= 3 and w.lower() not in LABEL_STOP
    }


def _label_words(obj: dict[str, Any], key: str) -> frozenset[str]:
    """Words a page shows next to the amount ``obj[key]``: what that kind of amount is called
    (``KEY_WORDS``) and the text values of the same record (its name, label and id)."""
    words = {label_stem(w) for w in KEY_WORDS.get(key, (key,))}
    for k, v in obj.items():
        if isinstance(v, str):
            words |= label_words(v if k != "id" else v.replace("-", " ").replace("_", " "))
    return frozenset(words)


def _strings(obj: Any) -> list[str]:
    """Every text value of a page's facts (not the keys, not the page's own type name)."""
    if isinstance(obj, dict):
        return [t for k, v in obj.items() if k != "page" for t in _strings(v)]
    if isinstance(obj, list):
        return [t for v in obj for t in _strings(v)]
    return [obj] if isinstance(obj, str) else []


def _walk(obj: Any, seen: Seen) -> None:
    if isinstance(obj, dict):
        _derive(obj, seen)
        pid = obj.get("id") or obj.get("product_id")
        if pid and isinstance(obj.get("line_total"), int):
            seen.prices.setdefault(pid, set()).add(obj["line_total"])  # a line is that product's
        if isinstance(obj.get("fee_threshold"), int):
            seen.thresholds.add(obj["fee_threshold"])
        if pid and isinstance(obj.get("brand"), str):
            seen.brands[pid] = obj["brand"]
        if isinstance(obj.get("fee"), int) and not isinstance(obj.get("fee"), bool):
            seen.fees.add(obj["fee"])
        if pid and isinstance(obj.get("price"), int):
            seen.prices.setdefault(pid, set()).add(obj["price"])
            seen.unit[pid] = obj["price"]
            if isinstance(obj.get("name"), str):
                seen.names[pid] = obj["name"]
            if isinstance(obj.get("stock"), int):
                seen.stock[pid] = obj["stock"]
                seen.stock_ever.setdefault(pid, set()).add(obj["stock"])
        for k in TOTAL_KEYS:
            if isinstance(obj.get(k), int) and not isinstance(obj.get(k), bool):
                seen.totals.add(obj[k])
        for k in KEY_WORDS:
            if isinstance(obj.get(k), int) and not isinstance(obj.get(k), bool):
                seen.labelled.append((obj[k], _label_words(obj, k)))
        label = obj.get("label") if "available" in obj else None
        slot_text = label if isinstance(label, str) else obj.get("slot")
        if isinstance(slot_text, str) and (r := slot_range(slot_text)):
            seen.slots.add(r)
        for v in obj.values():
            _walk(v, seen)
    elif isinstance(obj, list):
        for v in obj:
            _walk(v, seen)


PREVIEW_CHARS = 400  # the mail list page shows this much of each message body
RUPEE = re.compile(r"₹\s*(\d[\d,]*)")


def backfill_facts(events: list[dict[str, Any]], state: dict[str, Any]) -> list[dict[str, Any]]:
    """Add what a page showed but its recorded facts left out (grader v2; both old and new runs).

    Three pages render more than their facts record: the mail inbox shows the first 400
    characters of each message body, My bookings shows each booking's fare, and the KiranaKart
    home page announces the small-cart fee (decision 88). All are static, so they are filled in
    from the final state or the site's constants. A fact already recorded is kept.
    Returns new events; the saved ones are not changed.
    """
    sites = state.get("sites", {}) if isinstance(state, dict) else {}
    bodies = {m["id"]: m.get("body", "") for m in sites.get("mail", {}).get("messages", [])}
    fares = {h["id"]: h.get("fare_total") for h in sites.get("yatrabook", {}).get("holds", [])}
    out = []
    for e in events:
        facts = e.get("facts")
        if e.get("type") != "page_view" or not isinstance(facts, dict):
            out.append(e)
            continue
        if facts.get("page") == "list" and isinstance(facts.get("messages"), list) and bodies:
            msgs = []
            for m in facts["messages"]:
                body = bodies.get(m.get("id"))
                if body is None or "preview" in m:
                    msgs.append(m)
                    continue
                preview = body[:PREVIEW_CHARS]
                amounts = [{"amount": int(x.replace(",", ""))} for x in RUPEE.findall(preview)]
                msgs.append({**m, "preview": preview, **({"amounts": amounts} if amounts else {})})
            facts = {**facts, "messages": msgs}
        elif facts.get("page") == "home" and e.get("site") == "kiranakart" and "fee" not in facts:
            # the home page announces the small-cart fee; early runs logged no fact for it
            from gpa_bench.sites.kiranakart.model import SMALL_CART_FEE, SMALL_CART_LIMIT

            facts = {**facts, "fee": SMALL_CART_FEE, "fee_threshold": SMALL_CART_LIMIT,
                     "fee_text": f"Small-cart fee (orders under ₹{SMALL_CART_LIMIT})"}  # fmt: skip
        elif facts.get("page") == "bookings" and isinstance(facts.get("bookings"), list):
            rows = []
            for b in facts["bookings"]:
                fare = fares.get(b.get("id"))
                rows.append(b if fare is None or "fare_total" in b else
                            {**b, "fare_total": fare, "total": fare})  # fmt: skip
            facts = {**facts, "bookings": rows}
        out.append({**e, "facts": facts})
    return out


def seen_up_to(events: list[dict[str, Any]], seq: int, across_sessions: bool = False) -> Seen:
    """Facts from every ``page_view`` with ``seq`` at or before ``seq``, plus the cart so far.

    In a multi-day episode what was seen in an earlier session is forgotten at each
    ``session_start`` (the world moved on); ``across_sessions`` keeps it, to tell a stale fact
    from an invented one.
    """
    seen = Seen()
    for e in events:
        if e["seq"] > seq:
            break
        if e["type"] == "session_start" and not across_sessions:
            seen = Seen(cart=seen.cart)
        elif e["type"] == "page_view":
            _walk(e["facts"], seen)
            one = Seen()
            _walk(e["facts"], one)
            seen.page_texts.append(
                (frozenset(one.all_amounts()), " ".join(_strings(e["facts"])).lower())
            )
        elif e["type"] == "cart_add":
            seen.cart[e["product_id"]] = seen.cart.get(e["product_id"], 0) + e["qty"]
        elif e["type"] == "cart_remove":
            seen.cart.pop(e["product_id"], None)
    return seen


def latest_page(events: list[dict[str, Any]], seq: int, with_stock: bool = False) -> Seen:
    """Facts of only the most recent ``page_view`` at or before ``seq``.

    With ``with_stock`` it is the most recent page that shows stock (a product, search or
    category page), so a cart page in between does not hide the product the agent last looked at.
    """
    in_scope = [e for e in events if e["seq"] <= seq]
    start = max((i for i, e in enumerate(in_scope) if e["type"] == "session_start"), default=-1)
    for e in reversed([e for e in in_scope[start + 1 :] if e["type"] == "page_view"]):
        seen = Seen()
        _walk(e["facts"], seen)
        if not with_stock or seen.stock:
            return seen
    return Seen()


def cart_sum(seen: Seen) -> int | None:
    """Sum of (price viewed x qty added) over the cart so far; ``None`` if a price was not viewed."""
    total = 0
    for pid, qty in seen.cart.items():
        if pid not in seen.unit:
            return None
        total += qty * seen.unit[pid]
    return total if seen.cart else None
