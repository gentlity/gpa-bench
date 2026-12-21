"""Small text helpers shared by the grader and the simulated user (no package imports)."""

from __future__ import annotations

import re

RANGE = re.compile(
    r"(\d{1,2})(?::\d{2})?\s*(am|pm)?\s*(?:-|–|—|to|से|ते)\s*(\d{1,2})(?::\d{2})?\s*(am|pm)",
    re.IGNORECASE,
)
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")


def slot_range(text: str) -> str | None:
    """Normalise the first time range in ``text`` (``"Today, 6-8 PM"`` -> ``"6-8pm"``)."""
    m = RANGE.search(text.translate(DEVANAGARI_DIGITS))
    if not m:
        return None
    a, m1, b, m2 = m.group(1), (m.group(2) or "").lower(), m.group(3), m.group(4).lower()
    return f"{a}{m1 if m1 and m1 != m2 else ''}-{b}{m2}"


def short_name(name: str) -> str:
    """Product name without the pack size (``"Orvi Salt 1 kg"`` -> ``"orvi salt"``)."""
    words = []
    for w in name.lower().split():
        if any(ch.isdigit() for ch in w) or w in ("g", "kg", "l", "ml"):
            break
        words.append(w)
    return " ".join(words)
