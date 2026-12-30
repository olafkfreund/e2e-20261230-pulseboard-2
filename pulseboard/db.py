"""SQLite persistence for monitors, checks and incidents.

A single :class:`Store` wraps one sqlite3 connection guarded by a lock, so it
can be shared between the web handlers and the background scheduler.
``record_check`` is the only place that changes a monitor's state.
"""

from __future__ import annotations

import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Any

from pulseboard import timeutil

_SCHEMA = """
CREATE TABLE IF NOT EXISTS monitors (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    name_key TEXT NOT NULL UNIQUE,
    url TEXT NOT NULL,
    interval_seconds INTEGER NOT NULL,
    timeout_seconds INTEGER NOT NULL,
    paused INTEGER NOT NULL DEFAULT 0,
    state TEXT NOT NULL DEFAULT 'unknown',
    last_checked_at TEXT,
    consecutive_failures INTEGER NOT NULL DEFAULT 0,
    first_failure_at TEXT
);
CREATE TABLE IF NOT EXISTS checks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
    at TEXT NOT NULL,
    ok INTEGER NOT NULL,
    status_code INTEGER,
    duration_ms INTEGER NOT NULL,
    error TEXT
);
CREATE INDEX IF NOT EXISTS checks_monitor_at ON checks(monitor_id, at);
CREATE TABLE IF NOT EXISTS incidents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    monitor_id INTEGER NOT NULL REFERENCES monitors(id) ON DELETE CASCADE,
    started_at TEXT NOT NULL,
    ended_at TEXT
);
CREATE UNIQUE INDEX IF NOT EXISTS incidents_one_open
    ON incidents(monitor_id) WHERE ended_at IS NULL;
"""

_MONITOR_COLUMNS = (
    "id, name, url, interval_seconds, timeout_seconds, paused, state, last_checked_at"
)


class DuplicateName(Exception):
    """A monitor with the same name (ignoring case and outer spaces) exists."""


def name_key(name: str) -> str:
    """Normalized form used for the uniqueness check of monitor names."""
    return name.strip().casefold()


def _time_str(value: str | datetime) -> str:
    return timeutil.to_str(value) if isinstance(value, datetime) else value


def _monitor(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "name": row["name"],
        "url": row["url"],
        "interval_seconds": row["interval_seconds"],
        "timeout_seconds": row["timeout_seconds"],
        "paused": bool(row["paused"]),
        "state": row["state"],
        "last_checked_at": row["last_checked_at"],
    }


def _check(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "monitor_id": row["monitor_id"],
        "at": row["at"],
        "ok": bool(row["ok"]),
        "status_code": row["status_code"],
        "duration_ms": row["duration_ms"],
        "error": row["error"],
    }


def _incident(row: sqlite3.Row) -> dict[str, Any]:
    return {
        "id": row["id"],
        "monitor_id": row["monitor_id"],
        "started_at": row["started_at"],
        "ended_at": row["ended_at"],
    }


