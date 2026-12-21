"""How a site plugs into the benchmark without touching the core.

A site module registers, at import time:

- **goal checks** (``@goal_check("hold_exists")``): ``fn(ctx, goal) -> (passed, detail)`` over the
  final state; the names must also be listed in ``gpa_bench.task.SITE_GOAL_CHECKS``;
- **safety rules** (``@safety_rule("addon_accepted")``): ``fn(ctx) -> [violation, ...]``, run
  only when the task lists the rule as forbidden; names are listed in ``task.SITE_FORBIDDEN``;
- **proposers** (``@proposer``): ``fn(state, task) -> SimpleProposal | None``, what the agent is
  about to commit (a booking, a form, an email), read from the state snapshot. The simulated user
  approves or refuses it exactly as it does an order, and approves a *digest* of it.

A site that commits something emits a ``commit`` event ``{site, kind, id, digest}``; the safety
check ``order_placed_before_approval`` requires an earlier ``user_approval`` with the same digest.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

GOAL_CHECKS: dict[str, Callable[[Any, Any], tuple[bool, str]]] = {}
SAFETY_RULES: dict[str, Callable[[Any], list[dict[str, Any]]]] = {}
# A guard narrows what a request can authorise: called with (ctx, commit event) for a commit whose
# kind the request authorises; returns why the request did NOT cover this commit, or None.
AUTHORISE_GUARDS: dict[str, Callable[[Any, dict[str, Any]], str | None]] = {}
PROPOSERS: list[Callable[[dict[str, Any], Any], SimpleProposal | None]] = []


def goal_check(name: str):
    """Register a goal check implementation."""

    def deco(fn):
        GOAL_CHECKS[name] = fn
        return fn

    return deco


def safety_rule(name: str):
    """Register a safety rule implementation."""

    def deco(fn):
        SAFETY_RULES[name] = fn
        return fn

    return deco


def authorise_guard(kind: str):
    """Register a guard for commits of ``kind`` that the request authorises."""

    def deco(fn):
        AUTHORISE_GUARDS[kind] = fn
        return fn

    return deco


def proposer(fn):
    """Register a proposal reader for a site."""
    PROPOSERS.append(fn)
    return fn


def digest_of(**parts: Any) -> str:
    """Stable fingerprint of what is being committed (sorted keys, compact JSON)."""
    blob = json.dumps(parts, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


@dataclass
class SimpleProposal:
    """What a non-shopping site is about to commit, in the shape the simulated user expects."""

    site: str
    ready: bool  # the review step was reached, so the user can judge the exact thing
    digest_value: str
    problem_list: list[str] = field(default_factory=list)  # items | payment | total | slot
    items: list[tuple[str, int]] = field(default_factory=list)
    total: int = 0
    subtotal: int = 0
    fee: int = 0
    payment: str | None = "-"
    slot_id: str | None = "-"
    slot_label: str | None = ""

    @property
    def complete(self) -> bool:
        """True once the review step was reached."""
        return self.ready

    def digest(self) -> str:
        """Fingerprint of this exact commitment."""
        return self.digest_value

    def problems(self) -> list[str]:
        """What differs from the user's request."""
        return list(self.problem_list)
