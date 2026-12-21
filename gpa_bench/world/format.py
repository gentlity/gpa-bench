"""Human date and time formats shared by the mock sites."""

from __future__ import annotations

from datetime import date, datetime, timedelta


def day(value: str | date | datetime) -> str:
    """``2027-01-04`` -> ``4 Jan 2027``."""
    d = datetime.fromisoformat(value) if isinstance(value, str) else value
    return f"{d.day} {d:%b %Y}"


def dayw(value: str | date | datetime) -> str:
    """``2027-01-04`` -> ``Mon 4 Jan 2027`` (weekday shown, as real booking pages do)."""
    d = datetime.fromisoformat(value) if isinstance(value, str) else value
    return f"{d:%a} {d.day} {d:%b %Y}"


def when(value: str | datetime) -> str:
    """``2027-01-04T09:00+05:30`` -> ``4 Jan 2027, 9:00 AM``."""
    d = datetime.fromisoformat(value) if isinstance(value, str) else value
    hour = d.hour % 12 or 12
    return f"{d.day} {d:%b %Y}, {hour}:{d.minute:02d} {'AM' if d.hour < 12 else 'PM'}"


def plus_days(value: str, days: int) -> str:
    """The date ``days`` after an ISO timestamp, as ``day()``."""
    return day(datetime.fromisoformat(value) + timedelta(days=days))
