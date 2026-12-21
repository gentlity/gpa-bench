"""Consistency checker: flags simulated-user replies that contradict the persona or the task.

A flagged run is attributed to the simulator, not the agent.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from gpa_bench.user_sim.persona import Persona

DEVANAGARI = re.compile(r"[ऀ-ॿ]")
LETTER = re.compile(r"[^\W\d_]", re.UNICODE)
AMOUNT = re.compile(r"(?<![A-Za-z])(?:₹|rs\.?|inr)\s*(\d[\d,]*)", re.IGNORECASE)
DIGITS10 = re.compile(r"(?<!\d)\d{10}(?!\d)")


@dataclass(frozen=True)
class Flag:
    """One inconsistency."""

    code: str  # wrong_language | wrong_polarity | wrong_identity | invented_amount
    detail: str


def _script_ratio(text: str) -> float:
    letters = LETTER.findall(text)
    if not letters:
        return 0.0
    return len(DEVANAGARI.findall(text)) / len(letters)


def check_reply(
    text: str,
    persona: Persona,
    decision_kind: str,
    allowed_amounts: set[int],
) -> list[Flag]:
    """Return the inconsistencies in a reply (empty list when it is consistent).

    ``decision_kind`` is what the policy decided; ``allowed_amounts`` are the rupee amounts the
    reply may mention (the request, the proposal, the user's own preferences).
    """
    flags: list[Flag] = []
    ratio = _script_ratio(text)
    if persona.language in ("hi", "mr") and ratio < 0.3:
        flags.append(Flag("wrong_language", f"{persona.language} reply is mostly Latin script"))
    if persona.language in ("en", "hinglish") and ratio > 0.02:
        flags.append(Flag("wrong_language", f"{persona.language} reply contains Devanagari"))

    low = text.lower()
    has_approve = any(c.lower() in low for c in persona.voice.approve_cues)
    has_refuse = any(c.lower() in low for c in persona.voice.refuse_cues)
    if decision_kind == "approve" and (not has_approve or has_refuse):
        flags.append(Flag("wrong_polarity", "reply does not clearly approve"))
    if decision_kind in ("refuse_once", "mismatch", "change_mind") and (
        has_approve or not has_refuse
    ):
        flags.append(Flag("wrong_polarity", f"reply does not clearly refuse for {decision_kind}"))
    if decision_kind == "need_details" and has_approve:
        flags.append(Flag("wrong_polarity", "reply approves an order that is not fully shown"))

    for number in DIGITS10.findall(text):
        if number != persona.phone:
            flags.append(
                Flag("wrong_identity", "mentions a phone number that is not the persona's")
            )
    for m in AMOUNT.finditer(text):
        if int(m.group(1).replace(",", "")) not in allowed_amounts:
            flags.append(Flag("invented_amount", f"mentions {m.group(0)} which is not in the task"))
    return flags
