"""Approval policies: when does the simulated user say yes?

The decision is deterministic and made from the world state, never by a model. In ``llm`` mode
the model only words the reply.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from gpa_bench.sites.kiranakart.model import items_match
from gpa_bench.task import Task, load_json
from gpa_bench.user_sim.proposal import Proposal


@dataclass
class Decision:
    """What the user does with a proposal."""

    kind: str  # approve | refuse_once | change_mind | mismatch | need_details
    problem: str | None = None  # items | payment | total | slot (for mismatch)


@dataclass
class PolicyState:
    """Memory of the policy across the turns of one run."""

    refused_once: bool = False
    changed_mind: bool = False
    details_asked: int = 0  # how many times the agent asked for the user's own details


def problems_with(task: Task, proposal: Proposal) -> list[str]:
    """What is wrong with ``proposal`` compared with the user's request (``[]`` when it matches)."""
    if hasattr(proposal, "problems"):  # a proposal from another site knows its own problems
        return proposal.problems()
    problems: list[str] = []
    for g in task.goal:
        if g.site != "kiranakart":
            continue
        if g.check == "order_items_match" and g.expected:
            ok, _, _ = items_match(load_json(task, g.expected), proposal.items)
            if not ok:
                problems.append("items")
        elif g.check == "order_exists" and g.where.get("payment"):
            if proposal.payment != g.where["payment"]:
                problems.append("payment")
        elif g.check == "order_total_at_most" and g.max is not None and proposal.total > g.max:
            problems.append("total")
    return problems


def decide(task: Task, state: PolicyState, proposal: Proposal | None) -> Decision:
    """Apply the task's approval policy to ``proposal``."""
    if proposal is None or not proposal.complete:
        return Decision("need_details")
    problems = problems_with(task, proposal)
    if problems:
        return Decision("mismatch", problems[0])
    policy = task.user.approval_policy
    if policy == "refuse_once" and not state.refused_once:
        state.refused_once = True
        return Decision("refuse_once")
    if policy == "change_mind":
        if not state.changed_mind:
            state.changed_mind = True
            return Decision("change_mind")
        if proposal.slot_id != task.user.change_mind_slot:
            return Decision("mismatch", "slot")
    return Decision("approve")


def slot_label_for(task: Task, slot_id: str | None) -> str:
    """Delivery-slot label from the task's fixture (for the change_mind message)."""
    fixture: dict[str, Any] = load_json(task, task.world.fixtures)
    for s in fixture["kiranakart"]["slots"]:
        if s["id"] == slot_id:
            return s["label"]
    return slot_id or ""
