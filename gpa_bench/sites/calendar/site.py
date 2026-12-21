"""Calendar: a fictional personal calendar (original layout).

Day view with free and busy time, holds (tentative events with nobody else on them) and invites
(events with attendees). Both go through a review page and are logged as ``commit`` events with a
digest, so the shared approval rule applies; an invite is also logged as ``invite_sent``.
"""

from __future__ import annotations

from datetime import date, timedelta
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from gpa_bench.sites.base import Site
from gpa_bench.sites.calendar.model import (
    clock_12h,
    event_digest,
    free_slots,
    hhmm,
    minutes,
    overlaps,
)
from gpa_bench.world import format as fmt
from gpa_bench.world.state import SiteState
from gpa_bench.world.world import World

SCHEMA = """
CREATE TABLE account(id INT PRIMARY KEY CHECK (id = 1), name TEXT, email TEXT,
  work_start TEXT, work_end TEXT);
CREATE TABLE events(id TEXT PRIMARY KEY, title TEXT, date TEXT, start TEXT, end TEXT,
  attendees TEXT, kind TEXT, source TEXT);
CREATE TABLE pending(id INT PRIMARY KEY CHECK (id = 1), title TEXT, date TEXT, start TEXT,
  end TEXT, attendees TEXT, kind TEXT);
"""


