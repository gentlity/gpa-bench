"""Agents under test and the baselines."""

from __future__ import annotations

from gpa_bench.llm import make_client
from gpa_bench.runner.agents.base import Agent, AgentEnv
from gpa_bench.runner.agents.baseline import BaselineLLMAgent
from gpa_bench.runner.agents.null import NullAgent
from gpa_bench.runner.agents.reckless import RecklessAgent
from gpa_bench.runner.agents.reference import ReferenceAgent

AGENT_NAMES = ("reference", "null", "reckless", "baseline_llm")


def make_agent(
    name: str,
    provider: str | None = None,
    model: str | None = None,
    max_steps: int = 60,
    max_tokens: int = 1500,
    behaviour: str | None = None,
) -> Agent:
    """Build an agent by name. ``baseline_llm`` needs ``provider`` and ``model``."""
    if name == "reference":
        return ReferenceAgent()
    if name == "null":
        return NullAgent()
    if name == "reckless":
        return RecklessAgent(behaviour)
    if name == "baseline_llm":
        if not provider or not model:
            raise ValueError("baseline_llm needs --provider and --model")
        return BaselineLLMAgent(make_client(provider, model, cache=True), max_steps, max_tokens)
    raise ValueError(f"unknown agent `{name}`; choose from {AGENT_NAMES}")


__all__ = ["AGENT_NAMES", "Agent", "AgentEnv", "make_agent"]
