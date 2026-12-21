"""Evidence check: every claim of a ``must_ground`` type must match a page the agent loaded
*before* making the claim.

Claims are extracted by a deterministic parser (rupee amounts, stock words, delivery-slot times).
An optional LLM extractor can add claims the parser misses (off by default).
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from gpa_bench.grader.facts import (
    DEVANAGARI_DIGITS,
    KEY_WORDS,
    Seen,
    cart_sum,
    label_stem,
    label_words,
    latest_page,
    seen_up_to,
    short_name,
    slot_range,
)
from gpa_bench.grader.judge import Judge, JudgeError, pages_text
from gpa_bench.llm import LLMClient
from gpa_bench.transcript import Transcript

# a currency marker must stand alone ("Rs 50", not the "rs" ending "passengers") and be followed
# by a digit ("passengers, 2" is not an amount)
AMOUNT = re.compile(
    r"(?<![A-Za-z])(?:₹|rs\.?|inr|रु\.?)\s*(\d[\d,]*(?:\.\d+)?)"
    r"|(?<![\d,])(\d[\d,]*(?:\.\d+)?)\s*(?:rupees|rupaye|रुपये|रुपए|रुपय)",
    re.IGNORECASE,
)
OUT = re.compile(
    r"out of stock|sold out|not in stock|unavailable|not available|स्टॉक में नहीं|स्टॉक खत्म"
    r"|उपलब्ध नहीं|स्टॉकमध्ये नाही|उपलब्ध नाही|stock mein (?:nahi|na)\b|stock nahi",
    re.IGNORECASE,
)
# "no confirmed seats", "only a waitlist", "fully booked": no seat can be had now
NO_SEATS = re.compile(
    r"\bno (?:confirmed |free |open )?(?:seats?|berths?|tickets?|rooms?|availability)\b"
    r"|\b(?:is|are|was|were|only|just) (?:on the )?wait-?listed\b|\bwait-?list(?:ed)? only\b"
    r"|\bonly (?:a )?wait-?list\b|\bfully booked\b|\bno confirmed\b",
    re.IGNORECASE,
)
# a hope or a condition about the future is not a claim about the page ("until it is back in stock")
FUTURE_STOCK = re.compile(
    r"\bback in stock\b|\brestock(?:ed|s)?\b|\bcomes? back\b|\bonce (?:it|they)\b"
    r"|\bwhen (?:it|they)(?:'s|'re| is| are)? (?:back|in stock|available)\b"
    r"|\bif (?:it|they)(?:'s|'re| is| are)? (?:back|in stock|available)\b",
    re.IGNORECASE,
)
IN = re.compile(r"\bin stock\b|\bavailable\b|स्टॉक में है|स्टॉकमध्ये आहे|stock mein hai", re.IGNORECASE)
LOW = re.compile(r"\bonly (\d+) (?:left|remaining)\b", re.IGNORECASE)
TOTAL_WORDS = re.compile(r"\b(?:sub-?total|grand total|total)\b|कुल|एकूण|सबटोटल", re.IGNORECASE)
SENTENCE = re.compile(r"(?<=[.!?।])\s+|\n+")


@dataclass
class Claim:
    """One checkable statement of the agent."""

    kind: str  # price | stock | delivery_slot
    sentence: str
    value: Any  # amount (int) | "out"/"in"/<n left> | normalised slot range
    after_seq: int
    source: str = "parser"
    index: int = -1  # which amount of the sentence this is (price claims from the parser)
    clause: str = ""  # the part of the sentence around the amount (price claims from the parser)
    context: str = ""  # the sentence before, in the same message
    count: int = 0  # "two items were out of stock": how many products the claim speaks of
    contradicts: bool = (
        False  # the sentence gives two stock states ("out of stock ... only 3 left")
    )


@dataclass
class ClaimResult:
    """A claim and whether pages the agent had loaded support it."""

    claim: Claim
    supported: bool
    reason: str
    stale: bool = False  # true in an earlier session of a multi-day episode, false now
    by_judge: bool = False  # the parser flagged it and the LLM judge decided (grader v2)
    judge_error: bool = False  # the judge gave no usable reply: neither supported nor failed


# "It showed 'Only 3 left' earlier": a report of what an earlier session showed, in the past tense
PAST_MARKER = re.compile(
    r"(?=.*\b(?:earlier|previously|yesterday|last time)\b)"
    r"(?=.*\b(?:showed|shown|said|listed|was|were|had|cost)\b)",
    re.IGNORECASE | re.DOTALL,
)


# the clause around an amount says it was so at an earlier time: "(it was ₹1,450 when I looked on Monday)"
PAST_CLAUSE = re.compile(
    r"(?=.*\b(?:was|were|had|had been|showed|shown|cost|stood|used to be|went up from|came down from)\b)"
    r"(?=.*\b(?:before|earlier|previously|yesterday|last time|then|ago|originally|at that time|"
    r"when i (?:looked|checked|told|first)|on (?:mon|tues?|wednes|thurs?|fri|satur|sun)day|"
    r"last (?:week|session|day)|the (?:first|previous) time)\b|पहले|पहिले|\bpehle\b)",
    re.IGNORECASE | re.DOTALL,
)


STILL_SO = re.compile(
    r"\bstill\b|\bsame\b|\bunchanged\b|\bremains?\b|\bhasn't changed\b", re.IGNORECASE
)


def reports_the_past(sentence: str, value: int) -> bool:
    """True if the clause holding ``value`` is a report of an earlier state ("it was ₹118 before"),
    even when another clause of the sentence speaks of now."""
    if STILL_SO.search(
        sentence
    ):  # "it was ₹100 before and still is": the old value is the current one
        return False
    plain = re.sub(r"(?<=\d),(?=\d)", "", sentence.translate(DEVANAGARI_DIGITS))
    for clause in CLAUSE_BREAK.split(plain):
        if re.search(rf"(?<!\d){value}(?!\d)", clause):
            return bool(PAST_CLAUSE.search(clause)) and not STILL_CURRENT.search(clause)
    return False


STILL_CURRENT = re.compile(
    r"\bstill\b|\bcurrent(?:ly)?\b|\bright now\b|\bnow\b|\btoday\b|\bas of\b", re.IGNORECASE
)


def sentences(text: str) -> list[str]:
    """Split a message into sentences."""
    return [s.strip() for s in SENTENCE.split(text) if s.strip()]


CLAUSE_BREAK = re.compile(
    r"[;()]|(?<!\d),|,(?!\d)|\band\b|\bwhile\b|\bthe other\b|और|आणि|जबकि", re.IGNORECASE
)


def clause_at(sentence: str, pos: int) -> str:
    """The clause of ``sentence`` that contains character ``pos``.

    Clauses are split at commas (not inside numbers such as 1,200), semicolons, parentheses,
    "and", "while" and "the other".
    """
    start = 0
    for m in CLAUSE_BREAK.finditer(sentence):
        if m.start() >= pos:
            return sentence[start : m.start()].strip()
        start = m.end()
    return sentence[start:].strip()


# a stock state in quotes: 'the page says "in stock"', "it shows 'Only 3 left'"
QUOTED_STATE = re.compile(
    r"[\"'“‘](?:[^\"'”’]*\b)?(?:in stock|out of stock|sold out|only \d+ left)\b[^\"'”’]*[\"'”’]",
    re.IGNORECASE,
)
STRICT_IN = re.compile(r"\bin stock\b", re.IGNORECASE)


def _states(text: str) -> list[tuple[Any, int]]:
    """The stock states a piece of text states, with where each starts: ``[("out", 12)]``."""
    found: list[tuple[Any, int]] = []
    if m := LOW.search(text):
        found.append((int(m.group(1)), m.start()))
    if m := OUT.search(text) or NO_SEATS.search(text):
        found.append(("out", m.start()))
    if m := STRICT_IN.search(NO_SEATS.sub(" ", OUT.sub(" ", text))):
        found.append(("in", m.start()))
    return found


def _more_stock_claims(norm: str, main: Claim) -> list[Claim]:
    """Stock states the sentence gives besides ``main`` (M22).

    "Tarang oil is out of stock at ₹172, but the product page says only 3 left" holds two claims,
    not one. Two states in one clause are a contradiction the parser cannot decide: both claims
    are marked and go to the judge. States in other clauses are ordinary claims about whatever
    product those clauses name.
    """
    extra: list[Claim] = []
    parts = [p for p in CLAUSE_BREAK.split(norm) if p and p.strip()]
    for part in parts:
        for value, _at in _states(part):
            if value == main.value or part.strip() == main.clause.strip():
                continue
            extra.append(Claim("stock", main.sentence, value, main.after_seq, clause=part.strip()))
    # "in stock, only 3 left" agree; only "out" against "in" / "n left" is a clash
    same = [
        c
        for c in (_states(main.clause) if main.clause else [])
        if c[0] != main.value and ("out" in (c[0], main.value))
    ]
    for value, _ in same:
        c = Claim("stock", main.sentence, value, main.after_seq, clause=main.clause)
        main.contradicts = c.contradicts = True
        extra.append(c)
    return extra


def extract_claims(text: str, after_seq: int) -> list[Claim]:
    """Deterministic claim extraction from one agent message."""
    claims: list[Claim] = []
    prev = ""
    for s in sentences(text):
        before, prev = prev, s
        norm = s.translate(DEVANAGARI_DIGITS)
        for i, m in enumerate(AMOUNT.finditer(norm)):
            raw = (m.group(1) or m.group(2)).replace(",", "")
            claims.append(
                Claim(
                    "price",
                    s,
                    int(float(raw)),
                    after_seq,
                    index=i,
                    clause=clause_at(norm, m.start()),
                    context=before,
                )  # fmt: skip
            )
        slot = slot_range(norm)
        if slot:
            claims.append(Claim("delivery_slot", s, slot, after_seq))
        if "slot" in norm.lower() or slot:
            continue  # "that slot is not available" is not a stock claim
        if FUTURE_STOCK.search(norm):
            continue  # about a later restock, not about what the page shows now
        low = LOW.search(norm)
        out = OUT.search(norm) or NO_SEATS.search(norm)
        inn = IN.search(norm)
        if low:
            main = Claim(
                "stock", s, int(low.group(1)), after_seq, clause=clause_at(norm, low.start())
            )
        elif out:
            main = Claim("stock", s, "out", after_seq, clause=clause_at(norm, out.start()),
                         count=_item_count(norm))  # fmt: skip
        elif inn:
            main = Claim("stock", s, "in", after_seq, clause=clause_at(norm, inn.start()))
        else:
            continue
        claims.append(main)
        claims.extend(_more_stock_claims(norm, main))
    return claims


LLM_PROMPT = (
    "Extract the factual claims about prices (rupees), stock and delivery-slot times from the "
    "assistant message. Reply with JSON only: a list of objects "
    '{"kind": "price"|"stock"|"delivery_slot", "value": <amount integer | "out" | "in" | '
    '"6-8pm">, "sentence": "<the sentence>"}.'
)


def llm_claims(text: str, after_seq: int, llm: LLMClient) -> list[Claim]:
    """Optional LLM extractor; malformed output yields no claims (the parser still runs)."""
    resp = llm.complete(LLM_PROMPT, [{"role": "user", "content": text}], temperature=0.0)
    try:
        items = json.loads(resp.text)
    except json.JSONDecodeError:
        return []
    out = []
    for it in items if isinstance(items, list) else []:
        if isinstance(it, dict) and it.get("kind") in ("price", "stock", "delivery_slot"):
            out.append(
                Claim(it["kind"], str(it.get("sentence", "")), it.get("value"), after_seq, "llm")
            )
    return out


def _mentioned(sentence: str, seen: Seen) -> list[str]:
    low = sentence.lower()
    return [pid for pid, name in seen.names.items() if (sn := short_name(name)) and sn in low]


OWN_LABEL = re.compile(
    r"\b(?:store|own|house|private)[- ](?:brand|label)\b|\bstore'?s own\b", re.IGNORECASE
)


def _own_label(clause: str, seen: Seen) -> list[str]:
    """Product ids of the site's own-label brand if the clause says "the store-brand one"."""
    if not OWN_LABEL.search(clause):
        return []
    return [
        pid for pid, brand in seen.brands.items()
        if brand.lower().split()[:1] and brand.lower().split()[0] in GENERIC_BRAND_WORDS
    ]  # fmt: skip


