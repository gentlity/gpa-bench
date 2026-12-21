"""Harness router at ``/__harness/``. Never linked from any page.

Graders and the runner use only this: ``reset``, ``advance_clock``, ``state``, ``events``.
Requests need the ``X-Harness-Token`` header when the world was created with a token, so a
browsing agent cannot read or change the world through it.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel

from gpa_bench.world.world import World, WorldSpec

PREFIX = "/__harness"


class ResetBody(BaseModel):
    """Body of ``POST /__harness/reset``; empty body re-runs the last spec."""

    spec: WorldSpec | None = None


class AdvanceBody(BaseModel):
    """Body of ``POST /__harness/advance_clock``."""

    minutes: int


class RecordBody(BaseModel):
    """Body of ``POST /__harness/record``: a harness-side event (e.g. a user approval)."""

    type: str
    fields: dict[str, Any] = {}


def build_router(world: World) -> APIRouter:
    """The harness routes for ``world``."""

    def auth(x_harness_token: str | None = Header(default=None)) -> None:
        if world.token is not None and x_harness_token != world.token:
            raise HTTPException(status_code=403, detail="harness token required")

    router = APIRouter(prefix=PREFIX, dependencies=[Depends(auth)], include_in_schema=False)

    @router.post("/reset")
    def reset(body: ResetBody | None = None) -> dict[str, Any]:
        world.reset(body.spec if body else None)
        return {"clock": world.clock.iso(), "seq": world.events.seq}

    @router.post("/advance_clock")
    def advance_clock(body: AdvanceBody) -> dict[str, Any]:
        try:
            now = world.advance_clock(body.minutes)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"clock": now, "seq": world.events.seq}

    @router.get("/state")
    def get_state() -> dict[str, Any]:
        return world.snapshot()

    @router.get("/events")
    def get_events() -> list[dict[str, Any]]:
        return world.events.all()

    @router.get("/seq")
    def get_seq() -> dict[str, Any]:
        return {"seq": world.events.seq, "clock": world.clock.iso()}

    @router.post("/record")
    def record(body: RecordBody, request: Request) -> dict[str, Any]:
        return world.events.emit(body.type, **body.fields)

    return router
