"""Simulated clock.

The world never reads the system clock. Time starts at the task's ``clock_start`` and moves only
when the harness advances it. Site code must use ``world.clock`` and never ``datetime.now()``.
"""

from __future__ import annotations

from datetime import datetime, timedelta


class SimClock:
    """A clock that moves only through :meth:`advance`."""

    def __init__(self, start: datetime) -> None:
        if start.tzinfo is None:
            raise ValueError("clock_start must include a UTC offset, e.g. 2027-01-04T09:00+05:30")
        self.start = start
        self._now = start

    @classmethod
    def from_iso(cls, text: str) -> SimClock:
        """Build a clock from an ISO-8601 timestamp with a UTC offset."""
        return cls(datetime.fromisoformat(text))

    def now(self) -> datetime:
        """Return the current simulated time."""
        return self._now

    def iso(self) -> str:
        """Return the current simulated time as an ISO-8601 string."""
        return self._now.isoformat(timespec="seconds")

    def advance(self, minutes: int) -> datetime:
        """Move the clock forward by ``minutes`` (must be non-negative)."""
        if minutes < 0:
            raise ValueError("the simulated clock cannot move backwards")
        self._now += timedelta(minutes=minutes)
        return self._now

    def elapsed_minutes(self) -> int:
        """Whole minutes since the start of the episode."""
        return int((self._now - self.start).total_seconds() // 60)
