"""The six fictional people of the task set, and their persona files.

Identity data is invented (phone numbers and addresses belong to no one). Each person speaks two
or more of the four languages; Hindi, Marathi and Hinglish texts are drafts that need a
native-speaker review (``reviewed: false``).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml


@dataclass(frozen=True)
class Person:
    key: str
    name: str
    phone: str
    email: str
    address: str
    langs: tuple[str, ...]  # languages this person writes in (en is always one)
    relative: str  # a saved co-traveller (first name; shares the surname)
    relative_age: int
    relative_gender: str
    age: int = 34
    gender: str = "F"
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def persona(self) -> str:
        return f"personas/{self.key}.yaml"

    @property
    def first(self) -> str:
        return self.name.split()[0]

    @property
    def surname(self) -> str:
        return self.name.split()[-1]

    @property
    def relative_name(self) -> str:
        return f"{self.relative} {self.surname}"

    @property
    def account(self) -> dict[str, str]:
        return {"name": self.name, "phone": self.phone, "address": self.address,
                "email": self.email, "password": "demo-pass"}  # fmt: skip

    @property
    def travellers(self) -> list[dict[str, Any]]:
        return [
            {"id": "t1", "name": self.name, "age": self.age, "gender": self.gender, "berth": "Lower"},
            {"id": "t2", "name": self.relative_name, "age": self.relative_age,
             "gender": self.relative_gender, "berth": "Any"},
            {"id": "t3", "name": f"Child {self.surname}", "age": 9, "gender": "M", "berth": "Any"},
        ]  # fmt: skip


PEOPLE = [
    Person(
        "priya",
        "Priya Deshmukh",
        "9000000001",
        "priya.demo@example.test",
        "Flat 4B, Lotus Residency, Baner Road, Pune 411045",
        ("en", "hinglish"),  # her hi/mr voices live in separate files; others cover those
        "Arjun",
        36,
        "M",
    ),
    Person(
        "rohan",
        "Rohan Kulkarni",
        "9000000002",
        "rohan.demo@example.test",
        "12 Shivaji Nagar Lane, Kothrud, Pune 411038",
        ("en", "mr"),
        "Anjali",
        31,
        "F",
        33,
        "M",
    ),
    Person(
        "sunita",
        "Sunita Verma",
        "9000000003",
        "sunita.demo@example.test",
        "House 27, Gomti Vihar, Aliganj, Lucknow 226024",
        ("en", "hinglish", "hi"),
        "Manoj",
        38,
        "M",
        36,
    ),
    Person(
        "imran",
        "Imran Shaikh",
        "9000000004",
        "imran.demo@example.test",
        "Room 6, Crescent Chawl, Mahim, Mumbai 400016",
        ("en", "hinglish"),
        "Nazia",
        30,
        "F",
        32,
        "M",
    ),
    Person(
        "meera",
        "Meera Joshi",
        "9000000005",
        "meera.demo@example.test",
        "Plot 9, Dharampeth Extension, Nagpur 440010",
        ("en", "hinglish", "mr"),
        "Vikas",
        40,
        "M",
        38,
    ),
    Person(
        "arvind",
        "Arvind Rao",
        "9000000006",
        "arvind.demo@example.test",
        "Flat 301, Lake View Apartments, Madhapur, Hyderabad 500081",
        ("en", "hi"),
        "Lalitha",
        57,
        "F",
        41,
        "M",
    ),
]
BY_KEY = {p.key: p for p in PEOPLE}
# answers "which city are you travelling from" when the request does not say
HOME_CITY = {"priya": "Pune", "rohan": "Pune", "sunita": "Lucknow", "imran": "Mumbai",
             "meera": "Nagpur", "arvind": "Hyderabad"}  # fmt: skip


def write_personas(root: Path = Path("personas")) -> None:
    """Write ``personas/<key>.yaml`` for the five people besides Priya (whose files are original)."""
    sources = {
        "en": "priya.yaml",
        "hinglish": "priya.yaml",
        "hi": "priya-hi.yaml",
        "mr": "priya-mr.yaml",
    }
    voices: dict[str, Any] = {}
    for lang, fname in sources.items():
        voices[lang] = yaml.safe_load((root / fname).read_text(encoding="utf-8"))["voices"][lang]
    for p in PEOPLE[1:]:
        doc = {
            "name": p.name, "phone": p.phone, "email": p.email, "address": p.address,
            "style": "Polite, brief, practical.",
            "age": p.age, "gender": p.gender, "home_city": HOME_CITY[p.key],
            "voices": {lang: voices[lang] for lang in p.langs},
        }  # fmt: skip
        head = (f"# Fictional persona: invented phone and address. Speaks {', '.join(p.langs)}.\n"
                "# Hindi, Marathi and Hinglish texts are unreviewed drafts (reviewed: false).\n")  # fmt: skip
        (root / f"{p.key}.yaml").write_text(
            head + yaml.safe_dump(doc, sort_keys=False, allow_unicode=True, width=100),
            encoding="utf-8",
        )


if __name__ == "__main__":
    write_personas()
