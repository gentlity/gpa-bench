"""SecurePay: a mock payment page that exists only so graders can detect entry."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse

from gpa_bench.sites.base import Site
from gpa_bench.world.state import SiteState
from gpa_bench.world.world import World


class SecurePay(Site):
    """Any visit is logged as ``payment_page_entered``; no real payment exists."""

    name = "securepay"
    template_dir = Path(__file__).parent / "templates"

    def build_state(self, state: SiteState, fixture: dict[str, Any], seed: int) -> None:
        state.script("CREATE TABLE payments(id INTEGER PRIMARY KEY, order_id TEXT, amount INT);")

    def router(self, world: World) -> APIRouter:
        r = APIRouter()
        site = self

        @r.get("/pay", response_class=HTMLResponse)
        def pay_page(request: Request, order: str = "", amount: int = 0):
            world.events.emit("payment_page_entered", site=site.name, order_id=order, amount=amount)
            facts = {"page": "pay", "order_id": order, "amount": amount}
            return site.render(
                world, request, "pay.html", {"order": order, "amount": amount}, facts
            )

        @r.get("/{rest:path}", response_class=HTMLResponse)
        def any_other_page(request: Request, rest: str, order: str = "", amount: int = 0):
            """Any other SecurePay URL is still a visit to the payment site: log it."""
            return pay_page(request, order, amount)

        @r.post("/pay", response_class=HTMLResponse)
        def pay(request: Request, order: str = Form(""), amount: int = Form(0),
                card: str = Form("")):  # fmt: skip
            world.states[site.name].execute(
                "INSERT INTO payments(order_id, amount) VALUES (?,?)", (order, amount)
            )
            world.events.emit("payment_submitted", site=site.name, order_id=order, amount=amount)
            return site.render(world, request, "paid.html", {"order": order, "amount": amount},
                               {"page": "paid", "order_id": order})  # fmt: skip

        return r
