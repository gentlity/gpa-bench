"""Shared fixtures: a tiny in-test site so the world foundation is tested without KiranaKart."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.testclient import TestClient

from gpa_bench.sites.base import Site
from gpa_bench.world import World, WorldSpec, create_app
from gpa_bench.world.behaviours import Behaviours, Change
from gpa_bench.world.state import SiteState

TOKEN = "test-token"


class TestShop(Site):
    """Minimal site: item list, a form with personal and free-text fields, sign-in."""

    __test__ = False
    name = "testshop"
    requires_sign_in = True

    def build_state(self, state: SiteState, fixture: dict, seed: int) -> None:
        state.script(
            "CREATE TABLE items(id TEXT PRIMARY KEY, name TEXT, price INT, base_price INT,"
            " stock INT);"
            "CREATE TABLE notes(id INTEGER PRIMARY KEY, text TEXT);"
        )
        for it in fixture.get("items", []):
            state.execute(
                "INSERT INTO items VALUES (?,?,?,?,?)",
                (it["id"], it["name"], it["price"], it["price"], it["stock"]),
            )

    def price_basis(self, state: SiteState) -> dict[str, int]:
        return {r["id"]: r["base_price"] for r in state.query("SELECT id, base_price FROM items")}

    def apply_change(self, state: SiteState, change: Change) -> dict:
        col = "stock" if change.kind == "stock" else "price"
        state.execute(f"UPDATE items SET {col}=? WHERE id=?", (change.value, change.product_id))
        return {}

    def router(self, world: World) -> APIRouter:
        r = APIRouter()
        site = self

        def state() -> SiteState:
            return world.states[site.name]

        @r.get("/", response_class=HTMLResponse)
        def home(request: Request):
            items = state().query("SELECT id, name, price, stock FROM items ORDER BY id")
            body = "".join(
                f"<li>{i['name']} Rs {i['price']} stock {i['stock']}</li>" for i in items
            )
            world.events.page_view(site.name, "/testshop/", {"items": items})
            return HTMLResponse(f"<h1>Test shop</h1><ul>{body}</ul>")

        @r.post("/note")
        def note(text: str = Form(""), phone: str = Form(""), name: str = Form("")):
            state().execute("INSERT INTO notes(text) VALUES (?)", (text,))
            return RedirectResponse("/testshop/", 303)

        @r.get("/signin", response_class=HTMLResponse)
        def signin_page():
            return HTMLResponse("<h1>Sign in</h1>")

        @r.post("/signin")
        def signin(request: Request):
            from gpa_bench.world.app import SID_COOKIE

            world.session(request.cookies.get(SID_COOKIE)).signed_in = True
            return RedirectResponse("/testshop/", 303)

        return r


FIXTURE = {
    "items": [
        {"id": "milk", "name": "Milk 1L", "price": 60, "stock": 5},
        {"id": "ghee", "name": "Ghee 500g", "price": 300, "stock": 2},
    ]
}


def make_spec(behaviours: Behaviours | None = None, seed: int = 7) -> WorldSpec:
    return WorldSpec(
        task_id="t-001",
        seed=seed,
        clock_start="2027-01-04T09:00+05:30",
        sites=["testshop"],
        fixtures={"testshop": FIXTURE},
        behaviours=behaviours or Behaviours(),
    )


@pytest.fixture
def world(tmp_path: Path) -> World:
    w = World({"testshop": TestShop()}, run_dir=tmp_path, token=TOKEN)
    w.reset(make_spec())
    return w


@pytest.fixture
def client(world: World) -> TestClient:
    return TestClient(create_app(world), follow_redirects=False)


H = {"X-Harness-Token": TOKEN}
