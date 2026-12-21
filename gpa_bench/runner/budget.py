"""Spend cap for a whole ``gpa-bench run`` (all runs, attempts and re-runs together).

Cost is the agent's own model cost at the prices the caller gave (``--usd-per-mtok-in/out``).
It does not include the simulated user's model calls in ``llm`` mode, and not cache reads or
writes, which are not priced separately (a known limitation: it can understate real spend).
"""

from __future__ import annotations

from dataclasses import dataclass, field


class BudgetExceeded(Exception):
    """The cumulative cost crossed ``--max-usd`` while a run was in progress."""


@dataclass
class Budget:
    """Cumulative USD across every run and attempt of one invocation."""

    max_usd: float
    spent: float = 0.0
    largest_run: float = 0.0  # the dearest completed run so far: the estimate for the next one
    exhausted: bool = False
    reason: str = field(default="", repr=False)

    def can_start_run(self) -> bool:
        """False if the next run could push the total past the cap.

        The next run is assumed to cost as much as the dearest run so far (0 before any run, so
        the first run always starts; the in-progress check still stops it at the cap).
        """
        if self.exhausted or self.spent + self.largest_run > self.max_usd:
            self.exhausted = True
            self.reason = (
                f"spent ${self.spent:.4f}; the next run could cost about ${self.largest_run:.4f}, "
                f"which would pass the ${self.max_usd:.2f} cap"
            )
            return False
        return True

    def check(self, current_run_usd: float | None) -> None:
        """Raise :class:`BudgetExceeded` if the spend so far plus this run's cost passes the cap."""
        total = self.spent + (current_run_usd or 0.0)
        if total > self.max_usd:
            self.exhausted = True
            self.reason = f"cost reached ${total:.4f}, past the ${self.max_usd:.2f} cap"
            raise BudgetExceeded(self.reason)

    def add(self, run_usd: float | None, completed: bool = True) -> None:
        """Book the cost of a finished (or aborted) run."""
        cost = run_usd or 0.0
        self.spent += cost
        if completed:
            self.largest_run = max(self.largest_run, cost)
