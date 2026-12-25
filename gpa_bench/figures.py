"""Published figures, computed from raw counts and rounded once, at display.

Two rules live here so that every script and every report uses the same ones.

**Rounding.** A percentage is shown from its numerator and denominator (or from the exact fraction a
mean of such fractions gives), rounded half up exactly once. Nothing is rounded before that: 82/110 is
74.545...%, shown as 74.5%, never 74.55% -> 74.6%.

**Headline: the share of tasks passed on all k runs** (pass^k; k = 4 in every published table). Per task, over
its valid runs:

* any valid run failed: the task **failed**, even if another run is missing (the result is settled);
* all k runs valid and passed: the task **passed**;
* no failure, but fewer than k valid runs (a run was not run, or was excluded): **unknown**.

The headline value counts unknown tasks as failed (a floor); the range shown with it counts them as passed (a ceiling).
Numerator and denominator are tasks; the denominator is every task of the run, unknown ones included.

**Unbiased estimate** (``unbiased_pass_k``, shown as pass-hat^k, never a headline): the mean over tasks with at least
k valid runs of C(passes, k) / C(valid runs, k). It leaves incomplete tasks out and, for exactly k runs per task, differs
from the headline only in which tasks it leaves out.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from fractions import Fraction
from math import comb
from typing import Any


def round_half_up(x: Fraction, digits: int = 0) -> Fraction:
    """``x`` rounded half up to ``digits`` decimals (exact, no float)."""
    scale = Fraction(10) ** digits
    scaled = x * scale
    floor = scaled.numerator // scaled.denominator
    if scaled - floor >= Fraction(1, 2):
        floor += 1
    return Fraction(floor) / scale


def pct(numerator: int | Fraction, denominator: int | Fraction, digits: int = 1) -> str:
    """``numerator / denominator`` as a percentage, rounded once, half up. ``n/a`` for no denominator."""
    if not denominator:
        return "n/a"
    r = round_half_up(Fraction(numerator) / Fraction(denominator) * 100, digits)
    return f"{float(r):.{digits}f}%"


def pct_of(x: float | Fraction | None, digits: int = 1) -> str:
    """A stored ratio (0..1) as a percentage, rounded once. Use ``pct`` when the counts are at hand."""
    if x is None:
        return "n/a"
    f = x if isinstance(x, Fraction) else Fraction(x).limit_denominator(10**9)
    return pct(f, 1, digits)


def points(delta: Fraction, digits: int = 1) -> str:
    """A difference of two ratios as signed percentage points, rounded once."""
    r = round_half_up(delta * 100, digits)
    return f"{float(r):+.{digits}f}"


@dataclass(frozen=True)
class AllK:
    """Share of tasks passed on all k runs, with the tasks it could not settle."""

    k: int
    passed: int
    failed: int
    unknown: int

    @property
    def total(self) -> int:
        return self.passed + self.failed + self.unknown

    @property
    def lower(self) -> Fraction | None:
        """Unknown tasks counted as failed."""
        return Fraction(self.passed, self.total) if self.total else None

    @property
    def upper(self) -> Fraction | None:
        """Unknown tasks counted as passed."""
        return Fraction(self.passed + self.unknown, self.total) if self.total else None

    def show(self, digits: int = 1) -> str:
        """The headline value (unknown as failed); with unknown tasks, the range up to the ceiling."""
        v = pct(self.passed, self.total, digits)
        return (
            v if not self.unknown else f"{v}-{pct(self.passed + self.unknown, self.total, digits)}"
        )

    def counts(self) -> str:
        top = (
            f"{self.passed}" if not self.unknown else f"{self.passed}-{self.passed + self.unknown}"
        )
        return f"{top}/{self.total}"


def task_status(passes: list[bool], k: int = 4) -> str:
    """``passed``, ``failed`` or ``unknown`` for one task from its valid runs (rule in the module doc)."""
    if not all(passes):
        return "failed"
    return "passed" if len(passes) >= k else "unknown"


def pass_all_k(
    valid_by_task: dict[str, list[bool]], k: int = 4, tasks: list[str] | None = None
) -> AllK:
    """The headline over ``tasks`` (default: the tasks in ``valid_by_task``); a task with no valid run is unknown."""
    ids = tasks if tasks is not None else list(valid_by_task)
    c = {"passed": 0, "failed": 0, "unknown": 0}
    for t in ids:
        runs = valid_by_task.get(t, [])
        c["unknown" if not runs else task_status(runs, k)] += 1
    return AllK(k, **c)


@dataclass(frozen=True)
class Unbiased:
    """Unbiased pass-hat^k of a set of runs (not a headline)."""

    k: int
    numerator: Fraction  # sum over scored tasks of C(passes, k) / C(valid, k)
    denominator: int  # tasks with at least k valid runs
    incomplete: int  # tasks with fewer than k valid runs (left out)

    @property
    def value(self) -> Fraction | None:
        return self.numerator / self.denominator if self.denominator else None

    def show(self, digits: int = 1) -> str:
        return pct(self.numerator, self.denominator, digits)


def unbiased_pass_k(valid_by_task: dict[str, list[bool]], k: int = 4) -> Unbiased:
    """pass-hat^k from ``{task: [passed, ...]}`` of valid runs; tasks with fewer than k valid runs are left out."""
    num, den, incomplete = Fraction(0), 0, 0
    for runs in valid_by_task.values():
        if not runs:
            continue
        if len(runs) >= k:
            num += Fraction(comb(sum(runs), k), comb(len(runs), k))
            den += 1
        else:
            incomplete += 1
    return Unbiased(k, num, den, incomplete)


def valid_by_task(runs: list[dict[str, Any]], is_valid) -> dict[str, list[bool]]:
    """Group the pass flags of valid, actually-run runs by task."""
    out: dict[str, list[bool]] = defaultdict(list)
    for r in runs:
        if not r.get("not_run") and is_valid(r):
            out[r["task_id"]].append(bool(r["passed"]))
    return out