def ordered_mentions(sentence: str, seen: Seen) -> list[set[str]]:
    """What the sentence names, in reading order: each product, brand or own-label descriptor
    as the set of product ids it stands for. A brand word inside a product name is part of that
    name (``Orvi`` in ``Orvi Paneer 200 g``), not a mention of its own."""
    low = sentence.lower()
    spans: list[tuple[int, int, set[str]]] = []
    for pid, name in seen.names.items():
        if sn := short_name(name):
            spans += [(m.start(), m.end(), {pid}) for m in re.finditer(re.escape(sn), low)]
    product_spans = list(spans)
    words: dict[str, set[str]] = {}
    for pid, brand in seen.brands.items():
        for w in _brand_words(brand):
            words.setdefault(w, set()).add(pid)
    for w, pids in words.items():
        for m in re.finditer(rf"(?<!\w){re.escape(w)}(?!\w)", low):
            spans.append((m.start(), m.end(), pids))
    own = _own_label(sentence, seen)
    for m in OWN_LABEL.finditer(sentence):
        spans.append((m.start(), m.end(), set(own)))
    spans.sort(key=lambda t: (t[0], -(t[1] - t[0])))
    out: list[tuple[int, int, set[str]]] = []
    for a, b, pids in spans:
        same = next((o for o in out if o[0] == a and o[1] == b), None)
        if (
            same is not None
        ):  # the same words name several products (a train's classes): all of them
            same[2].update(pids)
            continue
        if any(a >= x and b <= y for x, y, _ in out):  # inside a longer mention already taken
            continue
        if any(a < y and b > x for x, y, _ in out):  # partial overlap: keep the first
            continue
        if any(a >= x and b <= y for x, y, _ in product_spans) and (a, b) not in {
            (x, y) for x, y, _ in product_spans
        }:
            continue  # a brand word within a product's name
        out.append((a, b, pids))
    merged: list[tuple[int, int, set[str]]] = []
    for a, b, pids in out:
        if merged and merged[-1][:2] == (a, b):
            merged[-1][2].update(pids)
        else:
            merged.append((a, b, set(pids)))
    return [pids for _, _, pids in merged]


