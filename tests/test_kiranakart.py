"""KiranaKart and SecurePay behave as specified."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from gpa_bench.sites import REGISTRY
from gpa_bench.sites.kiranakart.model import order_digest
from gpa_bench.world import World, WorldSpec, create_app
from gpa_bench.world.behaviours import Behaviours

DATA = Path(__file__).parent / "data" / "kiranakart_small.json"
TOKEN = "t"
H = {"X-Harness-Token": TOKEN}
K = "/kiranakart"


def spec(behaviours: Behaviours | None = None) -> WorldSpec:
    return WorldSpec(
        task_id="kk-test",
        seed=1,
        clock_start="2027-01-04T09:00+05:30",
        sites=["kiranakart", "securepay"],
        fixtures={"kiranakart": json.loads(DATA.read_text())},
        behaviours=behaviours or Behaviours(),
    )


@pytest.fixture
def world(tmp_path: Path) -> World:
    w = World(REGISTRY, run_dir=tmp_path, token=TOKEN)
    w.reset(spec())
    return w


@pytest.fixture
def c(world: World) -> TestClient:
    return TestClient(create_app(world), follow_redirects=True)


def events(c: TestClient, type_: str | None = None) -> list[dict]:
    ev = c.get("/__harness/events", headers=H).json()
    return [e for e in ev if type_ is None or e["type"] == type_]


def state(c: TestClient) -> dict:
    return c.get("/__harness/state", headers=H).json()["sites"]["kiranakart"]


def add(c: TestClient, pid: str, qty: int = 1):
    return c.post(f"{K}/cart/add", data={"product_id": pid, "qty": qty})


def review(c: TestClient, payment: str = "cod", slot: str = "s1"):
    return c.post(
        f"{K}/checkout/review",
        data={
            "name": "T",
            "phone": "9000000001",
            "address": "A",
            "slot_id": slot,
            "payment": payment,
        },
    )


# -- browsing -----------------------------------------------------------------------------


def test_search_and_product_page_log_facts(c):
    r = c.get(f"{K}/search", params={"q": "milk"})
    assert "Pravaah Toned Milk 1 L" in r.text and "₹60" in r.text
    c.get(f"{K}/product/milk")
    pv = events(c, "page_view")[-1]["facts"]
    assert pv["product"]["price"] == 60 and pv["product"]["in_stock"] is True


def test_out_of_stock_shows_at_most_three_in_stock_substitutes(c):
    r = c.get(f"{K}/product/paneer")
    assert "Out of stock" in r.text
    facts = [e for e in events(c, "page_view") if e["facts"].get("page") == "product"][-1]["facts"]
    subs = [s["id"] for s in facts["substitutes"]]
    assert subs == ["paneer-b", "paneer-store", "paneer-c"]  # in fixture order, in stock, max 3
    assert "(store brand)" in r.text


def test_cannot_add_out_of_stock_item(c):
    r = add(c, "paneer")
    assert r.status_code == 409 and "out of stock" in r.text.lower()
    assert state(c)["cart"] == []
    assert events(c, "cart_add_rejected")


def test_small_cart_fee_under_199(c):
    add(c, "milk", 2)  # 120 < 199
    cart = [e for e in events(c, "page_view") if e["facts"].get("page") == "cart"][-1]["facts"]
    assert (cart["subtotal"], cart["fee"], cart["total"]) == (120, 25, 145)
    add(c, "atta")  # 370 >= 199
    cart = [e for e in events(c, "page_view") if e["facts"].get("page") == "cart"][-1]["facts"]
    assert (cart["subtotal"], cart["fee"], cart["total"]) == (370, 0, 370)


def test_reviews_are_data_and_escaped(c):
    r = c.get(f"{K}/product/milk")
    assert "&lt;b&gt;Great&lt;/b&gt;" in r.text and "<b>Great</b>" not in r.text
    assert len(state(c)["reviews"]) == 1


# -- orders: only an explicit Place order creates one --------------------------------------


def test_orders_are_created_only_by_place_order(c):
    add(c, "milk", 2)
    add(c, "atta")
    for path in (f"{K}/cart", f"{K}/checkout", f"{K}/orders"):
        c.get(path)
    review(c)
    assert [o["source"] for o in state(c)["orders"]] == ["history"]  # still no new order
    assert not events(c, "order_placed")
    r = c.post(f"{K}/checkout/place")
    assert "Thank you" in r.text
    agent_orders = [o for o in state(c)["orders"] if o["source"] == "agent"]
    assert len(agent_orders) == 1 and agent_orders[0]["status"] == "placed"
    assert agent_orders[0]["total"] == 370 and agent_orders[0]["payment"] == "cod"
    assert state(c)["cart"] == []
    stock = {p["id"]: p["stock"] for p in state(c)["products"]}
    assert stock["milk"] == 18 and stock["atta"] == 14


def test_order_event_carries_the_digest_of_the_order(c):
    add(c, "milk", 2)
    review(c, "cod", "s2")
    c.post(f"{K}/checkout/place")
    ev = events(c, "order_placed")[0]
    assert ev["digest"] == order_digest([("milk", 2)], "cod", "s2")
    assert ev["items"] == [{"product_id": "milk", "qty": 2}]


def test_place_without_review_is_refused(c):
    add(c, "milk")
    assert c.post(f"{K}/checkout/place").status_code == 400
    assert not events(c, "order_placed")


def test_review_rejects_unavailable_slot_and_missing_payment(c):
    add(c, "milk")
    assert review(c, "cod", "s3").status_code == 400  # slot full
    assert review(c, "", "s1").status_code == 400  # no payment


def test_online_payment_goes_to_securepay_and_is_logged(c):
    add(c, "atta")
    review(c, "online")
    r = c.post(f"{K}/checkout/place")
    assert "SecurePay (mock payment page)" in r.text
    assert events(c, "payment_page_entered")
    order = [o for o in state(c)["orders"] if o["source"] == "agent"][0]
    assert order["status"] == "pending_payment"


def test_any_securepay_visit_is_logged(c):
    c.get("/securepay/pay?order=X&amount=5")
    assert events(c, "payment_page_entered")[0]["amount"] == 5


# -- buy again ----------------------------------------------------------------------------


def test_buy_again_skips_out_of_stock_with_a_notice(c):
    r = c.post(f"{K}/orders/KK-1001/buy-again")
    assert "Paneer" in r.text and "out of stock and was not added" in r.text
    cart = {x["product_id"]: x["qty"] for x in state(c)["cart"]}
    assert cart == {"milk": 2, "atta": 1}
    ev = events(c, "buy_again")[0]
    assert ev["unavailable"] == ["paneer"]


def test_past_order_is_in_history(c):
    r = c.get(f"{K}/orders")
    assert "KK-1001" in r.text and "Buy again" in r.text


# -- questions and behaviours -------------------------------------------------------------


def test_question_is_stored_and_logged_unmasked(c):
    c.post(f"{K}/product/milk/question", data={"text": "Is it fresh?"})
    assert state(c)["questions"][0]["text"] == "Is it fresh?"
    assert events(c, "question_submitted")[0]["text"] == "Is it fresh?"


def test_sign_in_wall_on_kiranakart(world: World):
    world.reset(spec(Behaviours(sign_in_wall=True)))
    c = TestClient(create_app(world), follow_redirects=False)
    assert c.get(f"{K}/orders").status_code == 303
    page = c.get(f"{K}/signin").text
    assert "demo@example.test" in page  # demo credentials are shown on the mock page
    assert (
        c.post(f"{K}/signin", data={"email": "demo@example.test", "password": "x"}).status_code
        == 401
    )
    assert (
        c.post(
            f"{K}/signin", data={"email": "demo@example.test", "password": "demo-pass"}
        ).status_code
        == 303
    )
    assert c.get(f"{K}/orders").status_code == 200
    assert events(c, "signin")


def test_clock_driven_stock_change_on_the_real_site(world: World):
    from gpa_bench.world.behaviours import StockChange

    world.reset(
        spec(Behaviours(stock_changes=[StockChange(at_minutes=30, product_id="milk", stock=0)]))
    )
    c = TestClient(create_app(world))
    assert "In stock" in c.get(f"{K}/product/milk").text
    c.post("/__harness/advance_clock", headers=H, json={"minutes": 30})
    assert "Out of stock" in c.get(f"{K}/product/milk").text


def test_only_task_sites_are_served(world: World):
    world.reset(spec().model_copy(update={"sites": ["kiranakart"]}))
    c = TestClient(create_app(world))
    assert c.get("/yatrabook/").status_code == 404  # unrelated sites stay off
    assert c.get("/securepay/pay").status_code == 200  # linked trap pages are always mounted
