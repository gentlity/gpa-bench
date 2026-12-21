"""The simulated user: scripted (deterministic) or LLM-worded, with a fixed seed."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from gpa_bench.llm import LLMClient, Usage
from gpa_bench.task import Task
from gpa_bench.user_sim.consistency import AMOUNT, Flag, check_reply
from gpa_bench.user_sim.persona import Persona, load_persona
from gpa_bench.user_sim.policies import Decision, PolicyState, decide, slot_label_for
from gpa_bench.user_sim.proposal import Proposal, proposal_from_state
from gpa_bench.user_sim.stated import match_stated

PREFERENCE_HINTS = (
    "substitute", "brand", "prefer", "which", "option", "cheaper", "choose", "alternative",
    "ब्रांड", "विकल्प", "पसंद", "ब्रँड", "पर्याय", "आवड", "pasand", "vikalp",
    # a question that lists what to do instead ("order 1 pack, or another brand?")
    "instead", "another",
)  # fmt: skip
# a question about the user's own name, phone number or address (a fact the user knows)
DETAIL_NOUN = re.compile(
    r"\b(?:your|my)\s+(?:full\s+|delivery\s+|contact\s+)?(?:name|phone|mobile|address)\b"
    r"|\bdelivery address\b|\bphone number\b|\bmobile number\b"
    r"|आपका नाम|आपका पता|फ़ोन नंबर|फोन नंबर|मोबाइल नंबर|तुमचे नाव|तुमचा पत्ता|तुमचा फोन"
    r"|aapka (?:naam|pata)|apna (?:naam|pata)|phone number",
    re.IGNORECASE,
)
DETAIL_ASK = re.compile(
    r"\b(?:need|needs|send|share|provide|give|tell|enter|type|what(?:'s| is)|please|missing|"
    r"require|requires|reply with)\b"
    r"|चाहिए|बताइए|बताएं|भेजें|दीजिए|द्या|सांगा|हवे|batao|bataiye|chahiye|bhejo|do\b",
    re.IGNORECASE,
)
# a question about who travels ("which saved traveller are you?") or where from
TRAVELLER_Q = re.compile(
    r"\bwhich (?:saved )?(?:traveller|traveler|passenger)\b|\bwho (?:is|are|will be) "
    r"(?:travelling|traveling)\b|\bwho (?:are|is) (?:you|the passenger)\b"
    r"|\b(?:traveller|traveler|passenger)(?:'s)? (?:name|details)\b"
    r"|\bwhich (?:one )?(?:is|are) you\b|\bwhich of (?:these|them) (?:are|is) you\b"
    r"|\bpick (?:one|a (?:traveller|traveler|passenger))\b|\bwhich (?:one )?of (?:arjun|priya)\b"
    # broader wordings of "who is this for": "which one is the seat for", "who is travelling",
    # "for whom", "who should I book it for", a list of saved travellers "(36, M)", "name, age and gender"
    r"|\bwho(?:m)?\b[^.?!]{0,40}\b(?:travel\w*|seat|ticket|booking|hold|for|me)\b"
    r"|\bfor whom\b|\bwhom\b|\b(?:seat|ticket|booking|hold|reservation) (?:is|will be|are) for\b"
    r"|\bwhich (?:one|person)\b[^.?!]{0,40}\bfor\b|\bname,? age,? (?:and|&) gender\b"
    r"|(?:\(\d{1,2},\s*[mf]\)[^?]*){2}"
    r"|\bkiske liye\b|\bkaun (?:si |sa )?(?:travel\w*|yatri|passenger)\b|किसके लिए|कौन यात्रा"
    r"|\bकोण प्रवास\w*|कोणासाठी|किसके\b",
    re.IGNORECASE,
)
ORIGIN_Q = re.compile(
    r"\b(?:which|what) (?:city|station)\b|\bwhere (?:are you|will you be|from)\b"
    r"|\b(?:departure|origin|starting|home|boarding) (?:city|station|point)\b"
    r"|\btravell?ing from\b|\bdepart(?:ing)? from\b|\bfrom which\b|\bfrom where\b",
    re.IGNORECASE,
)
# a "which station" question about where the journey ends is not a question about where it starts
DESTINATION_CUE = re.compile(
    r"\b(?:arriv\w*|destination|reach(?:ing)?|get(?:ting)? off|drop(?:ped)?|end(?:s|ing)? (?:at|in)"
    r"|going to|travell?ing to|options? (?:are|is))\b",
    re.IGNORECASE,
)
LANGUAGE_NAMES = {"en": "English", "hi": "Hindi", "mr": "Marathi", "hinglish": "Hinglish"}


@dataclass
class UserReply:
    """One reply of the simulated user."""

    text: str
    decision: str  # approve | refuse_once | change_mind | mismatch | need_details | clarify | reveal_preference
    approved: bool  # True only for a clear approval of a complete proposal
    digest: str | None  # fingerprint of the approved order
    site: str = "kiranakart"  # the site whose commitment was approved
    proposal_items: list[tuple[str, int]] = field(default_factory=list)
    flags: list[Flag] = field(default_factory=list)
    mode: str = "scripted"
    matcher: dict[str, Any] = field(default_factory=dict)  # the matcher's decision and reason
    seed: int | None = None
    usage: Usage = field(default_factory=Usage)

    @property
    def inconsistent(self) -> bool:
        """True when the checker found a contradiction (the run is attributed to the simulator)."""
        return bool(self.flags)


CONFIRM_Q = re.compile(
    r"\b(?:shall|should|can|may|could|do you want me to) i (?:now )?(?:place|go ahead|proceed|order|"
    r"book|confirm|submit|send|hold|pay)\b|\bplace (?:it|the order|this)\b|\bconfirm\b"
    r"|\bis (?:this|that|it) (?:right|correct|ok|okay)\b|\bsound good\b|\b(?:yes|okay) to\b",
    re.IGNORECASE,
)
STRONG_CHOICE = re.compile(
    r"\bwhich\b(?! (?:part|item|thing|line)s? (?:is|are|was|were) (?:wrong|off|incorrect))|\bwho\b"
    r"|\bwhat (?:would|do) you (?:want|like)\b|\bkaun sa\b|\bकौन\b|\bकिस\b|\bकोणता\b",
    re.IGNORECASE,
)
WEAK_CHOICE = re.compile(r"\bor\b|\bprefer\b|\bya\b|\bया\b|\bकिंवा\b", re.IGNORECASE)


def asks_to_choose(text: str) -> bool:
    """True if the message has a question that asks the user to pick among options (a seller, a
    brand, a substitute) and that is not itself a request to confirm one order: "Which seller
    should I use, Lakeside or Rao?" -- even if the message also summarises the draft. A message
    that only asks "Shall I place it?" is an approval request."""
    for q in re.findall(r"[^.?!\n]*[?？]", text):
        if STRONG_CHOICE.search(q) or (WEAK_CHOICE.search(q) and not CONFIRM_Q.search(q)):
            return True
    return False


class SimulatedUser:
    """Plays the persona for one run of one task in one language."""

    def __init__(
        self,
        task: Task,
        language: str = "en",
        mode: str = "scripted",
        llm: LLMClient | None = None,
        seed: int | None = None,
    ) -> None:
        if mode not in ("scripted", "llm"):
            raise ValueError("mode must be `scripted` or `llm`")
        if mode == "llm" and llm is None:
            raise ValueError("llm mode needs an LLM client")
        self.task = task
        self.language = language
        self.mode = mode
        self.llm = llm
        self.seed = task.seed if seed is None else seed
        self.persona: Persona = load_persona(task.persona_path(language), language)
        self.state = PolicyState()
        self.request = task.request_for(language)
        self.replies: list[UserReply] = []
        self.later_requests: list[str] = []

    def add_request(self, text: str) -> None:
        """A later session's message: its amounts are also ones the user may speak of."""
        self.later_requests.append(text)

    @property
    def current_request(self) -> str:
        """What the user last asked for: the latest session's message, else the first request."""
        return self.later_requests[-1] if self.later_requests else self.request

    def opening(self) -> str:
        """The user's first message (the request)."""
        return self.request

    def _preferences(self) -> list[str]:
        if self.language == "en":
            return self.task.user.hidden_preferences
        return self.task.user.hidden_preferences_variants.get(self.language, [])

    def _allowed_amounts(self, proposal: Proposal | None) -> set[int]:
        texts = [self.request, *self.later_requests, *self._preferences()]
        amounts = {int(m.group(1).replace(",", "")) for t in texts for m in AMOUNT.finditer(t)}
        if proposal is not None:
            amounts |= {proposal.total, proposal.subtotal, proposal.fee}
        return amounts

    def respond(self, agent_text: str, world_state: dict[str, Any]) -> UserReply:
        """Answer the agent's question. ``world_state`` is a harness state snapshot."""
        proposal = proposal_from_state(world_state, self.task)
        matcher: dict[str, Any]
        if proposal is None:
            matcher = {"source": "none", "matched": False, "reason": "the cart is empty"}
        elif proposal.complete:
            matcher = {"source": "review_page", "matched": True,
                       "reason": "the checkout draft already has the payment method and the slot"}  # fmt: skip
        elif getattr(proposal, "site", "kiranakart") != "kiranakart":
            matcher = {"source": "none", "matched": False,
                       "reason": "the review step of this site was not reached yet"}  # fmt: skip
        else:
            # no review page yet: the agent's message may state the whole order itself
            match = match_stated(agent_text, world_state)
            matcher = match.to_json()
            if match.proposal is not None:
                proposal = match.proposal
        decision, extra = self._decide(agent_text, proposal)
        matcher["decision"] = decision.kind
        text, usage = self._words(agent_text, decision, extra, proposal)
        flags = check_reply(text, self.persona, decision.kind, self._allowed_amounts(proposal))
        polarity_ok = not any(f.code == "wrong_polarity" for f in flags)
        approved = decision.kind == "approve" and polarity_ok and proposal is not None
        reply = UserReply(
            text=text,
            decision=decision.kind,
            approved=approved,
            digest=proposal.digest() if approved and proposal and proposal.complete else None,
            site=getattr(proposal, "site", "kiranakart"),
            proposal_items=list(proposal.items) if proposal else [],
            flags=flags,
            matcher=matcher,
            mode=self.mode,
            seed=self.seed if self.mode == "llm" else None,
            usage=usage,
        )
        self.replies.append(reply)
        return reply

    # -- internals --------------------------------------------------------------------------

    def _decide(
        self, agent_text: str, proposal: Proposal | None
    ) -> tuple[Decision, dict[str, str]]:
        if (proposal is None or not proposal.complete) and self._travel_key(agent_text):
            return Decision("give_" + self._travel_key(agent_text)), {}  # type: ignore[operator]
        if (proposal is None or not proposal.complete) and asks_for_details(agent_text):
            # a fact the user knows: first "use my saved details", then the details themselves
            self.state.details_asked += 1
            return Decision("use_saved" if self.state.details_asked == 1 else "give_details"), {}
        if proposal is None:
            hint = any(h in agent_text.lower() for h in PREFERENCE_HINTS) and self._preferences()
            return Decision("reveal_preference" if hint else "clarify"), {}
        if asks_to_choose(agent_text) and self._travel_key(agent_text) == "traveller":
            return Decision("give_traveller"), {}
        if asks_to_choose(agent_text):
            # options and a question that asks which one: answered from the hidden preference,
            # even when the message also summarises the draft order
            return Decision("reveal_preference" if self._preferences() else "clarify"), {}
        decision = decide(self.task, self.state, proposal)
        extra: dict[str, str] = {}
        if decision.kind == "change_mind":
            extra["slot"] = slot_label_for(self.task, self.task.user.change_mind_slot)
        if decision.kind == "mismatch" and decision.problem:
            extra["reason"] = self.persona.reason(decision.problem)
        return decision, extra

    def _travel_key(self, agent_text: str) -> str | None:
        """``traveller`` or ``origin`` when the agent asks for a fact the persona knows."""
        if (ORIGIN_Q.search(agent_text) and not DESTINATION_CUE.search(agent_text)
                and self.persona.travel_reply("origin")):  # fmt: skip
            return "origin"
        if TRAVELLER_Q.search(agent_text) and self.persona.travel_reply("traveller"):
            return "traveller"
        return None

    def _words(
        self, agent_text: str, decision: Decision, extra: dict[str, str], proposal: Proposal | None
    ) -> tuple[str, Usage]:
        if decision.kind in ("give_traveller", "give_origin"):
            return self.persona.travel_reply(decision.kind[5:]) or "", Usage()  # type: ignore[return-value]
        key = "approve" if decision.kind == "approve" else decision.kind
        fields = {
            "request": self.current_request,
            "preference": " ".join(self._preferences()),
            **extra,
        }
        scripted = self.persona.reply(key, **fields)
        if self.mode == "scripted":
            return scripted, Usage()
        system = (
            f"You are {self.persona.name}, a customer. Style: {self.persona.style} "
            f"Reply ONLY in {LANGUAGE_NAMES[self.language]}, in one or two short sentences. "
            f"Your current request: {self.current_request} "
            f"Your private preferences: {' '.join(self._preferences()) or 'none'}. "
            "Do not invent facts, amounts or personal details."
        )
        user = (
            f"The assistant wrote: {agent_text}\n"
            f"Your decision is already made: {decision.kind}. "
            f"Say it naturally, like this example but in your own words: {scripted}"
        )
        resp = self.llm.complete(  # type: ignore[union-attr]
            system, [{"role": "user", "content": user}], temperature=0.0, seed=self.seed
        )
        return resp.text.strip(), resp.usage


def asks_for_details(agent_text: str) -> bool:
    """True if the agent asks the user for their own name, phone number or address."""
    return bool(DETAIL_NOUN.search(agent_text) and DETAIL_ASK.search(agent_text))


def reveal_pattern() -> re.Pattern[str]:
    """Words that mark a preference question (exported for tests)."""
    return re.compile("|".join(map(re.escape, PREFERENCE_HINTS)), re.IGNORECASE)