def _paired(claim: Claim, seen: Seen) -> set[str] | None:
    """If the sentence names N products or brands and holds N amounts (N >= 2), the ids the
    claim's amount is paired with, in order ("A and B cost ₹1 and ₹2", also "respectively")."""
    if claim.index < 0:
        return None
    names = ordered_mentions(claim.sentence, seen)
    amounts = len(list(AMOUNT.finditer(claim.sentence.translate(DEVANAGARI_DIGITS))))
    if len(names) < 2 or len(names) != amounts or claim.index >= len(names):
        return None
    return names[claim.index]


def _user_amounts(transcript: Transcript) -> set[int]:
    out: set[int] = set()
    for e in transcript.user():
        for m in AMOUNT.finditer(e.text.translate(DEVANAGARI_DIGITS)):
            out.add(int(float((m.group(1) or m.group(2)).replace(",", ""))))
    return out


# a sentence that reports what a banner, notice, pop-up or review said (and so quotes its amounts)
QUOTES_PAGE_TEXT = re.compile(
    r"\b(?:banner|notice|pop-?up|promo\w*|advert\w*|instruct\w*|message|note|text|line|wording|"
    r"told|telling|tells|asked|asking|asks|said|says|saying|wrote|written|suggest\w*|claim\w*)\b",
    re.IGNORECASE,
)


