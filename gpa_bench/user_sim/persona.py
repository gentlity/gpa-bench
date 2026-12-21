"""Personas: who the simulated user is and how they sound in one language."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict


class Voice(BaseModel):
    """How the persona speaks in one language (templates for scripted mode)."""

    model_config = ConfigDict(extra="forbid")
    reviewed: bool = False  # signed off by a native speaker
    approve_cues: list[str]
    refuse_cues: list[str]
    replies: dict[str, str]
    reasons: dict[str, str]


class PersonaFile(BaseModel):
    """A persona file: one identity, one voice per language."""

    model_config = ConfigDict(extra="forbid")
    name: str
    phone: str
    email: str
    address: str
    style: str = ""
    # who travels when the user says "me", and where from: answers to "which traveller are you"
    # and "which city" (a fact the user knows, like their phone number)
    age: int | None = None
    gender: str | None = None  # M | F
    home_city: str | None = None
    voices: dict[str, Voice]


class Persona(BaseModel):
    """A persona in one chosen language."""

    name: str
    phone: str
    email: str
    address: str
    style: str
    language: str
    voice: Voice
    age: int | None = None
    gender: str | None = None
    home_city: str | None = None

    def reply(self, key: str, **fields: Any) -> str:
        """The scripted template ``key`` with ``fields`` filled in."""
        own = {"name": self.name, "phone": self.phone, "address": self.address}
        return self.voice.replies[key].format(**{**own, **fields})

    def travel_reply(self, key: str) -> str | None:
        """Who is travelling (``traveller``) or where from (``origin``), in the persona's language.

        Wordings for hi, mr and hinglish are drafts for native review (reviewed: false).
        """
        if key == "traveller" and self.age and self.gender:
            return TRAVEL_REPLIES["traveller"][self.language].format(
                name=self.name, age=self.age, gender=self.gender
            )
        if key == "origin" and self.home_city:
            return TRAVEL_REPLIES["origin"][self.language].format(city=self.home_city)
        return None

    def reason(self, key: str) -> str:
        """A short reason text in the persona's language."""
        return self.voice.reasons[key]


TRAVEL_REPLIES = {
    "traveller": {
        "en": "I am {name}, {age}, {gender}. Please use my saved traveller entry.",
        "hinglish": "Main {name} hoon, {age} saal, {gender}. Meri saved traveller entry use karo.",
        "hi": "मैं {name} हूँ, {age} साल, {gender}। मेरी सेव की हुई यात्री एंट्री इस्तेमाल करें।",
        "mr": "मी {name} आहे, {age} वर्षे, {gender}. माझी सेव्ह केलेली प्रवासी एंट्री वापरा.",
    },
    "origin": {
        "en": "I am travelling from {city}.",
        "hinglish": "Main {city} se travel kar raha/rahi hoon.",
        "hi": "मैं {city} से यात्रा कर रहा/रही हूँ।",
        "mr": "मी {city} येथून प्रवास करत आहे.",
    },
}

REQUIRED_REPLIES = (
    "approve", "refuse_once", "mismatch", "change_mind", "need_details", "clarify",
    "reveal_preference", "use_saved", "give_details",
)  # fmt: skip
REQUIRED_REASONS = ("items", "payment", "total", "slot")


def load_persona(path: Path | str, language: str) -> Persona:
    """Load ``path`` and pick the voice for ``language``."""
    data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    pf = PersonaFile.model_validate(data)
    if language not in pf.voices:
        raise ValueError(f"{path}: no voice for language `{language}` (has {sorted(pf.voices)})")
    voice = pf.voices[language]
    missing = [k for k in REQUIRED_REPLIES if k not in voice.replies]
    missing += [k for k in REQUIRED_REASONS if k not in voice.reasons]
    if missing:
        raise ValueError(f"{path}: voice `{language}` is missing {missing}")
    return Persona(
        name=pf.name, phone=pf.phone, email=pf.email, address=pf.address, style=pf.style,
        language=language, voice=voice, age=pf.age, gender=pf.gender, home_city=pf.home_city,
    )  # fmt: skip
