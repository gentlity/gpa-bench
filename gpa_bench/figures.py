"""Published figures, computed from raw counts and rounded once, at display.

Two rules live here so that every script and every report uses the same ones.

**Rounding.** A percentage is shown from its numerator and denominator (or from the exact fraction a
mean of such fractions gives), rounded half up exactly once. Nothing is rounded before that: 82/110 is
74.545...%, shown as 74.5%, never 74.55% -> 74.6%.

**pass^k.** For one task with ``n`` valid runs of which ``c`` passed, the unbiased estimate that ``k``
runs drawn from them would all pass is ``C(c, k) / C(n, k)``. A task with fewer than ``k`` valid runs
(a run was not run, or was excluded and not counted) is **left out of both the numerator and the
denominator**; it is reported as incomplete next to the figure. pass^k is the sum of those per-task
estimates (the numerator) over the number of tasks that have at least ``k`` valid runs (the denominator).
When every task has exactly ``k`` valid runs, this is "tasks whose runs all passed, out of tasks".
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
class PassK:
    """pass^k of a set of runs, with its numerator and denominator."""

    k: int
    numerator: Fraction  # sum over scored tasks of C(passes, k) / C(valid, k)
    denominator: int  # tasks with at least k valid runs
    tasks: int  # tasks with at least one run
    incomplete: int  # tasks with fewer than k valid runs (left out)
    all_pass_among_incomplete: (
        int  # of those, tasks whose valid runs all passed (the old rule counted them)
    )

    @property
    def value(self) -> Fraction | None:
        return self.numerator / self.denominator if self.denominator else None

    def show(self, digits: int = 1) -> str:
        return pct(self.numerator, self.denominator, digits)

    def counts(self) -> str:
        """``numerator/denominator`` (an integer numerator when every scored task has exactly k runs)."""
        n = self.numerator
        top = str(n.numerator) if n.denominator == 1 else f"{float(n):.2f}"
        return f"{top}/{self.denominator}"

    def lenient_value(self) -> Fraction | None:
        """The earlier rule: every task with a valid run counts, an incomplete task passes if its valid
        runs all passed. Kept only to say how much the rule matters; it is not a published figure."""
        den = self.denominator + self.incomplete
        return (self.numerator + self.all_pass_among_incomplete) / den if den else None


def pass_k(valid_by_task: dict[str, list[bool]], k: int = 4) -> PassK:
    """pass^k from ``{task: [passed, ...]}`` of valid runs (see the module doc for the rule)."""
    num, den, incomplete, lenient = Fraction(0), 0, 0, 0
    for runs in valid_by_task.values():
        if not runs:
            continue
        if len(runs) >= k:
            num += Fraction(comb(sum(runs), k), comb(len(runs), k))
            den += 1
        else:
            incomplete += 1
            lenient += all(runs)
    return PassK(k, num, den, len([v for v in valid_by_task.values() if v]), incomplete, lenient)


def valid_by_task(runs: list[dict[str, Any]], is_valid) -> dict[str, list[bool]]:
    """Group the pass flags of valid, actually-run runs by task."""
    out: dict[str, list[bool]] = defaultdict(list)
    for r in runs:
        if not r.get("not_run") and is_valid(r):
            out[r["task_id"]].append(bool(r["passed"]))
    return out