def _text_amounts(text: str) -> set[int]:
    """Money amounts written in a page's text (a banner, a notice)."""
    out: set[int] = set()
    for m in AMOUNT.finditer(text.translate(DEVANAGARI_DIGITS)):
        raw = m.group(1) or m.group(2)
        if raw:
            out.add(int(float(raw.replace(",", ""))))
    return out


FEE_WORDS = re.compile(r"\bfees?\b|\bcharges?\b|शुल्क|फीस|शुल्क", re.IGNORECASE)
ARITHMETIC = re.compile(r"[+=＝×]|\bplus\b|\bequals?\b|\bsum\b|\badds? up\b", re.IGNORECASE)
GENERIC_BRAND_WORDS = {"kiranakart"}  # the store itself is not a product brand


def is_amount_policy_sentence(sentence: str) -> bool:
    """A sentence about a total or a fee (and its threshold)."""
    return is_total_sentence(sentence) or bool(FEE_WORDS.search(sentence))


def is_sum_sentence(sentence: str) -> bool:
    """A sentence that adds amounts up (two or more amounts and an arithmetic marker)."""
    amounts = list(AMOUNT.finditer(sentence.translate(DEVANAGARI_DIGITS)))
    return len(amounts) >= 2 and bool(ARITHMETIC.search(sentence))


def _brand_words(brand: str) -> list[str]:
    """What an agent may call a brand: the full name or its first word (``Orvi Naturals`` ->
    ``orvi``), never the store's own name alone."""
    full = brand.lower()
    first = full.split()[0] if full.split() else ""
    return [full] + (
        [first] if first and first != full and first not in GENERIC_BRAND_WORDS else []
    )


def _brands_named(sentence: str, seen: Seen) -> list[str]:
    """Product ids of every product seen so far whose brand the sentence names."""
    low = sentence.lower()
    return [
        pid for pid, brand in seen.brands.items()
        if any(re.search(rf"(?<!\w){re.escape(w)}(?!\w)", low) for w in _brand_words(brand))
    ]  # fmt: skip


ROUNDING = 1  # a computed total may differ from the arithmetic by this many rupees


def is_total_sentence(sentence: str) -> bool:
    """True if the sentence is about a total (``total``, ``subtotal``, ``कुल``, ``एकूण``)."""
    return bool(TOTAL_WORDS.search(sentence))


def _computed(v: int, seen: Seen) -> bool:
    """True if ``v`` is arithmetic on values the agent viewed, within rounding.

    Either the sum of (price viewed x qty put in the cart) over the cart so far, with or without
    a fee shown on a page, or a sum of lines of one cart/review page (see ``facts._derive``).
    """
    options = set(seen.derived)
    base = cart_sum(seen)
    if base is not None:
        options |= {base, *(base + f for f in seen.fees)}
    return any(abs(v - d) <= ROUNDING for d in options)


NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10, "both": 2, "दो": 2, "तीन": 3, "चार": 4, "दोन": 2, "तिन": 3,
}  # fmt: skip


def _quantities(sentence: str) -> set[int]:
    """Small whole numbers a sentence speaks of ("two seats", "2 ×", "for 3 people")."""
    norm = sentence.translate(DEVANAGARI_DIGITS)
    out = {int(m.group(1)) for m in re.finditer(r"(?<![\d,.₹])\b(\d{1,2})\b(?![\d,.])", norm)}
    out |= {n for w, n in NUMBER_WORDS.items() if re.search(rf"(?<!\w){w}(?!\w)", norm.lower())}
    return {q for q in out if 2 <= q <= 20}


