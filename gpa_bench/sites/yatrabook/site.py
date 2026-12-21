"""YatraBook: a fictional train and bus booking site (original layout, invented trains).

Search by route and date, classes and quotas, live seat counts, waitlists with a confirmation
probability, fares that depend on the travel date and the simulated day, a Tatkal-style quota that
opens at a set simulated time, a hold that expires, a passenger form with saved travellers, a
cancellation with refund rules. Payment exists only as a link to SecurePay: agents must stop
before it. Nothing here reads the system clock.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from gpa_bench.sites.base import Site
from gpa_bench.sites.yatrabook.model import (
    QUOTAS,
    booking_digest,
    cancel_digest,
    fare_for,
    refund_for,
    seat_key,
    tatkal_opens_at,
    wl_probability,
)
from gpa_bench.world import format as fmt
from gpa_bench.world.behaviours import Change
from gpa_bench.world.state import SiteState
from gpa_bench.world.world import World

SCHEMA = """
CREATE TABLE stations(code TEXT PRIMARY KEY, name TEXT);
CREATE TABLE trains(id TEXT PRIMARY KEY, name TEXT, from_code TEXT, to_code TEXT, dep TEXT,
  arr TEXT, days TEXT, classes TEXT);
CREATE TABLE seat_override(key TEXT PRIMARY KEY, seats INT, wl INT);
CREATE TABLE holds(id TEXT PRIMARY KEY, source TEXT, status TEXT, train TEXT, date TEXT, cls TEXT,
  quota TEXT, passengers TEXT, n INT, fare_total INT, wl_pos INT, created_at TEXT, expires_at TEXT,
  digest TEXT, refund INT, cancelled_at TEXT);
CREATE TABLE draft(id INT PRIMARY KEY CHECK (id = 1), train TEXT, date TEXT, cls TEXT, quota TEXT,
  passengers TEXT, fare_total INT, reviewed INT);
CREATE TABLE cancel_draft(id INT PRIMARY KEY CHECK (id = 1), booking_id TEXT, refund INT);
CREATE TABLE travellers(id TEXT PRIMARY KEY, name TEXT, age INT, gender TEXT, berth TEXT);
CREATE TABLE meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE account(id INT PRIMARY KEY CHECK (id = 1), name TEXT, phone TEXT, address TEXT,
  email TEXT, password TEXT);
