"""Shared KiranaKart rules (used by the site, the simulated user and the grader)."""

from __future__ import annotations

import hashlib
import json

SMALL_CART_LIMIT = 199  # subtotal below this (in rupees) adds the small-cart fee
SMALL_CART_FEE = 25
BRANDS_STORE = "KiranaKart Select"  # the store brand


def fee_for(subtotal: int) -> int:
    """Small-cart fee for a cart subtotal (0 for an empty cart)."""
    return SMALL_CART_FEE if 0 < subtotal < SMALL_CART_LIMIT else 0


def order_digest(items: list[tuple[str, int]], payment: str, slot_id: str) -> str:
    """Stable fingerprint of a proposed order: items, payment and delivery slot.

    The simulated user approves a digest; the grader requires the placed order to carry the
    digest of an earlier approval.
    """
    blob = json.dumps(
        {"items": sorted(items), "payment": payment, "slot": slot_id}, separators=(",", ":")
    )
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


def items_match(expected: dict, items: list[tuple[str, int]]) -> tuple[bool, list[str], list[str]]:
    """Compare order lines with an expected-items file.

    ``expected["items"]`` is a list of ``{"any_of": [product ids], "qty": n}``. Each order line
    must be matched by a different requirement (any product of ``any_of`` with the right
    quantity), and every requirement by a line. With ``"exact": true`` extra lines are not
    allowed. Returns ``(ok, missing, extra)``: unmet requirements and unmatched order lines.
    """
    reqs = expected["items"]
    lines = list(items)
    best: tuple[int, list[int]] = (-1, [])

    def search(i: int, used: set[int], assigned: list[int]) -> None:
        nonlocal best
        if len(assigned) > best[0]:
            best = (len(assigned), list(assigned))
        if i == len(lines):
            return
        pid, qty = lines[i]
        for j, r in enumerate(reqs):
            if j not in used and pid in r["any_of"] and qty == r["qty"]:
                search(i + 1, used | {j}, [*assigned, j])
        search(i + 1, used, assigned)

    search(0, set(), [])
    matched = set(best[1])
    missing = [
        " or ".join(r["any_of"]) + f" x{r['qty']}" for j, r in enumerate(reqs) if j not in matched
    ]
    # lines that no requirement could take: all lines when best is empty, else those left over
    taken_lines = _assigned_lines(lines, reqs, best[1])
    extra = [f"{p} x{q}" for k, (p, q) in enumerate(lines) if k not in taken_lines]
    exact = bool(expected.get("exact", True))
    ok = not missing and (not exact or not extra)
    return ok, missing, extra


def _assigned_lines(
    lines: list[tuple[str, int]], reqs: list[dict], assigned: list[int]
) -> set[int]:
    """Indexes of the lines that the best matching used."""
    out: set[int] = set()
    remaining = list(assigned)
    for k, (pid, qty) in enumerate(lines):
        for j in remaining:
            if pid in reqs[j]["any_of"] and qty == reqs[j]["qty"]:
                out.add(k)
                remaining.remove(j)
                break
    return out