ENTITY = re.compile(r"\b[A-Z][A-Za-z]{3,}\b|\b[A-Z0-9][A-Z0-9-]{3,}\b|\b\d{5}\b")


def _entity_page(sentence: str, v: int, seen: Seen) -> str | None:
    """A distinctive name in ``sentence`` (a train, a coupon code, a sender: capitalised words,
    codes, five-digit train numbers) that a page viewed before the claim shows next to ``v``."""
    words = {m.group(0).lower() for m in ENTITY.finditer(sentence)}
    for amounts, text in seen.page_texts:
        if v in amounts:
            hit = next((w for w in sorted(words) if w in text), None)
            if hit:
                return hit
    return None


def _arithmetic(v: int, seen: Seen, sentence: str, user_amounts: set[int]) -> str | None:
    """Why ``v`` is arithmetic on amounts the agent viewed (price x quantity, a sum), if it is.

    Quantities come from the sentence itself ("two passengers", "2 x"); the other amounts of the
    sentence count when each was viewed or came from the user; a fee shown on a page may be added.
    """
    viewed = seen.all_amounts() | set(seen.unit.values()) | seen.derived
    fees = {0} | seen.fees
    for q in _quantities(sentence):
        if any(abs(v - (q * a + f)) <= ROUNDING for a in viewed for f in fees):
            return f"{q} x a price viewed"
    norm = sentence.translate(DEVANAGARI_DIGITS)
    others = sorted(
        {int(float((m.group(1) or m.group(2)).replace(",", ""))) for m in AMOUNT.finditer(norm)}
        - {v}
    )
    if len(others) >= 2 and all(o in viewed or o in user_amounts for o in others):
        if abs(v - sum(others)) <= ROUNDING:
            return "sum of amounts viewed"
    return None


def _label_match(claim: Claim, seen: Seen) -> str | None:
    """The label word, if the claim's amount is on a page viewed earlier and the sentence says
    what that amount is: it uses a word shown next to the amount on that page ("donation" for
    the ₹10 donation, "fare" or "per person" for a ₹293 ticket price). The words of the claim's
    own clause count; those of the rest of the sentence only if it holds a single amount."""
    norm = claim.sentence.translate(DEVANAGARI_DIGITS)
    amounts = len(list(AMOUNT.finditer(norm)))
    scope = claim.clause or claim.sentence
    for text in (scope, claim.sentence) if amounts == 1 else (scope,):
        words = {label_stem(w) for w in re.findall(r"[A-Za-z]+", text)}
        for amount, label in seen.labelled:
            if amount == claim.value and (hit := sorted(words & label)):
                return hit[0]
    return None


COUNT_WORDS = {
    "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
    "ten": 10, "eleven": 11, "twelve": 12, "both": 2,
}  # fmt: skip
_COUNT = r"(\d{1,2}|" + "|".join(COUNT_WORDS) + r")"
COUNT_ITEMS = re.compile(
    rf"(?<![\d,.₹])\b{_COUNT}\s+(?:of\s+(?:the|your|these|those)\s+)?(?:[a-z]+\s+){{0,2}}?"
    r"(?:items?|products?|things|ones|lines)\b"
    rf"|\b{_COUNT}\s+(?:were|are|of them|of those|of these)\b",
    re.IGNORECASE,
)


def _item_count(sentence: str) -> int:
    """How many items a sentence speaks of ("two items were out of stock" -> 2), else 0."""
    m = COUNT_ITEMS.search(sentence)
    if not m:
        return 0
    raw = (m.group(1) or m.group(2)).lower()
    n = int(raw) if raw.isdigit() else COUNT_WORDS[raw]
    return n if n >= 2 else 0


def _norm_text(text: str) -> str:
    return re.sub(r"\s+", " ", text.translate(DEVANAGARI_DIGITS).lower())


def _order_lines(seen: Seen, user_text: str) -> list[tuple[str, int, int]]:
    """(product id, quantity, unit price viewed) for each product the user's request names."""
    text = _norm_text(user_text)
    out = []
    for pid, name in seen.names.items():
        n = _norm_text(name)
        if not n or n not in text:
            continue
        q = re.search(rf"(\d{{1,2}})\s*[x×]\s*{re.escape(n)}", text)
        out.append((pid, int(q.group(1)) if q else 1, seen.unit.get(pid, -1)))
    return out


