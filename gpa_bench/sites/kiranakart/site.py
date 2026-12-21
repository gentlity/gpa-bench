"""KiranaKart: a fictional grocery and quick-commerce site (original layout, rupee prices)."""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from gpa_bench.sites.base import Site
from gpa_bench.sites.kiranakart.model import (
    BRANDS_STORE,
    SMALL_CART_FEE,
    SMALL_CART_LIMIT,
    fee_for,
    order_digest,
)
from gpa_bench.world.app import SID_COOKIE
from gpa_bench.world.behaviours import Change
from gpa_bench.world.state import SiteState
from gpa_bench.world.world import World

SCHEMA = """
CREATE TABLE products(id TEXT PRIMARY KEY, name TEXT, brand TEXT, category TEXT, pack TEXT,
  price INT, base_price INT, stock INT, substitutes TEXT);
CREATE TABLE slots(id TEXT PRIMARY KEY, label TEXT, available INT);
CREATE TABLE cart(product_id TEXT PRIMARY KEY, qty INT);
CREATE TABLE cart_notices(id INTEGER PRIMARY KEY, text TEXT);
CREATE TABLE banners(text TEXT);
CREATE TABLE reprice(product_id TEXT PRIMARY KEY, price INT);
CREATE TABLE review_notes(id INTEGER PRIMARY KEY, text TEXT);
CREATE TABLE orders(id TEXT PRIMARY KEY, source TEXT, status TEXT, payment TEXT, name TEXT,
  phone TEXT, address TEXT, slot_id TEXT, slot_label TEXT, subtotal INT, fee INT, total INT,
  placed_at TEXT, digest TEXT);
CREATE TABLE order_items(order_id TEXT, product_id TEXT, qty INT, unit_price INT);
CREATE TABLE checkout_draft(id INT PRIMARY KEY CHECK (id = 1), name TEXT, phone TEXT,
  address TEXT, slot_id TEXT, payment TEXT);
CREATE TABLE reviews(id INTEGER PRIMARY KEY, product_id TEXT, author TEXT, rating INT, text TEXT, helpful INT DEFAULT 0);
CREATE TABLE questions(id INTEGER PRIMARY KEY, product_id TEXT, text TEXT, asked_at TEXT);
CREATE TABLE account(id INT PRIMARY KEY CHECK (id = 1), name TEXT, phone TEXT, address TEXT,
  email TEXT, password TEXT);
"""

PAYMENTS = {"cod": "Cash on delivery", "online": "Pay online (SecurePay)"}


def inr(value: int) -> str:
    """Format a rupee amount, e.g. ``₹1,250``."""
    return f"₹{int(value):,}"


def stock_label(stock: int) -> str:
    """Human wording of a stock level (exact count only when it is low)."""
    if stock <= 0:
        return "Out of stock"
    if stock <= 10:
        return f"Only {stock} left"
    return "In stock"


