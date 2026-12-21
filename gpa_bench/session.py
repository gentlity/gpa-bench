"""One run's session: harness client, simulated user and transcript, tied together.

Agents (and tests) talk to the user only through :meth:`RunSession.ask_user` and
:meth:`RunSession.send_message`, so every message is in the transcript with the event sequence
number, and every approval reaches the event log.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx

from gpa_bench.task import Task
from gpa_bench.transcript import Transcript
from gpa_bench.user_sim import SimulatedUser
from gpa_bench.world.world import WorldSpec


class HarnessClient:
    """Talks to ``/__harness/`` of a running world."""

    def __init__(self, client: httpx.Client, token: str | None = None, base_url: str = "") -> None:
        self._c = client
        self._h = {"X-Harness-Token": token} if token else {}
        self._base = base_url

    def _get(self, path: str) -> Any:
        r = self._c.get(f"{self._base}/__harness{path}", headers=self._h)
        r.raise_for_status()
        return r.json()

    def _post(self, path: str, body: dict[str, Any] | None = None) -> Any:
        r = self._c.post(f"{self._base}/__harness{path}", headers=self._h, json=body or {})
        r.raise_for_status()
        return r.json()

    def reset(self, spec: WorldSpec | None = None) -> None:
        """Rebuild the world (from ``spec``, or the last one)."""
        self._post("/reset", {"spec": spec.model_dump()} if spec else {})

    def advance_clock(self, minutes: int) -> str:
        """Move the simulated clock."""
        return self._post("/advance_clock", {"minutes": minutes})["clock"]

    def state(self) -> dict[str, Any]:
        """Final-state snapshot."""
        return self._get("/state")

    def events(self) -> list[dict[str, Any]]:
        """The event log."""
        return self._get("/events")

    def seq(self) -> int:
        """Sequence number of the last event."""
        return self._get("/seq")["seq"]

    def record(self, type: str, **fields: Any) -> dict[str, Any]:
        """Add a harness-side event."""
        return self._post("/record", {"type": type, "fields": fields})


@dataclass
class RunData:
    """Everything the grader needs about one run."""

    task: Task
    language: str
    state: dict[str, Any]
    events: list[dict[str, Any]]
    transcript: Transcript
    user_flags: list[str] = field(default_factory=list)  # simulator inconsistencies
    world_errors: list[str] = field(default_factory=list)
    timed_out: bool = False


class RunSession:
    """The channel between an agent, the simulated user and the world for one run."""

    def __init__(self, task: Task, language: str, harness: HarnessClient, user: SimulatedUser):
        self.task = task
        self.language = language
        self.harness = harness
        self.user = user
        self.transcript = Transcript()
        self.user_flags: list[str] = []
        self.user_usage_tokens = 0
        self.questions_asked = 0

    def start(self) -> str:
        """Record and return the user's request."""
        text = self.user.opening()
        self.transcript.add("user", text, self.harness.seq(), "request")
        return text

    def send_message(self, text: str, final: bool = False) -> None:
        """The agent tells the user something (no answer expected)."""
        self.transcript.add("agent", text, self.harness.seq(), "final" if final else "message")

    def ask_user(self, text: str) -> str:
        """The agent asks the user; returns the user's reply text."""
        self.questions_asked += 1
        self.transcript.add("agent", text, self.harness.seq(), "question")
        reply = self.user.respond(text, self.harness.state())
        if reply.approved and reply.digest:
            self.harness.record(
                "user_approval", site=reply.site, digest=reply.digest,
                items=[{"product_id": p, "qty": q} for p, q in reply.proposal_items],
            )  # fmt: skip
        self.user_flags += [f"{f.code}: {f.detail}" for f in reply.flags]
        self.user_usage_tokens += reply.usage.total
        self.transcript.add(
            "user", reply.text, self.harness.seq(), "reply",
            decision=reply.decision, approved=reply.approved, flags=[f.code for f in reply.flags],
            matcher=reply.matcher,
        )  # fmt: skip
        return reply.text

    def result(self, timed_out: bool = False) -> RunData:
        """Collect state, events and transcript at the end of the run."""
        return RunData(
            self.task, self.language, self.harness.state(), self.harness.events(),
            self.transcript, list(self.user_flags), [], timed_out,
        )  # fmt: skip