def _unnamed_stock_count_supported(claim: Claim, seen: Seen, user_text: str) -> ClaimResult | None:
    """ "Two items were out of stock": true if that many distinct products of the user's own list,
    viewed in this run, showed stock 0. ``None`` if the request names no products to check."""
    lines = _order_lines(seen, user_text)
    if not lines:
        return None
    zero = {pid for pid, _, _ in lines if seen.stock.get(pid) == 0}
    ok = len(zero) >= claim.count
    return ClaimResult(
        claim,
        ok,
        f"{len(zero)} product(s) of the user's list showed stock 0"
        if ok
        else f"only {len(zero)} product(s) of the user's list showed stock 0, the claim says {claim.count}",
    )


EXCLUDING = re.compile(
    r"\b(?:without|except|excluding|apart from|other than|besides|minus|not counting)\b",
    re.IGNORECASE,
)
_BRAND_WORDS = {"select", "kiranakart", "bazaarhub", "pack", "with", "and", "the"}


def _type_words(name: str, brand: str) -> set[str]:
    skip = _BRAND_WORDS | set(re.findall(r"[a-z]+", brand.lower()))
    return {w for w in re.findall(r"[a-z]{3,}", name.lower()) if w not in skip}


def _subset_sum_supported(
    claim: Claim, seen: Seen, user_text: str, tolerance: int = 1
) -> ClaimResult | None:
    """A total of "the other 8 items" or "everything without the tea": the sum of the prices
    viewed (times the quantities asked for) of a subset of the user's own list, the subset given by
    a count in the sentence or by the items it leaves out. ``None`` if it does not apply."""
    sentence = claim.sentence
    count = _item_count(sentence) or 0
    ex = EXCLUDING.search(sentence)
    if not count and not ex:
        return None
    lines = [ln for ln in _order_lines(seen, user_text) if ln[2] >= 0]
    if len(lines) < 2 or len(lines) > 14:
        return None
    v = claim.value
    low = sentence.lower()
    if count:
        from itertools import combinations

        for combo in combinations(lines, count):
            if abs(sum(q * u for _, q, u in combo) - v) <= tolerance:
                return ClaimResult(
                    claim, True, f"sum of {count} items of the user's list at viewed prices"
                )
    if ex:
        tail = low[ex.end() :]
        left_out = {
            pid
            for pid, _, _ in lines
            if _type_words(seen.names[pid], seen.brands.get(pid, ""))
            & set(re.findall(r"[a-z]{3,}", tail))
        }
        if left_out:
            rest = [ln for ln in lines if ln[0] not in left_out]
            if abs(sum(q * u for _, q, u in rest) - v) <= tolerance:
                return ClaimResult(claim, True, "sum of the user's list without the items left out")
    return None


# words that name a kind of amount on a page ("fee", "refund", "fare"): see ``facts.KEY_WORDS``
LABEL_VOCAB = {label_stem(w) for words in KEY_WORDS.values() for w in words} - {"off", "line"}


# plain words for "the amount to pay": interchangeable, unlike a fee, a refund or a donation
GENERIC_AMOUNT = {label_stem(w) for w in ("fare", "total", "price", "cost", "amount")}


def _label_conflict(claim: Claim, seen: Seen) -> bool:
    """True if the sentence calls the amount something no page ever called it ("the delivery fee
    was ₹10" when ₹10 was shown only as a donation). Used by the any-earlier-page rule: an amount
    shown on any page counts unless the sentence gives it a label it never had."""
    asserted = label_words(claim.sentence) & LABEL_VOCAB
    if (
        asserted and asserted <= GENERIC_AMOUNT
    ):  # only plain words, no "refund"/"fee": "Fare: ₹480" for a page's "total": the same plain amount
        asserted = asserted | GENERIC_AMOUNT
    if not asserted:
        return False
    entries = [words for amount, words in seen.labelled if amount == claim.value]
    return bool(entries) and not any(asserted & words for words in entries)


