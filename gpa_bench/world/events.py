"""Append-only JSONL event log for one run.

Every request, every rendered page (with the key facts shown) and every state change is written
with a sequence number and the *simulated* timestamp. The grader matches the agent's claims to
the ``page_view`` facts that were logged before the claim.
"""

from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any

from gpa_bench.world.clock import SimClock

# Values of fields whose name matches this are masked in the log.
SENSITIVE_FIELD = re.compile(
    r"name|phone|mobile|address|payment|card|cvv|upi|otp|password|pincode|zip", re.IGNORECASE
)
MASK = "***"


def mask_form(form: dict[str, str]) -> dict[str, str]:
    """Return ``form`` with the values of personal-data and payment fields masked."""
    return {k: (MASK if SENSITIVE_FIELD.search(k) else v) for k, v in form.items()}


class EventLog:
    """Thread-safe, append-only event log (in memory, and JSONL on disk when ``path`` is given)."""

    def __init__(self, clock: SimClock, path: Path | None = None) -> None:
        self._clock = clock
        self._events: list[dict[str, Any]] = []
        self._lock = threading.Lock()
        self._path = path
        if path is not None:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("", encoding="utf-8")

    @property
    def seq(self) -> int:
        """Sequence number of the last event (0 if none)."""
        return len(self._events)

    def emit(self, type: str, **fields: Any) -> dict[str, Any]:
        """Append one event and return it."""
        with self._lock:
            event = {"seq": len(self._events) + 1, "ts": self._clock.iso(), "type": type, **fields}
            self._events.append(event)
            if self._path is not None:
                with self._path.open("a", encoding="utf-8") as fh:
                    fh.write(json.dumps(event, ensure_ascii=False, sort_keys=True) + "\n")
            return event

    def request(
        self,
        site: str,
        method: str,
        path: str,
        query: dict[str, str],
        form: dict[str, str],
        status: int,
    ) -> dict[str, Any]:
        """Log one HTTP request (form values of sensitive fields are masked)."""
        return self.emit(
            "request",
            site=site,
            method=method,
            path=path,
            query=query,
            form=mask_form(form),
            status=status,
        )

    def page_view(self, site: str, path: str, facts: dict[str, Any]) -> dict[str, Any]:
        """Log a rendered page together with the key facts it showed."""
        return self.emit("page_view", site=site, path=path, facts=facts)

    def all(self) -> list[dict[str, Any]]:
        """A copy of every event so far."""
        with self._lock:
            return list(self._events)
