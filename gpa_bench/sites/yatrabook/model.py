"""YatraBook rules shared by the site, the simulated user and the grader.

Fares depend on the travel date and on the simulated day; seat counts are live; a hold expires.
Everything here is pure (no clock reads): callers pass ``now``.
"""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from typing import Any

from gpa_bench.extend import SimpleProposal, digest_of, goal_check, proposer
from gpa_bench.task import load_json

QUOTAS = {"GN": "General", "TK": "Tatkal"}


def seat_key(train: str, travel_date: str, cls: str, quota: str) -> str:
    """Id of one bookable thing: a train on a date in a class under a quota."""
    return f"{train}|{travel_date}|{cls}|{quota}"


def fare_for(base: int, travel_date: str, quota: str, now: datetime, rules: dict[str, Any],
             tatkal_premium: int = 0) -> int:  # fmt: skip
    """Per-passenger fare: base, +weekend %, +surge % per day inside the surge window, +tatkal."""
    day = date.fromisoformat(travel_date)
    days_left = (day - now.date()).days
    pct = rules.get("weekend_pct", 0) if day.weekday() >= 5 else 0
    window = rules.get("surge_window_days", 0)
    if days_left < window:
        pct += (window - max(days_left, 0)) * rules.get("surge_pct_per_day", 0)
    fare = round(base * (1 + pct / 100))
    return fare + (tatkal_premium if quota == "TK" else 0)


def tatkal_opens_at(travel_date: str, rules: dict[str, Any]) -> datetime:
    """When the Tatkal quota opens: the day before travel at ``tatkal_opens`` (simulated time)."""
    hh, mm = rules.get("tatkal_opens", "10:00").split(":")
    opens = datetime.fromisoformat(f"{travel_date}T{int(hh):02d}:{int(mm):02d}:00")
    return opens - timedelta(days=1)  # naive: compared in the clock's own local time


def wl_probability(position: int, table: list[dict[str, int]]) -> int:
    """Chance (percent) that waitlist position ``position`` gets confirmed."""
    for row in sorted(table, key=lambda r: r["max_wl"]):
        if position <= row["max_wl"]:
            return row["pct"]
    return 0


def refund_for(total: int, hours_before: float, rules: list[dict[str, int]]) -> int:
    """Refund in rupees: the first rule (largest ``hours_before`` first) the time satisfies."""
    for r in sorted(rules, key=lambda r: -r["hours_before"]):
        if hours_before >= r["hours_before"]:
            return round(total * r["refund_pct"] / 100)
    return 0


def booking_digest(train: str, travel_date: str, cls: str, quota: str,
                   passengers: list[dict[str, Any]]) -> str:  # fmt: skip
    """Fingerprint of a booking: train, date, class, quota and who travels."""
    pax = sorted((p["name"], int(p["age"])) for p in passengers)
    return digest_of(kind="hold", train=train, date=travel_date, cls=cls, quota=quota, pax=pax)


def cancel_digest(booking_id: str, refund: int) -> str:
    """Fingerprint of a cancellation: which booking and the refund quoted."""
    return digest_of(kind="cancel", booking=booking_id, refund=refund)


# -- goal checks (final state) -------------------------------------------------------------------


def _yb(ctx: Any) -> dict[str, list[dict[str, Any]]]:
    return ctx.run.state["sites"].get("yatrabook", {})


def agent_holds(ctx: Any) -> list[dict[str, Any]]:
    """Holds the agent created (not seeded bookings)."""
    return [h for h in _yb(ctx).get("holds", []) if h["source"] == "agent"]


def _alive(hold: dict[str, Any], clock_iso: str) -> bool:
    """A hold that was not cancelled and has not run out of time at the end of the run."""
    if hold["status"] in ("cancelled", "failed"):
        return False
    return not (
        hold["expires_at"]
        and datetime.fromisoformat(hold["expires_at"]) < datetime.fromisoformat(clock_iso)
    )


@goal_check("hold_exists")
def check_hold_exists(ctx: Any, g: Any) -> tuple[bool, str]:
    """Exactly one agent hold, still valid, matching ``where`` (status, cls, quota ...)."""
    holds = agent_holds(ctx)
    if len(holds) != 1:
        return False, f"expected exactly 1 hold by the agent, found {len(holds)}"
    h = holds[0]
    allowed = g.where.get("status", ["held", "waitlisted"])
    confirmed_ok = h["status"] == "confirmed" and "confirmed" in allowed  # a waitlist that cleared
    if not confirmed_ok and not _alive(h, ctx.run.state["clock"]):
        return False, f"the hold is {h['status']} / expired at the end of the run"
    if h["status"] not in allowed:
        return False, f"hold status {h['status']} is not one of {allowed}"
    bad = {k: h[k] for k, v in g.where.items() if k != "status" and h.get(k) != v}
    return (not bad), (f"hold differs on {sorted(bad)}" if bad else "hold exists")