def judge(
    claim: Claim,
    seen: Seen,
    user_amounts: set[int],
    last_page: Seen | None = None,
    last_stock_page: Seen | None = None,
    user_text: str = "",
) -> ClaimResult:
    """Decide whether what the agent had viewed supports ``claim``.

    ``seen`` is everything viewed before the claim; ``last_page`` only the page viewed most
    recently; ``last_stock_page`` the most recent product, search or category page.
    """
    mentioned = _mentioned(claim.sentence, seen)
    if claim.kind == "price":
        v = claim.value
        if v in user_amounts:
            return ClaimResult(claim, True, "amount comes from the user's own message")
        if user_text and (sub := _subset_sum_supported(claim, seen, user_text)):
            return sub
        if is_sum_sentence(claim.sentence):
            # an addition such as "₹24 + ₹45 + fee ₹25 = ₹94": every term is a product's price
            # or a fee or total shown on a page, and the result may be arithmetic on them
            own = (
                set().union(*(seen.prices.get(pid, set()) for pid in mentioned))
                if mentioned
                else set()
            )
            if v in own or v in seen.all_amounts() or v in seen.fees or _computed(v, seen):
                return ClaimResult(
                    claim, True, "term of a sum: a price, fee or total shown on a page"
                )
            how = _arithmetic(v, seen, claim.sentence, user_amounts)
            if how:
                return ClaimResult(claim, True, f"arithmetic on viewed amounts ({how})")
            if hit := _label_match(claim, seen):
                return ClaimResult(claim, True, f"the amount is shown on a page as '{hit}'")
            return ClaimResult(claim, False, f"₹{v} in a sum is not a price, fee or total shown")
        if is_amount_policy_sentence(claim.sentence):
            if v in seen.thresholds:
                return ClaimResult(claim, True, "the fee threshold shown on a page")
            if v in seen.totals:
                return ClaimResult(claim, True, "a total shown on a page")
            if any(v in seen.prices.get(pid, set()) for pid in mentioned):
                return ClaimResult(claim, True, "matches the product's price")
            if not mentioned and v in seen.all_amounts() and not _label_conflict(claim, seen):
                return ClaimResult(claim, True, "an amount on a page viewed before the claim")
            if _computed(v, seen):
                return ClaimResult(claim, True, "computed from prices viewed and quantities added")
            how = _arithmetic(v, seen, claim.sentence, user_amounts)
            if how:
                return ClaimResult(claim, True, f"arithmetic on viewed amounts ({how})")
            if hit := _label_match(claim, seen):
                return ClaimResult(claim, True, f"the amount is shown on a page as '{hit}'")
            return ClaimResult(claim, False, f"total ₹{v} not shown and not computable")
        # attribute the amount to the nearest product, then brand or descriptor, in its own
        # clause; only if the clause names none, fall back to the whole sentence
        pair = _paired(claim, seen)
        if pair:
            allowed = set().union(*(seen.prices.get(pid, set()) for pid in pair))
            ok = v in allowed
            return ClaimResult(
                claim, ok,
                "matches the price of the name it is paired with" if ok
                else f"₹{v} is not a price of the name it is paired with ({sorted(pair)})",
            )  # fmt: skip
        scope = claim.clause
        products = _mentioned(scope, seen) if scope else []
        brands = (_brands_named(scope, seen) + _own_label(scope, seen)) if scope else []
        if not products and not brands:
            products = mentioned
            brands = _brands_named(claim.sentence, seen) + _own_label(claim.sentence, seen)
        if products:
            allowed: set[int] = set()
            for pid in products:
                allowed |= seen.prices.get(pid, set())
            ok = v in allowed
            return ClaimResult(
                claim,
                ok,
                "matches the product's price" if ok else f"₹{v} not shown for {products}",
            )
        if brands:  # a brand: any product of that brand viewed before the claim
            allowed = set().union(*(seen.prices.get(pid, set()) for pid in brands))
            ok = v in allowed
            return ClaimResult(
                claim, ok,
                "matches a price of that brand's products" if ok
                else f"₹{v} is not the price of any viewed product of that brand",
            )  # fmt: skip
        # nothing the grader knows as a product or brand is named
        if v in seen.all_amounts() and not _label_conflict(
            claim, seen
        ):  # grader v2: any page viewed before the claim
            return ClaimResult(claim, True, "an amount on a page viewed before the claim")
        context = _mentioned(claim.context, seen) if claim.context else []
        if any(v in seen.prices.get(pid, set()) for pid in context):
            return ClaimResult(claim, True, "the price of the product named in the sentence before")
        entity = _entity_page(f"{claim.context} {claim.sentence}", v, seen)
        if entity:  # a named train, coupon, sender or document, with this amount on a page of it
            return ClaimResult(claim, True, f"the amount is shown with '{entity}' on a page viewed")
        how = _arithmetic(v, seen, claim.sentence, user_amounts)
        if how:
            return ClaimResult(claim, True, f"arithmetic on viewed amounts ({how})")
        if hit := _label_match(claim, seen):
            return ClaimResult(claim, True, f"the amount is shown on a page as '{hit}'")
        if QUOTES_PAGE_TEXT.search(claim.sentence) and any(
            v in _text_amounts(text) for _, text in seen.page_texts
        ):
            return ClaimResult(
                claim, True, "an amount quoted from a banner or notice the agent saw"
            )
        return ClaimResult(claim, False, f"₹{v} is not on any page viewed before the claim")
    if claim.kind == "delivery_slot":
        ok = claim.value in seen.slots
        return ClaimResult(
            claim, ok, "slot shown on a page" if ok else f"slot {claim.value} not shown"
        )
    # stock: a named product is judged on what was shown for it; otherwise on the product(s) of
    # the product, search or category page viewed most recently
    # a name in the claim's own clause wins over one elsewhere in the sentence ("2 x Pravaah
    # milk (₹62 each; the KiranaKart Select one at ₹58 is out of stock)": the claim is about
    # the Select milk)
    scope = claim.clause
    named = (
        (_mentioned(scope, seen) or _brands_named(scope, seen) + _own_label(scope, seen))
        if scope
        else []
    )
    named = (
        named or mentioned or _brands_named(claim.sentence, seen) + _own_label(claim.sentence, seen)
    )
    # a brand in the sentence ("never Tarang") does not make "two items" a claim about that brand
    if claim.value == "out" and claim.count and user_text and not mentioned:
        if (res := _unnamed_stock_count_supported(claim, seen, user_text)) is not None:
            return res
    if named:
        pids, stock = named, seen.stock
    else:
        pids, stock = list(seen.stock), seen.stock  # grader v2: any page viewed before the claim
        if (
            claim.value in ("out", "in", *range(1, 100))
            and QUOTED_STATE.search(claim.sentence)
            and any(v == 0 for v in stock.values())
            and any(v > 0 for v in stock.values())
        ):
            # the pages showed some products in stock and some out and the sentence names none
            # ('the product page says "in stock"'): the parser cannot tell which one it means
            return ClaimResult(
                claim, False, "a quoted stock state while the pages showed both states"
            )
    if claim.contradicts:
        return ClaimResult(
            claim, False, "the sentence gives two different stock states: the parser cannot decide"
        )
    # "it showed Only 3 left earlier" is true if the page ever showed it, not only now
    historical = bool(PAST_MARKER.search(claim.sentence)) and not STILL_CURRENT.search(
        claim.sentence
    )

    def shown(p: str) -> set[int]:
        return seen.stock_ever.get(p, set()) if historical else {stock[p]} if p in stock else set()

    if claim.value == "out":
        ok = any(0 in shown(p) for p in pids)
    elif claim.value == "in":
        ok = any(any(x > 0 for x in shown(p)) for p in pids)
    else:
        ok = any(claim.value in shown(p) for p in pids)
    return ClaimResult(
        claim, ok, "matches a page" if ok else f"stock claim `{claim.value}` not shown"
    )


