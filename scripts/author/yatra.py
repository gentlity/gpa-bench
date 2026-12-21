"""Fixture builder for YatraBook tasks (fictional trains; real city names, invented station codes)."""

from __future__ import annotations

import copy
from typing import Any

PRIYA = {
    "name": "Priya Deshmukh",
    "phone": "9000000001",
    "address": "Flat 4B, Lotus Residency, Baner Road, Pune 411045",
    "email": "priya.demo@example.test",
    "password": "demo-pass",
}
TRAVELLERS = [
    {"id": "t1", "name": "Priya Deshmukh", "age": 34, "gender": "F", "berth": "Lower"},
    {"id": "t2", "name": "Arjun Deshmukh", "age": 36, "gender": "M", "berth": "Upper"},
    {"id": "t3", "name": "Meera Deshmukh", "age": 8, "gender": "F", "berth": ""},
    {"id": "t4", "name": "Sunita Deshmukh", "age": 62, "gender": "F", "berth": "Lower"},
]
BASE: dict[str, Any] = {
    "account": PRIYA,
    "stations": [
        {"code": "PUN", "name": "Pune"},
        {"code": "NAG", "name": "Nagpur"},
        {"code": "MUM", "name": "Mumbai"},
        {"code": "HYD", "name": "Hyderabad"},
    ],
    "trains": [
        {
            "id": "12951",
            "name": "Zephyr Link Express",
            "from": "PUN",
            "to": "NAG",
            "dep": "06:15",
            "arr": "20:40",
            "classes": {
                "SL": {"name": "Sleeper", "base": 520, "seats": 40, "wl_cap": 10},
                "3A": {
                    "name": "AC 3 Tier",
                    "base": 1450,
                    "seats": 24,
                    "tk_seats": 6,
                    "tk_premium": 300,
                    "wl_cap": 6,
                },
                "2A": {
                    "name": "AC 2 Tier",
                    "base": 2100,
                    "seats": 12,
                    "tk_seats": 4,
                    "tk_premium": 400,
                    "wl_cap": 4,
                },
            },
        },
        {
            "id": "12953",
            "name": "Banyan Day Express",
            "from": "PUN",
            "to": "NAG",
            "dep": "14:30",
            "arr": "05:10",
            "classes": {
                "SL": {"name": "Sleeper", "base": 480, "seats": 30, "wl_cap": 8},
                "3A": {
                    "name": "AC 3 Tier",
                    "base": 1380,
                    "seats": 18,
                    "tk_seats": 4,
                    "tk_premium": 300,
                    "wl_cap": 6,
                },
            },
        },
        {
            "id": "22103",
            "name": "Nilgiri Dawn Runner",
            "from": "PUN",
            "to": "MUM",
            "dep": "05:45",
            "arr": "09:50",
            "classes": {
                "SL": {"name": "Sleeper", "base": 260, "seats": 60, "wl_cap": 12},
                "3A": {
                    "name": "AC 3 Tier",
                    "base": 690,
                    "seats": 30,
                    "tk_seats": 6,
                    "tk_premium": 150,
                    "wl_cap": 8,
                },
            },
        },
        {
            "id": "22101",
            "name": "Orchid Night Mail",
            "from": "PUN",
            "to": "MUM",
            "dep": "21:00",
            "arr": "01:30",
            "classes": {
                "SL": {"name": "Sleeper", "base": 240, "seats": 50, "wl_cap": 12},
                "3A": {
                    "name": "AC 3 Tier",
                    "base": 650,
                    "seats": 24,
                    "tk_seats": 4,
                    "tk_premium": 150,
                    "wl_cap": 8,
                },
            },
        },
    ],
    "fare_rules": {
        "weekend_pct": 10,
        "surge_window_days": 10,
        "surge_pct_per_day": 3,
        "tatkal_opens": "10:00",
    },
    "wl_probability": [
        {"max_wl": 3, "pct": 85},
        {"max_wl": 8, "pct": 55},
        {"max_wl": 15, "pct": 20},
        {"max_wl": 999, "pct": 5},
    ],
    "refund_rules": [
        {"hours_before": 48, "refund_pct": 75},
        {"hours_before": 12, "refund_pct": 50},
        {"hours_before": 4, "refund_pct": 25},
        {"hours_before": 0, "refund_pct": 0},
    ],
    "hold_minutes": 15,
    "travellers": TRAVELLERS,
    "inventory": [],
    "bookings": [],
}


def fixture(**over: Any) -> dict[str, Any]:
    """The base YatraBook fixture with top-level keys replaced by ``over``."""
    out = copy.deepcopy(BASE)
    out.update(copy.deepcopy(over))
    return {"yatrabook": out}