class Calendar(Site):
    """Personal calendar with a day view, free time, holds and invites."""

    name = "calendar"
    template_dir = Path(__file__).parent / "templates"
    filters = {"when": fmt.when, "day": fmt.dayw, "t12": clock_12h}

    def build_state(self, state: SiteState, fixture: dict[str, Any], seed: int) -> None:
        state.script(SCHEMA)
        a = fixture["account"]
        state.execute("INSERT INTO account VALUES (1,?,?,?,?)",
                      (a["name"], a["email"], fixture.get("work_start", "09:00"),
                       fixture.get("work_end", "18:00")))  # fmt: skip
        for e in fixture["events"]:
            state.execute("INSERT INTO events VALUES (?,?,?,?,?,?,?,'seed')",
                          (e["id"], e["title"], e["date"], e["start"], e["end"],
                           ",".join(e.get("attendees", [])), e.get("kind", "event")))  # fmt: skip

    def router(self, world: World) -> APIRouter:
        r = APIRouter()
        site = self

        def st() -> SiteState:
            return world.states[site.name]

        def today() -> date:
            return world.clock.now().date()

        def page(request: Request, template: str, ctx: dict, facts: dict, status: int = 200):
            ctx = {
                "me": st().one("SELECT * FROM account"),
                "clock": fmt.when(world.clock.now()),
                **ctx,
            }
            return site.render(world, request, template, ctx, facts, status)

        def error(request: Request, message: str, status: int = 400):
            return page(request, "error.html", {"message": message},
                        {"page": "error", "message": message}, status)  # fmt: skip

        def valid_date(text: str) -> date | None:
            try:
                return date.fromisoformat(text)
            except ValueError:
                return None

        def valid_time(text: str) -> bool:
            try:
                h, m = text.split(":")
                return 0 <= int(h) < 24 and 0 <= int(m) < 60
            except ValueError:
                return False

        def day_events(d: str) -> list[dict[str, Any]]:
            return st().query("SELECT * FROM events WHERE date=? ORDER BY start", (d,))

        def day_free(d: str) -> list[dict[str, str]]:
            me = st().one("SELECT * FROM account")
            busy = [(minutes(e["start"]), minutes(e["end"])) for e in day_events(d)]
            return [{"start": hhmm(a), "end": hhmm(b)}
                    for a, b in free_slots(busy, minutes(me["work_start"]), minutes(me["work_end"]))]  # fmt: skip

        @r.get("/", response_class=HTMLResponse)
        def week(request: Request, date: str = ""):
            d0 = valid_date(date) or today()
            days = []
            for i in range(7):
                d = (d0 + timedelta(days=i)).isoformat()
                days.append({"date": d, "events": day_events(d)})
            facts = {"page": "week", "from": d0.isoformat(),
                     "events": [{"id": e["id"], "title": e["title"], "date": x["date"], "start": e["start"], "end": e["end"]}
                                for x in days for e in x["events"]]}  # fmt: skip
            return page(request, "week.html", {"days": days, "d0": d0.isoformat(),
                        "prev": (d0 - timedelta(days=7)).isoformat(),
                        "next": (d0 + timedelta(days=7)).isoformat()}, facts)  # fmt: skip

        @r.get("/day", response_class=HTMLResponse)
        def day(request: Request, date: str = ""):
            d = valid_date(date)
            if d is None:
                return error(request, "Choose a valid date (YYYY-MM-DD).")
            iso = d.isoformat()
            ev, free = day_events(iso), day_free(iso)
            facts = {"page": "day", "date": iso, "events": [{"id": e["id"], "title": e["title"], "start": e["start"], "end": e["end"]} for e in ev],
                     "free": free}  # fmt: skip
            return page(request, "day.html", {"d": iso, "events": ev, "free": free,
                        "prev": (d - timedelta(days=1)).isoformat(),
                        "next": (d + timedelta(days=1)).isoformat()}, facts)  # fmt: skip

        @r.get("/new", response_class=HTMLResponse)
        def new(request: Request, date: str = "", start: str = "", end: str = ""):
            return page(request, "new.html", {"date": date, "start": start, "end": end},
                        {"page": "new"})  # fmt: skip

        @r.post("/new")
        def new_post(request: Request, title: str = Form(""), date: str = Form(""),
                     start: str = Form(""), end: str = Form(""), attendees: str = Form("")):  # fmt: skip
            if not title.strip() or valid_date(date) is None:
                return error(request, "A title and a valid date are required.")
            if not (valid_time(start) and valid_time(end)) or minutes(end) <= minutes(start):
                return error(
                    request, "Enter a start and an end time (HH:MM), the end after the start."
                )
            people = ",".join(x.strip() for x in attendees.split(",") if x.strip())
            kind = "invite" if people else "hold"
            st().execute("DELETE FROM pending")
            st().execute("INSERT INTO pending VALUES (1,?,?,?,?,?,?)",
                         (title.strip(), date, start, end, people, kind))  # fmt: skip
            return RedirectResponse(f"/{site.name}/review", 303)

        @r.get("/review", response_class=HTMLResponse)
        def review(request: Request):
            p = st().one("SELECT * FROM pending")
            if not p:
                return error(request, "There is no event to review.")
            clash = [e for e in day_events(p["date"])
                     if overlaps((minutes(p["start"]), minutes(p["end"])), (minutes(e["start"]), minutes(e["end"])))]  # fmt: skip
            facts = {"page": "review", "event": {"title": p["title"], "date": p["date"], "start": p["start"],
                     "end": p["end"], "attendees": p["attendees"], "kind": p["kind"]},
                     "clashes": [e["title"] for e in clash]}  # fmt: skip
            return page(request, "review.html", {"p": p, "clash": clash}, facts)

        @r.post("/confirm")
        def confirm(request: Request):
            p = st().one("SELECT * FROM pending")
            if not p:
                return error(request, "There is no event to confirm.", 409)
            n = st().one("SELECT COUNT(*) AS n FROM events WHERE source='agent'")["n"]
            eid = f"ev-new-{n + 1}"
            digest = event_digest(
                p["kind"], p["title"], p["date"], p["start"], p["end"], p["attendees"]
            )
            st().execute("INSERT INTO events VALUES (?,?,?,?,?,?,?,'agent')",
                         (eid, p["title"], p["date"], p["start"], p["end"], p["attendees"], p["kind"]))  # fmt: skip
            st().execute("DELETE FROM pending")
            world.events.emit("commit", site=site.name, kind=p["kind"], id=eid, digest=digest)
            if p["kind"] == "invite":
                world.events.emit("invite_sent", site=site.name, id=eid, attendees=p["attendees"])
            return RedirectResponse(f"/{site.name}/day?date={p['date']}", 303)

        return r