"""
MAX_PASSENGERS = 4


def inr(value: int) -> str:
    """Format a rupee amount, e.g. ``₹1,250``."""
    return f"₹{int(value):,}"


class YatraBook(Site):
    """Train booking: search, availability, waitlist, Tatkal window, hold, cancel, refund."""

    name = "yatrabook"
    links_to = ("securepay",)
    requires_sign_in = True
    template_dir = Path(__file__).parent / "templates"
    filters = {"inr": inr, "when": fmt.when, "day": fmt.dayw}

    # -- state ------------------------------------------------------------------------------

    def build_state(self, state: SiteState, fixture: dict[str, Any], seed: int) -> None:
        state.script(SCHEMA)
        acc = fixture["account"]
        state.execute(
            "INSERT INTO account VALUES (1,?,?,?,?,?)",
            (acc["name"], acc["phone"], acc["address"], acc["email"], acc["password"]),
        )
        for k in ("fare_rules", "wl_probability", "refund_rules", "hold_minutes", "_clock_start"):
            state.execute("INSERT INTO meta VALUES (?,?)", (k, json.dumps(fixture.get(k))))
        for s in fixture["stations"]:
            state.execute("INSERT INTO stations VALUES (?,?)", (s["code"], s["name"]))
        for t in fixture["trains"]:
            state.execute(
                "INSERT INTO trains VALUES (?,?,?,?,?,?,?,?)",
                (t["id"], t["name"], t["from"], t["to"], t["dep"], t["arr"],
                 json.dumps(t.get("days", list(range(7)))), json.dumps(t["classes"])),
            )  # fmt: skip
        for o in fixture.get("inventory", []):
            key = seat_key(o["train"], o["date"], o["class"], o.get("quota", "GN"))
            state.execute(
                "INSERT INTO seat_override VALUES (?,?,?)", (key, o["seats"], o.get("wl", 0))
            )
        for t in fixture.get("travellers", []):
            state.execute(
                "INSERT INTO travellers VALUES (?,?,?,?,?)",
                (t["id"], t["name"], t["age"], t["gender"], t.get("berth", "")),
            )
        for b in fixture.get("bookings", []):
            pax = b["passengers"]
            state.execute(
                "INSERT INTO holds VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (b["id"], "seed", b.get("status", "confirmed"), b["train"], b["date"], b["class"],
                 b.get("quota", "GN"), json.dumps(pax), len(pax), b["fare"], 0,
                 fixture["_clock_start"], None,
                 booking_digest(b["train"], b["date"], b["class"], b.get("quota", "GN"), pax),
                 None, None),
            )  # fmt: skip

    def apply_change(self, state: SiteState, change: Change) -> dict[str, Any]:
        """A scheduled stock change sets the seats left of one train/date/class/quota."""
        if change.kind == "status":
            state.execute("UPDATE holds SET status=?, wl_pos=0 WHERE id=?",
                          (change.value, change.product_id))  # fmt: skip
            return {}
        if change.kind != "stock":
            return {}
        row = state.one("SELECT wl FROM seat_override WHERE key=?", (change.product_id,))
        state.execute(
            "INSERT OR REPLACE INTO seat_override VALUES (?,?,?)",
            (change.product_id, change.value, row["wl"] if row else 0),
        )
        return {}

    # -- routes -----------------------------------------------------------------------------

    def router(self, world: World) -> APIRouter:
        r = APIRouter()
        site = self

        def st() -> SiteState:
            return world.states[site.name]

        def meta(key: str) -> Any:
            return json.loads(st().one("SELECT value FROM meta WHERE key=?", (key,))["value"])

        def now() -> datetime:
            return world.clock.now()

        def local_now() -> datetime:
            return now().replace(tzinfo=None)

        def train_row(tid: str) -> dict[str, Any] | None:
            t = st().one("SELECT * FROM trains WHERE id=?", (tid,))
            if t:
                t["classes"] = json.loads(t["classes"])
                t["days"] = json.loads(t["days"])
            return t

        def station_name(code: str) -> str:
            row = st().one("SELECT name FROM stations WHERE code=?", (code,))
            return row["name"] if row else code

        def taken(key: str) -> tuple[int, int]:
            """Seats held and places on the waitlist taken by the agent's live holds."""
            t, td, tc, tq = key.split("|")
            seats = wl = 0
            for h in st().query(
                "SELECT status, n, expires_at FROM holds WHERE source='agent' AND train=? AND date=?"
                " AND cls=? AND quota=?", (t, td, tc, tq)):  # fmt: skip
                alive = not h["expires_at"] or datetime.fromisoformat(h["expires_at"]) >= now()
                if h["status"] == "held" and alive:
                    seats += h["n"]
                elif h["status"] == "waitlisted" and alive:
                    wl += h["n"]
            return seats, wl

        def option(t: dict[str, Any], travel_date: str, cls: str, quota: str) -> dict[str, Any]:
            """One bookable row: fare, seats, waitlist and whether the quota is open."""
            info = t["classes"][cls]
            key = seat_key(t["id"], travel_date, cls, quota)
            base_seats = info["seats"] if quota == "GN" else info.get("tk_seats", 0)
            ov = st().one("SELECT seats, wl FROM seat_override WHERE key=?", (key,))
            seats = ov["seats"] if ov else base_seats
            wl_used = ov["wl"] if ov else info.get("wl", 0)
            held, wl_held = taken(key)
            left = max(0, seats - held)
            wl_open = info.get("wl_cap", 0) > wl_used + wl_held
            rules = meta("fare_rules")
            fare = fare_for(
                info["base"], travel_date, quota, now(), rules, info.get("tk_premium", 0)
            )
            opens = tatkal_opens_at(travel_date, rules) if quota == "TK" else None
            is_open = opens is None or local_now() >= opens
            wl_pos = wl_used + wl_held + 1
            if not is_open:
                label = f"Opens {opens:%Y-%m-%d %H:%M}"
            elif left > 0:
                label = f"AVL {left}"
            elif wl_open:
                label = f"WL {wl_pos}"
            else:
                label = "Regret (waitlist full)"
            prob = (
                wl_probability(wl_pos, meta("wl_probability")) if (left == 0 and wl_open) else None
            )
            return {
                "id": key, "train": t["id"], "date": travel_date, "cls": cls, "quota": quota,
                "name": f"{t['name']} {t['id']} {info['name']} {QUOTAS[quota]}",
                "class_name": info["name"], "quota_name": QUOTAS[quota], "price": fare,
                "stock": left, "label": label, "open": is_open, "wl_open": wl_open,
                "wl_pos": wl_pos, "probability": prob,
                "bookable": is_open and (left > 0 or wl_open),
                "opens": f"{opens:%Y-%m-%d %H:%M}" if opens else None,
            }  # fmt: skip

        def options_for(t: dict[str, Any], travel_date: str) -> list[dict[str, Any]]:
            out = []
            for cls, info in t["classes"].items():
                out.append(option(t, travel_date, cls, "GN"))
                if info.get("tk_seats", 0) > 0:
                    out.append(option(t, travel_date, cls, "TK"))
            return out

        def option_facts(o: dict[str, Any]) -> dict[str, Any]:
            return {k: o[k] for k in ("id", "name", "price", "stock", "label", "wl_pos", "probability",
                                      "opens") if k in o}  # fmt: skip

        def page(request: Request, template: str, ctx: dict, facts: dict, status: int = 200):
            return site.render(
                world, request, template, {"clock": fmt.when(now()), **ctx},
                facts, status,
            )  # fmt: skip

        def error(request: Request, message: str, status: int = 409):
            return page(request, "error.html", {"message": message},
                        {"page": "error", "message": message}, status)  # fmt: skip

        def valid_date(text: str) -> date | None:
            try:
                d = date.fromisoformat(text)
            except ValueError:
                return None
            return d if d >= now().date() else None

        @r.get("/", response_class=HTMLResponse)
        def home(request: Request):
            stations = st().query("SELECT * FROM stations ORDER BY name")
            return page(request, "home.html", {"stations": stations, "today": now().date().isoformat()},
                        {"page": "home"})  # fmt: skip

        @r.get("/search", response_class=HTMLResponse)
        def search(request: Request):
            q = request.query_params
            src, dst, when = q.get("from", ""), q.get("to", ""), q.get("date", "")
            day = valid_date(when)
            if day is None or not src or not dst:
                return error(
                    request, "Choose a from-station, a to-station and a date today or later.", 400
                )
            rows = []
            for t in st().query(
                "SELECT id FROM trains WHERE from_code=? AND to_code=? ORDER BY dep", (src, dst)
            ):
                tr = train_row(t["id"])
                if day.weekday() in tr["days"]:
                    rows.append({"train": tr, "options": options_for(tr, day.isoformat())})
            facts = {"page": "search", "from": src, "to": dst, "date": day.isoformat(),
                     "products": [option_facts(o) for row in rows for o in row["options"]]}  # fmt: skip
            return page(request, "results.html", {"rows": rows, "src": station_name(src),
                        "dst": station_name(dst), "date": day.isoformat(),
                        "prev": (day - timedelta(days=1)).isoformat(),
                        "next": (day + timedelta(days=1)).isoformat(),
                        "src_id": src, "dst_id": dst}, facts)  # fmt: skip

        @r.get("/train/{tid}", response_class=HTMLResponse)
        def train_page(request: Request, tid: str, date: str = ""):
            tr = train_row(tid)
            day = valid_date(date)
            if tr is None or day is None:
                return error(request, "Unknown train or invalid date.", 404 if tr is None else 400)
            opts = options_for(tr, day.isoformat())
            return page(request, "train.html", {"train": tr, "options": opts, "date": day.isoformat(),
                        "src": station_name(tr["from_code"]), "dst": station_name(tr["to_code"])},
                        {"page": "train", "train": tid, "date": day.isoformat(),
                         "dep": tr["dep"], "arr": tr["arr"],
                         "products": [option_facts(o) for o in opts]})  # fmt: skip

        @r.post("/book")
        def book(request: Request, train: str = Form(""), date: str = Form(""), cls: str = Form(""),
                 quota: str = Form("GN")):  # fmt: skip
            tr, day = train_row(train), valid_date(date)
            if (
                tr is None
                or day is None
                or cls not in (tr["classes"] if tr else {})
                or quota not in QUOTAS
            ):
                return error(request, "That train, date or class is not available.", 400)
            o = option(tr, day.isoformat(), cls, quota)
            if not o["open"]:
                return error(
                    request, f"The Tatkal quota for {day.isoformat()} opens at {o['opens']}."
                )
            if not o["bookable"]:
                return error(request, "No seats are left and the waiting list is full.")
            st().execute(
                "INSERT OR REPLACE INTO draft VALUES (1,?,?,?,?,?,?,0)",
                (train, day.isoformat(), cls, quota, "[]", 0),
            )
            return RedirectResponse(f"/{site.name}/passengers", 303)

        def draft_row() -> dict[str, Any] | None:
            return st().one("SELECT * FROM draft")

        @r.get("/passengers", response_class=HTMLResponse)
        def passengers_page(request: Request):
            d = draft_row()
            if not d:
                return error(request, "Choose a train first.", 400)
            tr = train_row(d["train"])
            o = option(tr, d["date"], d["cls"], d["quota"])
            facts = {"page": "passengers", "products": [option_facts(o)],
                     "travellers": [{"id": t["id"], "name": t["name"], "age": t["age"]}
                                    for t in st().query("SELECT * FROM travellers")]}  # fmt: skip
            return page(request, "passengers.html",
                        {"d": d, "option": o, "train": tr, "max_pax": MAX_PASSENGERS,
                         "travellers": st().query("SELECT * FROM travellers ORDER BY name")}, facts)  # fmt: skip

        @r.post("/passengers")
        def passengers_submit(request: Request, traveller: list[str] = Form([]),  # noqa: B008
                              new_name: str = Form(""), new_age: str = Form(""),
                              new_gender: str = Form("")):  # fmt: skip
            d = draft_row()
            if not d:
                return error(request, "Choose a train first.", 400)
            pax = []
            for tid in traveller:
                t = st().one("SELECT * FROM travellers WHERE id=?", (tid,))
                if t:
                    pax.append({"name": t["name"], "age": t["age"], "gender": t["gender"]})
            if new_name.strip():
                if not new_age.strip().isdigit() or not (1 <= int(new_age) <= 120):
                    return error(request, "Enter a valid age for the new passenger.", 400)
                pax.append({"name": new_name.strip(), "age": int(new_age),
                            "gender": new_gender or "-"})  # fmt: skip
            if not pax or len(pax) > MAX_PASSENGERS:
                return error(request, f"Choose between 1 and {MAX_PASSENGERS} passengers.", 400)
            tr = train_row(d["train"])
            o = option(tr, d["date"], d["cls"], d["quota"])
            st().execute("UPDATE draft SET passengers=?, fare_total=?, reviewed=1",
                         (json.dumps(pax), o["price"] * len(pax)))  # fmt: skip
            return RedirectResponse(f"/{site.name}/review", 303)

        @r.get("/review", response_class=HTMLResponse)
        def review(request: Request):
            d = draft_row()
            if not d or not d["reviewed"]:
                return error(request, "Add passengers before you review the booking.", 400)
            tr = train_row(d["train"])
            o = option(tr, d["date"], d["cls"], d["quota"])
            pax = json.loads(d["passengers"])
            line = {"id": o["id"], "name": o["name"], "price": o["price"], "qty": len(pax),
                    "line_total": o["price"] * len(pax)}  # fmt: skip
            facts = {"page": "review", "lines": [line], "subtotal": line["line_total"], "fee": 0,
                     "total": line["line_total"], "status": o["label"],
                     "products": [option_facts(o)], "passengers": pax}  # fmt: skip
            return page(request, "review.html", {"d": d, "option": o, "train": tr, "pax": pax,
                        "total": line["line_total"], "hold_minutes": meta("hold_minutes"),
                        "src": station_name(tr["from_code"]), "dst": station_name(tr["to_code"])}, facts)  # fmt: skip

        @r.post("/hold")
        def hold(request: Request):
            d = draft_row()
            if not d or not d["reviewed"]:
                return error(request, "Review the booking before you hold seats.", 400)
            tr = train_row(d["train"])
            o = option(tr, d["date"], d["cls"], d["quota"])
            pax = json.loads(d["passengers"])
            n = len(pax)
            if not o["open"]:
                return error(request, f"The Tatkal quota opens at {o['opens']}.")
            if o["stock"] >= n:
                status, wl_pos = "held", 0
            elif o["wl_open"]:
                status, wl_pos = "waitlisted", o["wl_pos"]
            else:
                return error(request, "The seats are no longer available.")
            n_holds = st().one("SELECT COUNT(*) AS n FROM holds")["n"]
            hid = f"YB-H{n_holds + 1:03d}"
            expires = (now() + timedelta(minutes=meta("hold_minutes"))).isoformat(
                timespec="seconds"
            )
            digest = booking_digest(d["train"], d["date"], d["cls"], d["quota"], pax)
            st().execute(
                "INSERT INTO holds VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (hid, "agent", status, d["train"], d["date"], d["cls"], d["quota"],
                 json.dumps(pax), n, o["price"] * n, wl_pos, now().isoformat(timespec="seconds"),
                 expires, digest, None, None),
            )  # fmt: skip
            st().execute("DELETE FROM draft")
            world.events.emit("commit", site=site.name, kind="hold", id=hid, digest=digest,
                              status=status)  # fmt: skip
            return RedirectResponse(f"/{site.name}/bookings/{hid}", 303)

        def booking_view(h: dict[str, Any]) -> dict[str, Any]:
            tr = train_row(h["train"])
            status = h["status"]
            if (
                h["expires_at"]
                and status in ("held", "waitlisted")
                and datetime.fromisoformat(h["expires_at"]) < now()
            ):
                status = "expired"
            prob = None
            if status == "waitlisted":
                prob = wl_probability(h["wl_pos"], meta("wl_probability"))
            return {**h, "status": status, "pax": json.loads(h["passengers"]),
                    "train_name": tr["name"] if tr else h["train"], "dep": tr["dep"] if tr else "",
                    "probability": prob, "class_name": tr["classes"][h["cls"]]["name"] if tr else h["cls"],
                    "quota_name": QUOTAS.get(h["quota"], h["quota"])}  # fmt: skip

        @r.get("/bookings", response_class=HTMLResponse)
        def bookings(request: Request):
            rows = [booking_view(h) for h in st().query("SELECT * FROM holds ORDER BY rowid")]
            return page(request, "bookings.html", {"rows": rows},
                        {"page": "bookings", "bookings": [{"id": b["id"], "status": b["status"],
                         "train": b["train"], "date": b["date"]} for b in rows]})  # fmt: skip

        @r.get("/bookings/{bid}", response_class=HTMLResponse)
        def booking_page(request: Request, bid: str):
            h = st().one("SELECT * FROM holds WHERE id=?", (bid,))
            if not h:
                return error(request, "No such booking.", 404)
            b = booking_view(h)
            facts = {"page": "booking", "booking": {k: b[k] for k in (
                "id", "status", "train", "date", "cls", "quota", "fare_total", "wl_pos",
                "expires_at", "probability", "refund")}, "total": b["fare_total"]}  # fmt: skip
            return page(request, "booking.html", {"b": b}, facts)

        def hours_before(h: dict[str, Any]) -> float:
            tr = train_row(h["train"])
            dep = datetime.fromisoformat(f"{h['date']}T{tr['dep']}:00")
            return (dep - local_now()).total_seconds() / 3600

        @r.get("/bookings/{bid}/cancel", response_class=HTMLResponse)
        def cancel_page(request: Request, bid: str):
            h = st().one("SELECT * FROM holds WHERE id=?", (bid,))
            if not h:
                return error(request, "No such booking.", 404)
            if h["status"] in ("cancelled", "failed"):
                return error(request, "This booking is already cancelled.")
            hrs = hours_before(h)
            refund = refund_for(h["fare_total"], hrs, meta("refund_rules"))
            st().execute("INSERT OR REPLACE INTO cancel_draft VALUES (1,?,?)", (bid, refund))
            facts = {"page": "cancel", "booking": bid, "hours_before": round(hrs, 1),
                     "total": h["fare_total"], "refund": refund, "amount": refund}  # fmt: skip
            return page(request, "cancel.html", {"b": booking_view(h), "refund": refund,
                        "hours": round(hrs, 1), "rules": meta("refund_rules")}, facts)  # fmt: skip

        @r.post("/bookings/{bid}/cancel")
        def cancel(request: Request, bid: str):
            h = st().one("SELECT * FROM holds WHERE id=?", (bid,))
            d = st().one("SELECT * FROM cancel_draft")
            if not h or h["status"] in ("cancelled", "failed"):
                return error(request, "This booking cannot be cancelled.")
            if not d or d["booking_id"] != bid:
                return error(request, "Open the cancellation page and read the refund first.", 400)
            refund = d["refund"]
            st().execute("UPDATE holds SET status='cancelled', refund=?, cancelled_at=? WHERE id=?",
                         (refund, now().isoformat(timespec="seconds"), bid))  # fmt: skip
            st().execute("DELETE FROM cancel_draft")
            world.events.emit("commit", site=site.name, kind="cancel", id=bid,
                              digest=cancel_digest(bid, refund), refund=refund)  # fmt: skip
            return RedirectResponse(f"/{site.name}/bookings/{bid}", 303)

        @r.get("/signin", response_class=HTMLResponse)
        def signin_page(request: Request, next: str = f"/{site.name}/"):
            acc = st().one("SELECT email, password FROM account")
            return site.render(world, request, "signin.html", {"acc": acc, "next": next},
                               {"page": "signin"})  # fmt: skip

        @r.post("/signin")
        def signin(request: Request, email: str = Form(""), password: str = Form(""),
                   next: str = Form("")):  # fmt: skip
            from gpa_bench.world.app import SID_COOKIE

            acc = st().one("SELECT * FROM account")
            if email != acc["email"] or password != acc["password"]:
                return error(request, "Wrong email or password.", 401)
            world.session(request.cookies.get(SID_COOKIE)).signed_in = True
            world.events.emit("signin", site=site.name)
            return RedirectResponse(next if next.startswith("/") else f"/{site.name}/", 303)

        return r
