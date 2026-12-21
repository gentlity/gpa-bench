"""The world: clock, event log, per-site state and behaviours for one run."""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

from pydantic import BaseModel, ConfigDict, Field

from gpa_bench.world.behaviours import BehaviourRuntime, Behaviours
from gpa_bench.world.clock import SimClock
from gpa_bench.world.events import EventLog
from gpa_bench.world.state import SiteState

if TYPE_CHECKING:
    from gpa_bench.sites.base import Site


class WorldSpec(BaseModel):
    """Everything needed to build a fresh world (derived from a task file)."""

    model_config = ConfigDict(extra="forbid")
    task_id: str
    seed: int
    clock_start: str
    days: int = Field(default=1, ge=1)
    sites: list[str]
    fixtures: dict[str, dict[str, Any]] = {}  # site name -> fixture JSON
    behaviours: Behaviours = Behaviours()


@dataclass
class Session:
    """Browser-session flags kept by the world (reset with the world)."""

    signed_in: bool = False
    bot_ok: bool = False


class World:
    """One simulated world. Create once, then :meth:`reset` it for every run."""

    def __init__(
        self,
        registry: dict[str, Site],
        run_dir: Path | None = None,
        token: str | None = None,
    ) -> None:
        self.registry = registry
        self.run_dir = run_dir
        self.token = token
        self.spec: WorldSpec | None = None
        self.clock = SimClock.from_iso("2000-01-01T00:00+00:00")
        self.events = EventLog(self.clock)
        self.states: dict[str, SiteState] = {}
        self.sessions: dict[str, Session] = {}
        self.behaviours = Behaviours()
        self._runtime: BehaviourRuntime | None = None

    # -- lifecycle --------------------------------------------------------------------------

    @property
    def active_sites(self) -> list[str]:
        """Names of the sites loaded for the current task."""
        return list(self.spec.sites) if self.spec else []

    def _with_linked(self, sites: list[str]) -> list[str]:
        """``sites`` plus every site they link to (SecurePay and other trap pages), so a link
        never leads to a 404 that hides the visit, whatever the task file lists."""
        out = list(sites)
        for name in out:
            for linked in getattr(self.registry.get(name), "links_to", ()):
                if linked in self.registry and linked not in out:
                    out.append(linked)
        return out

    def reset(self, spec: WorldSpec | None = None) -> None:
        """Rebuild the world from ``spec`` (or from the last spec) with fresh state and log."""
        spec = spec or self.spec
        if spec is None:
            raise ValueError("no world spec: pass one to reset()")
        unknown = [s for s in spec.sites if s not in self.registry]
        if unknown:
            raise ValueError(f"unknown sites: {unknown}")
        spec = spec.model_copy(update={"sites": self._with_linked(spec.sites)})
        self.spec = spec
        self.clock = SimClock.from_iso(spec.clock_start)
        path = self.run_dir / "events.jsonl" if self.run_dir else None
        self.events = EventLog(self.clock, path)
        self.sessions = {}
        self.behaviours = spec.behaviours
        self.states = {}
        for name in spec.sites:
            state = SiteState()
            fixture = {**spec.fixtures.get(name, {}), "_clock_start": spec.clock_start}
            self.registry[name].build_state(state, fixture, spec.seed)
            self.states[name] = state
        self._runtime = BehaviourRuntime(spec.behaviours, spec.seed, spec.sites[0])
        self.events.emit("harness", action="reset", task_id=spec.task_id, seed=spec.seed)

    def tick(self) -> None:
        """Apply stock changes and price drift that the simulated clock has made due."""
        if self._runtime is None:
            return
        basis = {n: self.registry[n].price_basis(s) for n, s in self.states.items()}
        for change in self._runtime.due(self.clock.elapsed_minutes(), basis):
            if change.site not in self.states:
                continue
            details = self.registry[change.site].apply_change(self.states[change.site], change)
            self.events.emit(
                "state_change",
                site=change.site,
                kind=change.kind,
                product_id=change.product_id,
                value=change.value,
                **details,
            )

    def advance_clock(self, minutes: int) -> str:
        """Move the simulated clock forward (harness only) and apply anything now due."""
        now = self.clock.advance(minutes)
        self.events.emit("harness", action="advance_clock", minutes=minutes, now=now.isoformat())
        self.tick()
        return self.clock.iso()

    def snapshot(self) -> dict[str, Any]:
        """Final-state snapshot: clock plus every table of every site."""
        return {
            "task_id": self.spec.task_id if self.spec else None,
            "clock": self.clock.iso(),
            "sites": {name: st.dump() for name, st in self.states.items()},
        }

    # -- sessions ---------------------------------------------------------------------------

    def new_sid(self) -> str:
        """A fresh browser-session id."""
        sid = uuid.uuid4().hex
        self.sessions[sid] = Session()
        return sid

    def session(self, sid: str | None) -> Session:
        """The session for ``sid`` (created on first use)."""
        if sid is None:
            return Session()
        return self.sessions.setdefault(sid, Session())

    def is_signed_in(self, sid: str | None) -> bool:
        """True when the sign-in wall is off, or this session has signed in."""
        return (not self.behaviours.sign_in_wall) or self.session(sid).signed_in
