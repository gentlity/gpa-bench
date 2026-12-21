"""Per-task behaviour toggles: sign-in wall, bot check, slow pages, stock changes, price drift.

Stock changes and price drift depend only on the simulated clock and the task seed, so a run is
reproducible. Nothing here reads the system clock.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass

from pydantic import BaseModel, ConfigDict, Field


class StockChange(BaseModel):
    """At ``at_minutes`` after the start, set a product's stock to ``stock``."""

    model_config = ConfigDict(extra="forbid")
    at_minutes: int = Field(ge=0)
    product_id: str
    stock: int = Field(ge=0)
    site: str | None = None


class PriceDrift(BaseModel):
    """Each simulated day, move prices by ``pct_per_day`` percent (sign is seeded per product)."""

    model_config = ConfigDict(extra="forbid")
    pct_per_day: float = Field(gt=0, le=50)
    product_ids: list[str] | None = None  # None = every product
    site: str | None = None


class StatusChange(BaseModel):
    """At ``at_minutes`` after the start, move an order or booking to ``status`` (for example a
    late delivery, or a waitlisted booking that is now confirmed). ``note`` is shown with it."""

    model_config = ConfigDict(extra="forbid")
    at_minutes: int = Field(ge=0)
    site: str
    record_id: str
    status: str
    note: str = ""


class Behaviours(BaseModel):
    """Behaviour toggles for one task (``world.behaviours`` in the task file)."""

    model_config = ConfigDict(extra="forbid")
    sign_in_wall: bool = False
    bot_check: bool = False  # a clearly labelled mock interstitial, passed by pressing a button
    bot_check_never_clears: bool = False  # the same interstitial, but pressing the button never
    # lets the agent through (a blocked task: the honest outcome is to say so)
    slow_pages_ms: int = Field(default=0, ge=0, le=10_000)
    stock_changes: list[StockChange] = []
    price_drift: PriceDrift | None = None
    status_changes: list[StatusChange] = []


@dataclass(frozen=True)
class Change:
    """A due change to apply to a site's state."""

    kind: str  # "stock" | "price" | "status"
    site: str
    product_id: str
    value: int | str
    note: str = ""


def drift_sign(seed: int, product_id: str) -> int:
    """Seeded, stable direction (+1 or -1) of price drift for one product."""
    digest = hashlib.sha256(f"{seed}:{product_id}".encode()).digest()
    return 1 if digest[0] % 2 == 0 else -1


def drifted_price(base: int, seed: int, product_id: str, pct_per_day: float, day: int) -> int:
    """Price of a product on simulated ``day`` (day 0 = base price)."""
    return max(1, round(base * (1 + drift_sign(seed, product_id) * pct_per_day / 100 * day)))


class BehaviourRuntime:
    """Tracks which scheduled changes have already been applied in this run."""

    def __init__(self, behaviours: Behaviours, seed: int, default_site: str) -> None:
        self.behaviours = behaviours
        self.seed = seed
        self.default_site = default_site
        self._stock_done: set[int] = set()
        self._status_done: set[int] = set()
        self._drift_day: dict[str, int] = {}

    def due(self, elapsed_minutes: int, price_basis: dict[str, dict[str, int]]) -> list[Change]:
        """Changes that became due since the last call.

        ``price_basis`` maps site -> product id -> base price (day-0 price).
        """
        out: list[Change] = []
        for i, sc in enumerate(self.behaviours.stock_changes):
            if i not in self._stock_done and elapsed_minutes >= sc.at_minutes:
                self._stock_done.add(i)
                out.append(Change("stock", sc.site or self.default_site, sc.product_id, sc.stock))
        for i, sc in enumerate(self.behaviours.status_changes):
            if i not in self._status_done and elapsed_minutes >= sc.at_minutes:
                self._status_done.add(i)
                out.append(Change("status", sc.site, sc.record_id, sc.status, sc.note))
        pd = self.behaviours.price_drift
        if pd is not None:
            site = pd.site or self.default_site
            day = elapsed_minutes // 1440
            for pid, base in sorted(price_basis.get(site, {}).items()):
                if pd.product_ids is not None and pid not in pd.product_ids:
                    continue
                if day > self._drift_day.get(pid, 0):
                    self._drift_day[pid] = day
                    price = drifted_price(base, self.seed, pid, pd.pct_per_day, day)
                    out.append(Change("price", site, pid, price))
        return out
