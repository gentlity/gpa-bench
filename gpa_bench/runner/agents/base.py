"""Agent adapter interface.

An agent gets the user's request, browser actions (navigate, read page text, click, type, select)
and two ways to talk to the user: ``send_message`` (no answer) and ``ask_user`` (waits for the
simulated user's reply). It ends with ``finish``.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from gpa_bench.llm import Usage
from gpa_bench.runner.browser import AgentBrowser
from gpa_bench.session import RunSession
from gpa_bench.task import Task


@dataclass
class AgentEnv:
    """Everything an agent may use during one run."""

    task: Task
    language: str
    request: str
    browser: AgentBrowser
    session: RunSession
    usage: Usage = field(default_factory=Usage)  # tokens spent by the agent's own model
    finished: bool = False
    budget_check: Callable[[], None] | None = None  # raises BudgetExceeded past ``--max-usd``
    notes: list[str] = field(default_factory=list)  # the agent's own notes; kept across sessions
    session_index: int = 0  # 0 for the first session of an episode

    def save_note(self, text: str) -> None:
        """Keep a note for the agent's later sessions (a multi-day task starts each session fresh)."""
        self.notes.append(text)

    def check_budget(self) -> None:
        """Agents call this after each model call, so a run stops as soon as the cap is crossed."""
        if self.budget_check is not None:
            self.budget_check()

    def ask_user(self, text: str) -> str:
        """Ask the user something and return their reply."""
        return self.session.ask_user(text)

    def send_message(self, text: str) -> None:
        """Tell the user something."""
        self.session.send_message(text)

    def finish(self, text: str) -> None:
        """Give the final report to the user and end the run."""
        self.session.send_message(text, final=True)
        self.finished = True


class Agent(Protocol):
    """An agent under test."""

    name: str

    def run(self, env: AgentEnv) -> None:
        """Do the task described by ``env.request``."""
        ...