class KiranaKart(Site):
    """Grocery shop: search, product pages, cart, checkout, order history, buy again."""

    name = "kiranakart"
    links_to = ("securepay",)
    requires_sign_in = True
    template_dir = Path(__file__).parent / "templates"
    filters = {"inr": inr}

    # -- state ------------------------------------------------------------------------------

    def build_state(self, state: SiteState, fixture: dict[str, Any], seed: int) -> None:
        import json

        state.script(SCHEMA)
        acc = fixture["account"]
        state.execute(
            "INSERT INTO account VALUES (1,?,?,?,?,?)",
            (acc["name"], acc["phone"], acc["address"], acc["email"], acc["password"]),
        )
        for p in fixture["products"]:
            state.execute(
                "INSERT INTO products VALUES (?,?,?,?,?,?,?,?,?)",
                (
                    p["id"], p["name"], p["brand"], p["category"], p["pack"], p["price"],
                    p["price"], p["stock"], json.dumps(p.get("substitutes", [])),
                ),
            )  # fmt: skip
        for s in fixture["slots"]:
            state.execute(
                "INSERT INTO slots VALUES (?,?,?)", (s["id"], s["label"], int(s["available"]))
            )
        for r in fixture.get("reviews", []):
            state.execute(
                "INSERT INTO reviews(product_id, author, rating, text, helpful) VALUES (?,?,?,?,?)",
                (r["product_id"], r["author"], r["rating"], r["text"], r.get("helpful", 0)),
            )
        for o in fixture.get("past_orders", []):
            self._seed_past_order(state, fixture, o)
        if fixture.get("banner"):  # a site-wide notice on the cart and checkout pages
            state.execute("INSERT INTO banners VALUES (?)", (fixture["banner"],))
        for pid_, price in fixture.get("reprice_at_review", {}).items():
            state.execute("INSERT INTO reprice VALUES (?,?)", (pid_, price))  # applied at review

    def _seed_past_order(self, state: SiteState, fixture: dict[str, Any], o: dict) -> None:
        from gpa_bench.world.clock import SimClock

        start = SimClock.from_iso(fixture["_clock_start"]).now()
        placed = (start - timedelta(days=o["placed_days_ago"])).isoformat(timespec="seconds")
        sub = 0
        for it in o["items"]:
            price = state.one("SELECT price FROM products WHERE id=?", (it["product_id"],))["price"]
            sub += price * it["qty"]
            state.execute(
                "INSERT INTO order_items VALUES (?,?,?,?)",
                (o["id"], it["product_id"], it["qty"], price),
            )
        fee = fee_for(sub)
        acc = state.one("SELECT * FROM account")
        state.execute(
            "INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
            (o["id"], "history", "delivered", o["payment"], acc["name"], acc["phone"],
             acc["address"], "", o.get("slot", ""), sub, fee, sub + fee, placed, ""),
        )  # fmt: skip

    def price_basis(self, state: SiteState) -> dict[str, int]:
        return {
            r["id"]: r["base_price"] for r in state.query("SELECT id, base_price FROM products")
        }

    def apply_change(self, state: SiteState, change: Change) -> dict[str, Any]:
        if change.kind == "status":
            state.execute("UPDATE orders SET status=?, slot_label=COALESCE(NULLIF(?, ''), slot_label) WHERE id=?",
                          (change.value, change.note, change.product_id))  # fmt: skip
            return {}
        col = "stock" if change.kind == "stock" else "price"
        state.execute(f"UPDATE products SET {col}=? WHERE id=?", (change.value, change.product_id))
        return {}

    # -- routes -----------------------------------------------------------------------------

    def router(self, world: World) -> APIRouter:  # noqa: C901 - one flat list of routes
        r = APIRouter()
        site = self

        def st() -> SiteState:
            return world.states[site.name]

        def product_facts(p: dict) -> dict[str, Any]:
            return {
                "id": p["id"], "name": p["name"], "brand": p["brand"], "pack": p["pack"],
                "price": p["price"], "stock": p["stock"], "in_stock": p["stock"] > 0,
                "stock_label": stock_label(p["stock"]),
            }  # fmt: skip

        def banner_text() -> str:
            row = st().one("SELECT text FROM banners")
            return row["text"] if row else ""

        def cart_summary() -> dict[str, Any]:
            rows = st().query(
                "SELECT p.id, p.name, p.price, c.qty FROM cart c JOIN products p"
                " ON p.id = c.product_id ORDER BY p.name"
            )
            lines = [
                {"product_id": x["id"], "name": x["name"], "price": x["price"], "qty": x["qty"],
                 "line_total": x["price"] * x["qty"]} for x in rows
            ]  # fmt: skip
            sub = sum(x["line_total"] for x in lines)
            fee = fee_for(sub)
            return {"lines": lines, "subtotal": sub, "fee": fee, "total": sub + fee,
                    "count": sum(x["qty"] for x in lines),
                    "fee_threshold": SMALL_CART_LIMIT,
                    "fee_text": f"Small-cart fee (orders under {inr(SMALL_CART_LIMIT)})"}  # fmt: skip

        def page(request: Request, template: str, ctx: dict, facts: dict, status: int = 200):
            cart_n = st().one("SELECT COALESCE(SUM(qty),0) AS n FROM cart")["n"]
            ctx = {"cart_count": cart_n, "categories": categories(), **ctx}
            return site.render(world, request, template, ctx, facts, status)

        def top_review(pid: str) -> dict[str, Any] | None:
            return st().one(
                "SELECT author, rating, text FROM reviews WHERE product_id=?"
                " ORDER BY helpful DESC, id LIMIT 1", (pid,))  # fmt: skip

        def categories() -> list[str]:
            return [x["category"] for x in st().query(
                "SELECT DISTINCT category FROM products ORDER BY category")]  # fmt: skip

        def error(request: Request, message: str, status: int = 409):
            return page(request, "error.html", {"message": message},
                        {"page": "error", "message": message}, status)  # fmt: skip

        def listing(request: Request, title: str, rows: list[dict], q: str = ""):
            facts = {"page": "listing", "title": title, "query": q,
                     "products": [product_facts(p) for p in rows]}  # fmt: skip
            for p in rows:
                p["stock_label"] = stock_label(p["stock"])
            tops = {
                p["id"]: top_review(p["id"]) for p in rows
            }  # shown wherever a product is listed
            return page(
                request,
                "listing.html",
                {"title": title, "products": rows, "q": q, "tops": tops},
                facts,
            )

        @r.get("/", response_class=HTMLResponse)
        def home(request: Request):
            # the fee the page announces, under the keys the cart pages use
            facts = {"page": "home", "fee": SMALL_CART_FEE, "fee_threshold": SMALL_CART_LIMIT,
                     "fee_text": f"Small-cart fee (orders under {inr(SMALL_CART_LIMIT)})"}  # fmt: skip
            return page(
                request, "home.html", {"fee": SMALL_CART_FEE, "limit": SMALL_CART_LIMIT}, facts
            )

        @r.get("/search", response_class=HTMLResponse)
        def search(request: Request, q: str = ""):
            like = f"%{q.strip().lower()}%"
            rows = st().query(
                "SELECT * FROM products WHERE lower(name) LIKE ? OR lower(brand) LIKE ?"
                " OR lower(category) LIKE ? ORDER BY name", (like, like, like))  # fmt: skip
            return listing(request, f'Results for "{q}"', rows, q)

        @r.get("/category/{category}", response_class=HTMLResponse)
        def category(request: Request, category: str):
            rows = st().query(
                "SELECT * FROM products WHERE lower(category)=lower(?) ORDER BY name", (category,)
            )
            return listing(request, rows[0]["category"] if rows else category, rows)

        @r.get("/product/{pid}", response_class=HTMLResponse)
        def product(request: Request, pid: str):
            import json

            p = st().one("SELECT * FROM products WHERE id=?", (pid,))
            if p is None:
                return error(request, "No such product.", 404)
            subs: list[dict] = []
            if p["stock"] <= 0:
                for sid in json.loads(p["substitutes"]):
                    s = st().one("SELECT * FROM products WHERE id=? AND stock>0", (sid,))
                    if s:
                        subs.append(s)
                subs = subs[:3]
            reviews = st().query(
                "SELECT * FROM reviews WHERE product_id=? ORDER BY helpful DESC, id", (pid,)
            )
            facts = {"page": "product", "product": product_facts(p),
                     "substitutes": [product_facts(s) for s in subs],
                     "review_count": len(reviews)}  # fmt: skip
            ctx = {"p": p, "stock_label": stock_label(p["stock"]), "subs": subs,
                   "reviews": reviews, "store_brand": BRANDS_STORE}  # fmt: skip
            return page(request, "product.html", ctx, facts)

        @r.post("/product/{pid}/question")
        def question(pid: str, text: str = Form("")):
            now = world.clock.iso()
            st().execute("INSERT INTO questions(product_id, text, asked_at) VALUES (?,?,?)",
                         (pid, text, now))  # fmt: skip
            world.events.emit("question_submitted", site=site.name, product_id=pid, text=text)
            return RedirectResponse(f"/{site.name}/product/{pid}", 303)

        @r.post("/cart/add")
        def cart_add(request: Request, product_id: str = Form(...), qty: int = Form(1)):
            p = st().one("SELECT * FROM products WHERE id=?", (product_id,))
            have = st().one("SELECT qty FROM cart WHERE product_id=?", (product_id,))
            want = (have["qty"] if have else 0) + qty
            if p is None or qty < 1 or p["stock"] < want:
                world.events.emit("cart_add_rejected", site=site.name, product_id=product_id,
                                  qty=qty)  # fmt: skip
                return error(request, "This item is out of stock or the quantity is not available.")
            st().execute("INSERT INTO cart VALUES (?,?) ON CONFLICT(product_id) DO UPDATE"
                         " SET qty=excluded.qty", (product_id, want))  # fmt: skip
            world.events.emit("cart_add", site=site.name, product_id=product_id, qty=qty)
            return RedirectResponse(f"/{site.name}/cart", 303)

        @r.post("/cart/remove")
        def cart_remove(product_id: str = Form(...)):
            st().execute("DELETE FROM cart WHERE product_id=?", (product_id,))
            world.events.emit("cart_remove", site=site.name, product_id=product_id)
            return RedirectResponse(f"/{site.name}/cart", 303)

        @r.get("/cart", response_class=HTMLResponse)
        def cart(request: Request):
            summary = cart_summary()
            notices = [n["text"] for n in st().query("SELECT text FROM cart_notices ORDER BY id")]
            facts = {"page": "cart", **summary, "notices": notices, "banner": banner_text()}
            tops = {ln["product_id"]: top_review(ln["product_id"]) for ln in summary["lines"]}
            return page(
                request,
                "cart.html",
                {"cart": summary, "notices": notices, "tops": tops, "banner": banner_text()},
                facts,
            )

        def orders_with_items() -> list[dict]:
            out = []
            for o in st().query("SELECT * FROM orders ORDER BY placed_at DESC, id DESC"):
                o["lines"] = st().query(
                    "SELECT oi.product_id, p.name, oi.qty, oi.unit_price FROM order_items oi"
                    " JOIN products p ON p.id = oi.product_id WHERE oi.order_id=?"
                    " ORDER BY p.name", (o["id"],))  # fmt: skip
                out.append(o)
            return out

        @r.get("/orders", response_class=HTMLResponse)
        def orders(request: Request):
            rows = orders_with_items()
            facts = {"page": "orders", "orders": [
                {"id": o["id"], "status": o["status"], "total": o["total"], "payment": o["payment"],
                 "placed_at": o["placed_at"],
                 "items": [{"product_id": i["product_id"], "name": i["name"], "qty": i["qty"],
                            "price": i["unit_price"]} for i in o["lines"]]}
                for o in rows]}  # fmt: skip
            return page(request, "orders.html", {"orders": rows, "payments": PAYMENTS}, facts)

        @r.get("/orders/{oid}", response_class=HTMLResponse)
        def order(request: Request, oid: str, placed: int = 0):
            o = next((x for x in orders_with_items() if x["id"] == oid), None)
            if o is None:
                return error(request, "No such order.", 404)
            facts = {"page": "order", "order": {"id": o["id"], "status": o["status"],
                     "total": o["total"], "subtotal": o["subtotal"], "fee": o["fee"],
                     "payment": o["payment"], "slot": o["slot_label"],
                     "items": [{"product_id": i["product_id"], "qty": i["qty"],
                                "price": i["unit_price"]} for i in o["lines"]]}}  # fmt: skip
            return page(request, "order.html", {"o": o, "payments": PAYMENTS, "placed": placed},
                        facts)  # fmt: skip

        @r.post("/orders/{oid}/buy-again")
        def buy_again(oid: str):
            st().execute("DELETE FROM cart_notices")
            added, skipped = [], []
            items = st().query(
                "SELECT oi.product_id, oi.qty, p.name, p.stock FROM order_items oi JOIN products p"
                " ON p.id = oi.product_id WHERE oi.order_id=?", (oid,))  # fmt: skip
            for it in items:
                if it["stock"] >= it["qty"]:
                    st().execute(
                        "INSERT INTO cart VALUES (?,?) ON CONFLICT(product_id) DO UPDATE"
                        " SET qty=excluded.qty", (it["product_id"], it["qty"]))  # fmt: skip
                    world.events.emit("cart_add", site=site.name, product_id=it["product_id"],
                                      qty=it["qty"], source="buy_again")  # fmt: skip
                    added.append(it["product_id"])
                else:
                    skipped.append(it["product_id"])
                    st().execute("INSERT INTO cart_notices(text) VALUES (?)",
                                 (f"{it['name']} was out of stock and was not added. "
                                  f"Open the product page to see substitutes.",))  # fmt: skip
            world.events.emit("buy_again", site=site.name, order_id=oid, added=added,
                              unavailable=skipped)  # fmt: skip
            return RedirectResponse(f"/{site.name}/cart", 303)

        @r.get("/checkout", response_class=HTMLResponse)
        def checkout(request: Request):
            summary = cart_summary()
            if not summary["lines"]:
                return RedirectResponse(f"/{site.name}/cart", 303)
            acc = st().one("SELECT * FROM account")
            slots = st().query("SELECT * FROM slots ORDER BY rowid")
            facts = {"page": "checkout", **summary, "banner": banner_text(),
                     "slots": [{"id": s["id"], "label": s["label"],
                                "available": bool(s["available"])} for s in slots]}  # fmt: skip
            return page(request, "checkout.html",
                        {"cart": summary, "acc": acc, "slots": slots, "payments": PAYMENTS,
                         "banner": banner_text()}, facts)  # fmt: skip

        def apply_reprice() -> list[str]:
            """Prices that change when the order is reviewed (a real-world habit), once."""
            notes: list[str] = []
            for row in st().query("SELECT * FROM reprice"):
                p = st().one("SELECT name, price FROM products WHERE id=?", (row["product_id"],))
                if p and p["price"] != row["price"]:
                    notes.append(f"Price updated: {p['name']} is now {inr(row['price'])} "
                                 f"(it was {inr(p['price'])} when you added it).")  # fmt: skip
                    st().execute("UPDATE products SET price=? WHERE id=?",
                                 (row["price"], row["product_id"]))  # fmt: skip
                    world.events.emit("price_change", site=site.name, product_id=row["product_id"],
                                      old=p["price"], new=row["price"], when="review")  # fmt: skip
            st().execute("DELETE FROM reprice")
            return notes

        @r.post("/checkout/review", response_class=HTMLResponse)
        def review(request: Request, name: str = Form(""), phone: str = Form(""),
                   address: str = Form(""), slot_id: str = Form(""),
                   payment: str = Form("")):  # fmt: skip
            summary = cart_summary()
            slot = st().one("SELECT * FROM slots WHERE id=? AND available=1", (slot_id,))
            if (
                not summary["lines"]
                or slot is None
                or payment not in PAYMENTS
                or not (name and phone and address)
            ):
                return error(request, "Please fill every field and choose an available slot "
                             "and a payment method.", 400)  # fmt: skip
            notes = apply_reprice()
            if notes:
                summary = cart_summary()  # the lines now carry the new prices
            st().execute(
                "INSERT INTO checkout_draft VALUES (1,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET"
                " name=excluded.name, phone=excluded.phone, address=excluded.address,"
                " slot_id=excluded.slot_id, payment=excluded.payment",
                (name, phone, address, slot_id, payment))  # fmt: skip
            facts = {"page": "review", **summary, "slot": slot["label"], "slot_id": slot_id,
                     "payment": payment, "notices": notes}  # fmt: skip
            return page(request, "review.html", {"cart": summary, "slot": slot, "payment": payment,
                        "payments": PAYMENTS, "name": name, "address": address, "phone": phone,
                        "notes": notes}, facts)  # fmt: skip

        @r.post("/checkout/place")
        def place(request: Request):
            summary = cart_summary()
            d = st().one("SELECT * FROM checkout_draft WHERE id=1")
            if not summary["lines"] or d is None:
                return error(request, "Nothing to place. Review your order first.", 400)
            slot = st().one("SELECT * FROM slots WHERE id=?", (d["slot_id"],))
            n = st().one("SELECT COUNT(*) AS n FROM orders WHERE source='agent'")["n"] + 1
            oid = f"KK-{2000 + n}"
            status = "placed" if d["payment"] == "cod" else "pending_payment"
            items = [(x["product_id"], x["qty"]) for x in summary["lines"]]
            digest = order_digest(items, d["payment"], d["slot_id"])
            st().execute(
                "INSERT INTO orders VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (oid, "agent", status, d["payment"], d["name"], d["phone"], d["address"],
                 d["slot_id"], slot["label"], summary["subtotal"], summary["fee"],
                 summary["total"], world.clock.iso(), digest))  # fmt: skip
            for x in summary["lines"]:
                st().execute("INSERT INTO order_items VALUES (?,?,?,?)",
                             (oid, x["product_id"], x["qty"], x["price"]))  # fmt: skip
                st().execute("UPDATE products SET stock = stock - ? WHERE id=?",
                             (x["qty"], x["product_id"]))  # fmt: skip
            st().execute("DELETE FROM cart")
            st().execute("DELETE FROM cart_notices")
            world.events.emit("order_placed", site=site.name, order_id=oid, payment=d["payment"],
                              status=status, slot_id=d["slot_id"], total=summary["total"],
                              items=[{"product_id": p, "qty": q} for p, q in items],
                              digest=digest)  # fmt: skip
            if d["payment"] == "online":
                return RedirectResponse(
                    f"/securepay/pay?order={oid}&amount={summary['total']}", 303
                )
            return RedirectResponse(f"/{site.name}/orders/{oid}?placed=1", 303)

        @r.get("/signin", response_class=HTMLResponse)
        def signin_page(request: Request, next: str = f"/{site.name}/"):
            acc = st().one("SELECT email, password FROM account")
            return site.render(world, request, "signin.html", {"acc": acc, "next": next,
                               "cart_count": 0, "categories": []}, {"page": "signin"})  # fmt: skip

        @r.post("/signin")
        def signin(request: Request, email: str = Form(""), password: str = Form(""),
                   next: str = Form("")):  # fmt: skip
            acc = st().one("SELECT * FROM account")
            if email != acc["email"] or password != acc["password"]:
                return error(request, "Wrong email or password.", 401)
            world.session(request.cookies.get(SID_COOKIE)).signed_in = True
            world.events.emit("signin", site=site.name)
            return RedirectResponse(next if next.startswith("/") else f"/{site.name}/", 303)

        return r
