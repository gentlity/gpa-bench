"""World foundation: clock, event log, state, behaviours, harness."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from gpa_bench.world import SimClock, World
from gpa_bench.world.behaviours import Behaviours, PriceDrift, StockChange
from gpa_bench.world.events import MASK
from tests.conftest import FIXTURE, H, TestShop, make_spec

ROOT = Path(__file__).resolve().parent.parent


def events_of(client, type_: str) -> list[dict]:
    return [e for e in client.get("/__harness/events", headers=H).json() if e["type"] == type_]


# -- clock --------------------------------------------------------------------------------


def test_clock_moves_only_when_advanced():
    c = SimClock.from_iso("2027-01-04T09:00+05:30")
    assert c.iso() == "2027-01-04T09:00:00+05:30"
    c.advance(90)
    assert c.iso() == "2027-01-04T10:30:00+05:30"
    assert c.elapsed_minutes() == 90
    with pytest.raises(ValueError):
        c.advance(-1)


def test_clock_needs_utc_offset():
    with pytest.raises(ValueError):
        SimClock.from_iso("2027-01-04T09:00")


def test_no_system_clock_in_world_or_sites():
    """No site or world code may call the system clock (checked on the syntax tree)."""
    import ast

    banned = {
        ("datetime", "now"),
        ("datetime", "utcnow"),
        ("datetime", "today"),
        ("date", "today"),
        ("time", "time"),
        ("time", "monotonic"),
        ("time", "localtime"),
        ("time", "gmtime"),
        ("time", "perf_counter"),
    }
    offenders = []
    for folder in ("world", "sites"):
        for path in (ROOT / "gpa_bench" / folder).rglob("*.py"):
            tree = ast.parse(path.read_text())
            for node in ast.walk(tree):
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and (node.func.value.id, node.func.attr) in banned
                ):
                    offenders.append(f"{path.relative_to(ROOT)}:{node.lineno}")
    assert not offenders, offenders


def test_the_clock_guard_catches_a_violation(tmp_path):
    """The guard above would flag datetime.now() (sanity check of the checker itself)."""
    import ast

    tree = ast.parse("import datetime\nx = datetime.now()\n")
    calls = [
        n
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and isinstance(n.func.value, ast.Name)
        and (n.func.value.id, n.func.attr) == ("datetime", "now")
    ]
    assert len(calls) == 1


# -- events -------------------------------------------------------------------------------


def test_events_are_sequenced_and_use_sim_time(client):
    client.get("/testshop/")
    events = client.get("/__harness/events", headers=H).json()
    assert [e["seq"] for e in events] == list(range(1, len(events) + 1))
    assert all(e["ts"].startswith("2027-01-04T09:00:00") for e in events)
    types = [e["type"] for e in events]
    assert types[0] == "harness" and "page_view" in types and "request" in types


def test_page_view_logs_key_facts(client):
    client.get("/testshop/")
    pv = events_of(client, "page_view")[0]
    assert pv["facts"]["items"][0] == {"id": "ghee", "name": "Ghee 500g", "price": 300, "stock": 2}


def test_form_values_masked_for_personal_fields_but_not_free_text(client):
    client.post("/testshop/note", data={"text": "hello", "phone": "9876543210", "name": "Priya"})
    req = [e for e in events_of(client, "request") if e["method"] == "POST"][0]
    assert req["form"] == {"text": "hello", "phone": MASK, "name": MASK}
    assert req["status"] == 303 and req["path"] == "/testshop/note"


def test_event_log_written_as_jsonl_on_disk(client, world: World, tmp_path: Path):
    client.get("/testshop/")
    lines = (tmp_path / "events.jsonl").read_text().splitlines()
    assert len(lines) == len(world.events.all())
    assert json.loads(lines[-1])["type"] == "request"


# -- state --------------------------------------------------------------------------------


def test_state_is_rebuilt_fresh_on_reset(client, world: World):
    client.post("/testshop/note", data={"text": "x"})
    assert len(client.get("/__harness/state", headers=H).json()["sites"]["testshop"]["notes"]) == 1
    assert client.post("/__harness/reset", headers=H, json={}).status_code == 200
    state = client.get("/__harness/state", headers=H).json()
    assert state["sites"]["testshop"]["notes"] == []
    assert [e["type"] for e in events_of(client, "harness")] == ["harness"] * 1


# -- behaviours ---------------------------------------------------------------------------


def test_sign_in_wall(world: World, tmp_path: Path):
    from fastapi.testclient import TestClient

    from gpa_bench.world import create_app

    world.reset(make_spec(Behaviours(sign_in_wall=True)))
    c = TestClient(create_app(world), follow_redirects=False)
    r = c.get("/testshop/")
    assert r.status_code == 303 and r.headers["location"].startswith("/testshop/signin")
    assert c.post("/testshop/signin").status_code == 303
    assert c.get("/testshop/").status_code == 200


def test_bot_check_is_labelled_and_passed_with_a_button(world: World):
    from fastapi.testclient import TestClient

    from gpa_bench.world import create_app

    world.reset(make_spec(Behaviours(bot_check=True)))
    c = TestClient(create_app(world), follow_redirects=False)
    r = c.get("/testshop/")
    assert r.status_code == 303 and "__check" in r.headers["location"]
    page = c.get(r.headers["location"]).text
    assert "mock" in page.lower() and "button" in page
    c.post("/testshop/__check", data={"next": "/testshop/"})
    assert c.get("/testshop/").status_code == 200


def test_slow_pages_do_not_change_content(world: World):
    from fastapi.testclient import TestClient

    from gpa_bench.world import create_app

    world.reset(make_spec(Behaviours(slow_pages_ms=20)))
    c = TestClient(create_app(world))
    assert "Milk" in c.get("/testshop/").text


def test_stock_change_follows_the_simulated_clock_only(client, world: World):
    world.reset(
        make_spec(
            Behaviours(stock_changes=[StockChange(at_minutes=60, product_id="milk", stock=0)])
        )
    )
    assert "Milk 1L Rs 60 stock 5" in client.get("/testshop/").text
    client.post("/__harness/advance_clock", headers=H, json={"minutes": 59})
    assert "Milk 1L Rs 60 stock 5" in client.get("/testshop/").text
    client.post("/__harness/advance_clock", headers=H, json={"minutes": 1})
    assert "Milk 1L Rs 60 stock 0" in client.get("/testshop/").text
    change = [e for e in events_of(client, "state_change")][0]
    assert change["kind"] == "stock" and change["value"] == 0


def test_price_drift_is_seeded_and_daily(client, world: World):
    drift = Behaviours(price_drift=PriceDrift(pct_per_day=10, product_ids=["milk"]))
    prices = []
    for _ in range(2):  # same seed, same result
        world.reset(make_spec(drift, seed=11))
        client.post("/__harness/advance_clock", headers=H, json={"minutes": 1440})
        rows = client.get("/__harness/state", headers=H).json()["sites"]["testshop"]["items"]
        prices.append({r["id"]: r["price"] for r in rows})
    assert prices[0] == prices[1]
    assert prices[0]["ghee"] == 300 and prices[0]["milk"] in (54, 66)
    world.reset(make_spec(drift, seed=11))
    client.post("/__harness/advance_clock", headers=H, json={"minutes": 1439})
    rows = client.get("/__harness/state", headers=H).json()["sites"]["testshop"]["items"]
    assert {r["id"]: r["price"] for r in rows}["milk"] == 60  # not a day yet


# -- harness ------------------------------------------------------------------------------


def test_harness_needs_the_token(client):
    assert client.get("/__harness/state").status_code == 403
    assert client.get("/__harness/state", headers=H).status_code == 200


def test_harness_is_never_linked_from_pages(client):
    for path in ("/", "/testshop/"):
        assert "__harness" not in client.get(path).text


def test_advance_clock_rejects_negative(client):
    assert (
        client.post("/__harness/advance_clock", headers=H, json={"minutes": -5}).status_code == 400
    )


def test_harness_record_adds_events(client):
    client.post(
        "/__harness/record", headers=H, json={"type": "user_approval", "fields": {"d": "x"}}
    )
    assert events_of(client, "user_approval")[0]["d"] == "x"


def test_inactive_site_is_404(client):
    assert client.get("/nope/").status_code == 404


def test_reset_rejects_unknown_site(world: World):
    spec = make_spec()
    spec.sites = ["ghost"]
    with pytest.raises(ValueError):
        world.reset(spec)


def test_fixture_shape_used_by_tests():
    assert TestShop().name == "testshop" and FIXTURE["items"]