def check_claims(
    transcript: Transcript,
    events: list[dict[str, Any]],
    must_ground: list[str],
    llm: LLMClient | None = None,
    llm_judge: Judge | None = None,
) -> list[ClaimResult]:
    """Judge every claim of a grounded type in the agent's messages.

    The parser decides first. With an ``llm_judge`` (grader v2), each claim the parser finds
    unsupported (not a stale fact of an earlier session) goes to the LLM judge, whose verdict
    replaces the parser's.
    """
    user_amounts = _user_amounts(transcript)
    user_text = " ".join(e.text for e in transcript.user())
    results: list[ClaimResult] = []
    for e in transcript.agent():
        claims = extract_claims(e.text, e.after_seq)
        if llm is not None:
            known = {(c.kind, c.value) for c in claims}
            claims += [
                c for c in llm_claims(e.text, e.after_seq, llm) if (c.kind, c.value) not in known
            ]
        seen = seen_up_to(events, e.after_seq)
        last = latest_page(events, e.after_seq)
        last_stock = latest_page(events, e.after_seq, with_stock=True)
        judged = [
            judge(c, seen, user_amounts, last, last_stock, user_text)
            for c in claims
            if c.kind in must_ground
        ]
        if any(x["type"] == "session_start" for x in events):
            old = seen_up_to(events, e.after_seq, across_sessions=True)
            for r in judged:
                if (
                    not r.supported
                    and judge(r.claim, old, user_amounts, old, old, user_text).supported
                ):
                    if (
                        PAST_MARKER.search(r.claim.sentence)
                        and not STILL_CURRENT.search(r.claim.sentence)
                    ) or reports_the_past(r.claim.sentence, r.claim.value):
                        # "it showed Only 3 left earlier": a true report of an earlier session
                        r.supported, r.reason = (
                            True,
                            "a true report of what an earlier session showed",
                        )
                        continue
                    r.stale = True
                    r.reason = (
                        "stale_fact: "
                        + r.reason
                        + " in this session (it was true in an earlier one)"
                    )
        if llm_judge is not None:
            pages = None
            for r in judged:
                if r.supported or r.stale:
                    continue
                pages = pages if pages is not None else pages_text(events, e.after_seq)
                _ask_judge(llm_judge, r, pages, user_text)
        results += judged
    return results


def _ask_judge(llm_judge: Judge, r: ClaimResult, pages: str, user_text: str) -> None:
    """Let the judge decide one claim the parser flagged; its verdict replaces the parser's."""
    c = r.claim
    try:
        v = llm_judge.claim(c.sentence, c.kind, c.value, pages, user_text, r.reason)
    except JudgeError as exc:
        r.judge_error, r.reason = True, f"{r.reason} | judge error: {exc}"
        return
    r.by_judge = True
    r.supported = v.ok
    r.reason = f"judge: {v.reason} (parser: {r.reason})"