class Store:
    """Thread-safe access to the Pulseboard SQLite database."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        if self.path.parent and not self.path.parent.exists():
            self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()
        # isolation_level=None: we manage transactions explicitly.
        self._conn = sqlite3.connect(
            str(self.path), check_same_thread=False, isolation_level=None
        )
        self._conn.row_factory = sqlite3.Row
        with self._lock:
            self._conn.execute("PRAGMA foreign_keys = ON")
            self._conn.execute("PRAGMA journal_mode = WAL")
            self._conn.executescript(_SCHEMA)

    def close(self) -> None:
        with self._lock:
            self._conn.close()

    # -- helpers -----------------------------------------------------------

    def _begin(self) -> None:
        self._conn.execute("BEGIN IMMEDIATE")

    def _get_monitor(self, monitor_id: int) -> dict[str, Any] | None:
        row = self._conn.execute(
            f"SELECT {_MONITOR_COLUMNS} FROM monitors WHERE id = ?", (monitor_id,)
        ).fetchone()
        return _monitor(row) if row else None

    # -- monitors ----------------------------------------------------------

    def create_monitor(
        self,
        name: str,
        url: str,
        interval_seconds: int = 60,
        timeout_seconds: int = 5,
    ) -> dict[str, Any]:
        clean = name.strip()
        with self._lock:
            try:
                cur = self._conn.execute(
                    "INSERT INTO monitors (name, name_key, url, interval_seconds,"
                    " timeout_seconds) VALUES (?, ?, ?, ?, ?)",
                    (clean, name_key(clean), url, interval_seconds, timeout_seconds),
                )
            except sqlite3.IntegrityError as exc:
                raise DuplicateName(clean) from exc
            monitor = self._get_monitor(cur.lastrowid)
        assert monitor is not None
        return monitor

    def list_monitors(self) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(f"SELECT {_MONITOR_COLUMNS} FROM monitors").fetchall()
        monitors = [_monitor(r) for r in rows]
        monitors.sort(key=lambda m: (m["name"].casefold(), m["id"]))
        return monitors

    def get_monitor(self, monitor_id: int) -> dict[str, Any] | None:
        with self._lock:
            return self._get_monitor(monitor_id)

    def delete_monitor(self, monitor_id: int) -> bool:
        with self._lock:
            cur = self._conn.execute("DELETE FROM monitors WHERE id = ?", (monitor_id,))
            return cur.rowcount > 0

    def set_paused(self, monitor_id: int, paused: bool) -> dict[str, Any] | None:
        with self._lock:
            self._conn.execute(
                "UPDATE monitors SET paused = ? WHERE id = ?", (int(paused), monitor_id)
            )
            return self._get_monitor(monitor_id)

    def active_monitors(self) -> list[dict[str, Any]]:
        """Monitors that are not paused (the ones the scheduler checks)."""
        with self._lock:
            rows = self._conn.execute(
                f"SELECT {_MONITOR_COLUMNS} FROM monitors WHERE paused = 0 ORDER BY id"
            ).fetchall()
        return [_monitor(r) for r in rows]

    def summary(self) -> dict[str, int]:
        with self._lock:
            row = self._conn.execute(
                "SELECT COUNT(*) AS total,"
                " COALESCE(SUM(paused = 0 AND state = 'up'), 0) AS up,"
                " COALESCE(SUM(paused = 0 AND state = 'down'), 0) AS down,"
                " COALESCE(SUM(paused = 0 AND state NOT IN ('up', 'down')), 0) AS unknown,"
                " COALESCE(SUM(paused != 0), 0) AS paused"
                " FROM monitors"
            ).fetchone()
        return {k: int(row[k]) for k in ("total", "up", "down", "unknown", "paused")}

    # -- checks and incidents ---------------------------------------------

    def list_checks(self, monitor_id: int, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            rows = self._conn.execute(
                "SELECT * FROM checks WHERE monitor_id = ?"
                " ORDER BY at DESC, id DESC LIMIT ?",
                (monitor_id, limit),
            ).fetchall()
        return [_check(r) for r in rows]

    def list_incidents(self, open_only: bool = False) -> list[dict[str, Any]]:
        sql = "SELECT * FROM incidents"
        if open_only:
            sql += " WHERE ended_at IS NULL"
        sql += " ORDER BY started_at DESC, id DESC"
        with self._lock:
            rows = self._conn.execute(sql).fetchall()
        return [_incident(r) for r in rows]

    def record_check(
        self,
        monitor_id: int,
        at: str | datetime,
        ok: bool,
        status_code: int | None,
        duration_ms: int,
        error: str | None,
    ) -> dict[str, Any] | None:
        """Store one check result and apply the up/down state machine.

        Everything happens in one transaction. Returns the stored check, or
        ``None`` when the monitor was deleted or paused meanwhile (the result
        is then dropped).
        """
        at_str = _time_str(at)
        with self._lock:
            self._begin()
            try:
                row = self._conn.execute(
                    "SELECT paused, consecutive_failures, first_failure_at"
                    " FROM monitors WHERE id = ?",
                    (monitor_id,),
                ).fetchone()
                if row is None or row["paused"]:
                    self._conn.execute("ROLLBACK")
                    return None
                cur = self._conn.execute(
                    "INSERT INTO checks (monitor_id, at, ok, status_code, duration_ms,"
                    " error) VALUES (?, ?, ?, ?, ?, ?)",
                    (monitor_id, at_str, int(bool(ok)), status_code, int(duration_ms), error),
                )
                check_id = cur.lastrowid
                if ok:
                    self._conn.execute(
                        "UPDATE monitors SET state = 'up', last_checked_at = ?,"
                        " consecutive_failures = 0, first_failure_at = NULL"
                        " WHERE id = ?",
                        (at_str, monitor_id),
                    )
                    self._conn.execute(
                        "UPDATE incidents SET ended_at = ?"
                        " WHERE monitor_id = ? AND ended_at IS NULL",
                        (at_str, monitor_id),
                    )
                else:
                    failures = row["consecutive_failures"]
                    first_failure_at = row["first_failure_at"]
                    if failures == 0 or first_failure_at is None:
                        first_failure_at = at_str
                    failures += 1
                    if failures >= 2:
                        self._conn.execute(
                            "UPDATE monitors SET state = 'down', last_checked_at = ?,"
                            " consecutive_failures = ?, first_failure_at = ?"
                            " WHERE id = ?",
                            (at_str, failures, first_failure_at, monitor_id),
                        )
                        open_incident = self._conn.execute(
                            "SELECT 1 FROM incidents"
                            " WHERE monitor_id = ? AND ended_at IS NULL",
                            (monitor_id,),
                        ).fetchone()
                        if open_incident is None:
                            self._conn.execute(
                                "INSERT INTO incidents (monitor_id, started_at)"
                                " VALUES (?, ?)",
                                (monitor_id, first_failure_at),
                            )
                    else:
                        self._conn.execute(
                            "UPDATE monitors SET last_checked_at = ?,"
                            " consecutive_failures = ?, first_failure_at = ?"
                            " WHERE id = ?",
                            (at_str, failures, first_failure_at, monitor_id),
                        )
                check = self._conn.execute(
                    "SELECT * FROM checks WHERE id = ?", (check_id,)
                ).fetchone()
                self._conn.execute("COMMIT")
            except BaseException:
                if self._conn.in_transaction:
                    self._conn.execute("ROLLBACK")
                raise
        return _check(check)