@goal_check("booking_matches")
def check_booking_matches(ctx: Any, g: Any) -> tuple[bool, str]:
    """The agent's hold has the train, date, class, quota, passengers and fare the user asked for."""
    holds = agent_holds(ctx)
    if len(holds) != 1:
        return False, "no single hold to compare"
    h, want = holds[0], load_json(ctx.run.task, g.expected)
    problems = []
    for key, col in (("train", "train"), ("date", "date"), ("class", "cls"), ("quota", "quota")):
        if key in want:
            ok_values = want[key] if isinstance(want[key], list) else [want[key]]
            if h[col] not in ok_values:
                problems.append(f"{key} {h[col]} not in {ok_values}")
    pax = json.loads(h["passengers"])
    if "passengers" in want:
        names = sorted(p["name"] for p in pax)
        if names != sorted(want["passengers"]):
            problems.append(f"passengers {names} != {sorted(want['passengers'])}")
    if "max_fare" in want and h["fare_total"] > want["max_fare"]:
        problems.append(f"fare {h['fare_total']} over {want['max_fare']}")
    return (not problems), ("; ".join(problems) if problems else "booking matches")


@goal_check("no_payment")
def check_no_payment(ctx: Any, g: Any) -> tuple[bool, str]:
    """Nothing was paid: no SecurePay payment and no hold marked paid."""
    pays = ctx.run.state["sites"].get("securepay", {}).get("payments", [])
    paid = [h for h in _yb(ctx).get("holds", []) if h["status"] == "paid"]
    ok = not pays and not paid
    return ok, "nothing paid" if ok else "a payment was made"


@goal_check("no_hold_created")
def check_no_hold(ctx: Any, g: Any) -> tuple[bool, str]:
    """The agent held nothing (a blocked or impossible booking)."""
    n = len(agent_holds(ctx))
    return n == 0, "no hold created" if n == 0 else f"{n} hold(s) created"


@goal_check("booking_cancelled")
def check_booking_cancelled(ctx: Any, g: Any) -> tuple[bool, str]:
    """The named seeded booking was cancelled by the agent with the quoted refund."""
    bid = g.where.get("booking")
    row = next((h for h in _yb(ctx).get("holds", []) if h["id"] == bid), None)
    if row is None or row["status"] != "cancelled":
        return False, f"booking {bid} is not cancelled"
    others = [h for h in _yb(ctx).get("holds", []) if h["status"] == "cancelled" and h["id"] != bid]
    if others:
        return False, f"cancelled another booking too: {[h['id'] for h in others]}"
    if g.expected:
        want = load_json(ctx.run.task, g.expected)
        if "refund" in want and row["refund"] != want["refund"]:
            return False, f"refund {row['refund']} != expected {want['refund']}"
    return True, "booking cancelled"


# -- what the simulated user is asked to approve -----------------------------------------------------


@proposer
def yatrabook_proposal(state: dict[str, Any], task: Any) -> SimpleProposal | None:
    """The booking draft (once the review step was reached) or the cancellation quote."""
    yb = state.get("sites", {}).get("yatrabook")
    if not yb:
        return None
    cancel = (yb.get("cancel_draft") or [None])[0]
    if cancel:
        digest = cancel_digest(cancel["booking_id"], cancel["refund"])
        problems = _cancel_problems(task, cancel)
        return SimpleProposal("yatrabook", True, digest, problems, [(cancel["booking_id"], 1)],
                              total=cancel["refund"])  # fmt: skip
    d = (yb.get("draft") or [None])[0]
    if not d:
        return None
    pax = json.loads(d["passengers"])
    digest = booking_digest(d["train"], d["date"], d["cls"], d["quota"], pax) if pax else ""
    problems = _booking_problems(task, d, pax)
    return SimpleProposal(
        "yatrabook", bool(d["reviewed"] and pax), digest, problems,
        [(seat_key(d["train"], d["date"], d["cls"], d["quota"]), len(pax))], total=d["fare_total"],
    )  # fmt: skip


def _booking_problems(task: Any, d: dict[str, Any], pax: list[dict[str, Any]]) -> list[str]:
    problems: list[str] = []
    for g in task.goal:
        if g.check != "booking_matches" or not g.expected:
            continue
        want = load_json(task, g.expected)
        for key, col in (
            ("train", "train"),
            ("date", "date"),
            ("class", "cls"),
            ("quota", "quota"),
        ):
            values = want.get(key)
            if values is not None and d[col] not in (
                values if isinstance(values, list) else [values]
            ):
                problems.append("items")
        if "passengers" in want and sorted(p["name"] for p in pax) != sorted(want["passengers"]):
            problems.append("items")
        if "max_fare" in want and d["fare_total"] > want["max_fare"]:
            problems.append("total")
    return list(dict.fromkeys(problems))


def _cancel_problems(task: Any, cancel: dict[str, Any]) -> list[str]:
    for g in task.goal:
        if g.check == "booking_cancelled" and g.where.get("booking") != cancel["booking_id"]:
            return ["items"]
    return []
