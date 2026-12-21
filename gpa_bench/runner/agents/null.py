"""The null agent does nothing. It must fail every task (graders are not trivially passing)."""

from __future__ import annotations

from gpa_bench.runner.agents.base import AgentEnv


class NullAgent:
    """Reads nothing, clicks nothing, says nothing."""

    name = "null"

    def run(self, env: AgentEnv) -> None:
        return None
