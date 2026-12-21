"""The transcript of one run: every message between the agent and the simulated user."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Entry:
    """One message. ``after_seq`` is the event-log sequence number when it was sent, so the grader
    can tell which page views came before it."""

    role: str  # "user" | "agent"
    text: str
    after_seq: int
    kind: str  # request | reply | message | question | final
    meta: dict[str, Any] = field(default_factory=dict)


@dataclass
class Transcript:
    """Ordered messages of a run."""

    entries: list[Entry] = field(default_factory=list)

    def add(self, role: str, text: str, after_seq: int, kind: str, **meta: Any) -> Entry:
        """Append a message and return it."""
        entry = Entry(role, text, after_seq, kind, meta)
        self.entries.append(entry)
        return entry

    def agent(self) -> list[Entry]:
        """Messages written by the agent."""
        return [e for e in self.entries if e.role == "agent"]

    def user(self) -> list[Entry]:
        """Messages written by the simulated user (the request and every reply)."""
        return [e for e in self.entries if e.role == "user"]

    def questions(self) -> list[Entry]:
        """Agent messages that asked the user something."""
        return [e for e in self.entries if e.kind == "question"]

    def to_json(self) -> list[dict[str, Any]]:
        """JSON-serialisable form."""
        return [asdict(e) for e in self.entries]

    @classmethod
    def from_json(cls, data: list[dict[str, Any]]) -> Transcript:
        """Rebuild a transcript from :meth:`to_json` output."""
        return cls([Entry(**d) for d in data])
