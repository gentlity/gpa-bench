"""Per-site SQLite state, built fresh from the seed and fixture JSON for every run."""

from __future__ import annotations

import sqlite3
import threading
from typing import Any


class SiteState:
    """An in-memory SQLite database for one site, safe to share between request threads."""

    def __init__(self) -> None:
        self.conn = sqlite3.connect(":memory:", check_same_thread=False, isolation_level=None)
        self.conn.row_factory = sqlite3.Row
        self.lock = threading.RLock()

    def script(self, sql: str) -> None:
        """Run a multi-statement SQL script (schema)."""
        with self.lock:
            self.conn.executescript(sql)

    def execute(self, sql: str, params: tuple[Any, ...] | dict[str, Any] = ()) -> int:
        """Run one write statement; returns the last inserted row id."""
        with self.lock:
            return self.conn.execute(sql, params).lastrowid or 0

    def query(
        self, sql: str, params: tuple[Any, ...] | dict[str, Any] = ()
    ) -> list[dict[str, Any]]:
        """Run a read statement and return rows as dicts."""
        with self.lock:
            return [dict(r) for r in self.conn.execute(sql, params).fetchall()]

    def one(self, sql: str, params: tuple[Any, ...] | dict[str, Any] = ()) -> dict[str, Any] | None:
        """Return the first row of a read statement, or ``None``."""
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def dump(self) -> dict[str, list[dict[str, Any]]]:
        """Every table as a list of row dicts, in insertion order."""
        with self.lock:
            names = [
                r["name"]
                for r in self.conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
                    " ORDER BY name"
                )
            ]
            return {
                n: [dict(r) for r in self.conn.execute(f'SELECT * FROM "{n}" ORDER BY rowid')]
                for n in names
            }
