"""SQLite storage.

The tracker daemon writes and the dashboard reads at the same time, so the
database runs in WAL mode with a generous busy timeout.
"""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Iterable

from screentracker.exceptions import DatabaseError
from screentracker.paths import database_file, ensure_directories

SCHEMA_VERSION = 1

SCHEMA = """
CREATE TABLE IF NOT EXISTS activity (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    start_ts REAL NOT NULL,
    end_ts   REAL NOT NULL,
    app      TEXT NOT NULL,
    app_id   TEXT NOT NULL DEFAULT '',
    title    TEXT NOT NULL DEFAULT '',
    state    TEXT NOT NULL CHECK (state IN ('active', 'idle'))
);
CREATE INDEX IF NOT EXISTS idx_activity_start ON activity(start_ts);
CREATE INDEX IF NOT EXISTS idx_activity_end ON activity(end_ts);

CREATE TABLE IF NOT EXISTS app_runtime (
    day     TEXT NOT NULL,
    app     TEXT NOT NULL,
    seconds REAL NOT NULL DEFAULT 0,
    PRIMARY KEY (day, app)
);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


@dataclass(frozen=True)
class Activity:
    id: int
    start: float
    end: float
    app: str
    app_id: str
    title: str
    state: str

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


class Database:
    def __init__(self, path: Path | str | None = None):
        if path is None:
            ensure_directories()
            path = database_file()
        self.path = Path(path) if str(path) != ":memory:" else path
        try:
            self.conn = sqlite3.connect(str(self.path), timeout=15.0)
            self.conn.row_factory = sqlite3.Row
            self.conn.execute("PRAGMA journal_mode=WAL")
            self.conn.execute("PRAGMA synchronous=NORMAL")
            self.conn.execute("PRAGMA foreign_keys=ON")
            self._migrate()
        except sqlite3.Error as exc:
            raise DatabaseError(f"Cannot open database {self.path}: {exc}") from exc

    # ------------------------------------------------------------------ setup
    def _migrate(self) -> None:
        with self.conn:
            self.conn.executescript(SCHEMA)
            row = self.conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
            if row is None:
                self.conn.execute(
                    "INSERT INTO meta(key, value) VALUES('schema_version', ?)", (str(SCHEMA_VERSION),)
                )

    def close(self) -> None:
        try:
            self.conn.close()
        except sqlite3.Error:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()

    # --------------------------------------------------------------- writing
    def insert_activity(
        self, start: float, end: float, app: str, app_id: str, title: str, state: str
    ) -> int:
        with self.conn:
            cur = self.conn.execute(
                "INSERT INTO activity(start_ts, end_ts, app, app_id, title, state)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (start, end, app, app_id, title, state),
            )
        return int(cur.lastrowid)

    def update_activity_end(self, activity_id: int, end: float) -> None:
        with self.conn:
            self.conn.execute("UPDATE activity SET end_ts=? WHERE id=?", (end, activity_id))

    def insert_many(self, rows: Iterable[tuple]) -> None:
        """Bulk insert ``(start, end, app, app_id, title, state)`` tuples."""
        with self.conn:
            self.conn.executemany(
                "INSERT INTO activity(start_ts, end_ts, app, app_id, title, state)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                rows,
            )

    def add_runtime(self, day: str, seconds_by_app: dict[str, float]) -> None:
        if not seconds_by_app:
            return
        with self.conn:
            self.conn.executemany(
                "INSERT INTO app_runtime(day, app, seconds) VALUES (?, ?, ?)"
                " ON CONFLICT(day, app) DO UPDATE SET seconds = seconds + excluded.seconds",
                [(day, app, secs) for app, secs in seconds_by_app.items()],
            )

    def set_meta(self, key: str, value: str) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO meta(key, value) VALUES (?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )

    def get_meta(self, key: str, default: str | None = None) -> str | None:
        row = self.conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
        return row["value"] if row else default

    def heartbeat(self, backend: str, state: str) -> None:
        with self.conn:
            self.conn.executemany(
                "INSERT INTO meta(key, value) VALUES (?, ?)"
                " ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                [("heartbeat", str(time.time())), ("backend", backend), ("tracker_state", state)],
            )

    # ---------------------------------------------------------- focus blocks
    def start_focus(self, minutes: int) -> float:
        now = time.time()
        with self.conn:
            self.conn.executemany(
                "INSERT INTO meta(key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                [("focus_start", str(now)), ("focus_end", str(now + minutes * 60))],
            )
        return now + minutes * 60

    def stop_focus(self) -> None:
        """End early; the tracker sends the recap on its next sample."""
        if self.focus_remaining() > 0:
            self.set_meta("focus_end", str(time.time()))

    def focus_remaining(self) -> float:
        try:
            return max(0.0, float(self.get_meta("focus_end", "") or 0) - time.time())
        except ValueError:
            return 0.0

    # --------------------------------------------------------------- reading
    def fetch_activity(self, start: float, end: float, state: str | None = None) -> list[Activity]:
        """Every row overlapping ``[start, end)`` (not clipped)."""
        sql = (
            "SELECT id, start_ts, end_ts, app, app_id, title, state FROM activity"
            " WHERE start_ts < ? AND end_ts > ?"
        )
        params: list = [end, start]
        if state:
            sql += " AND state = ?"
            params.append(state)
        sql += " ORDER BY start_ts"
        return [
            Activity(r[0], r[1], r[2], r[3], r[4], r[5], r[6])
            for r in self.conn.execute(sql, params)
        ]

    def runtime(self, first_day: str, last_day: str) -> dict[str, float]:
        rows = self.conn.execute(
            "SELECT app, SUM(seconds) AS s FROM app_runtime WHERE day BETWEEN ? AND ?"
            " GROUP BY app ORDER BY s DESC",
            (first_day, last_day),
        )
        return {r["app"]: r["s"] for r in rows}

    def active_days(self, first: date, last: date) -> set[date]:
        """Local days from ``first`` to ``last`` on which some active time started."""
        from screentracker.common.timeutil import range_bounds

        rows = self.conn.execute(
            "SELECT DISTINCT date(start_ts, 'unixepoch', 'localtime') FROM activity"
            " WHERE state='active' AND start_ts >= ? AND start_ts < ?",
            range_bounds(first, last),
        )
        return {date.fromisoformat(r[0]) for r in rows}

    def known_apps(self) -> list[tuple[str, str, float]]:
        """``(app, app_id, active seconds)`` for every app ever seen."""
        rows = self.conn.execute(
            "SELECT app, MAX(app_id) AS app_id, SUM(end_ts - start_ts) AS secs FROM activity"
            " WHERE state='active' GROUP BY app ORDER BY secs DESC"
        )
        return [(r["app"], r["app_id"] or "", r["secs"] or 0.0) for r in rows]

    def time_span(self) -> tuple[float | None, float | None]:
        row = self.conn.execute("SELECT MIN(start_ts), MAX(end_ts) FROM activity").fetchone()
        return row[0], row[1]

    def row_count(self) -> int:
        return int(self.conn.execute("SELECT COUNT(*) FROM activity").fetchone()[0])

    # -------------------------------------------------------------- deleting
    def delete_range(self, start: float, end: float) -> int:
        """Remove activity inside ``[start, end)``; rows crossing the edges are trimmed."""
        with self.conn:
            cur = self.conn.execute(
                "DELETE FROM activity WHERE start_ts >= ? AND end_ts <= ?", (start, end)
            )
            removed = cur.rowcount
            # a row covering the whole range is split into the parts before and after it
            self.conn.execute(
                "INSERT INTO activity(start_ts, end_ts, app, app_id, title, state)"
                " SELECT ?, end_ts, app, app_id, title, state FROM activity WHERE start_ts < ? AND end_ts > ?",
                (end, start, end),
            )
            self.conn.execute(
                "UPDATE activity SET end_ts=? WHERE start_ts < ? AND end_ts > ?", (start, start, end)
            )
            self.conn.execute(
                "UPDATE activity SET end_ts=? WHERE start_ts < ? AND end_ts > ? AND end_ts <= ?",
                (start, start, start, end),
            )
            self.conn.execute(
                "UPDATE activity SET start_ts=? WHERE start_ts >= ? AND start_ts < ? AND end_ts > ?",
                (end, start, end, end),
            )
        return removed

    def purge_before(self, ts: float) -> int:
        from screentracker.common.timeutil import day_of

        with self.conn:
            cur = self.conn.execute("DELETE FROM activity WHERE end_ts <= ?", (ts,))
            self.conn.execute(
                "DELETE FROM app_runtime WHERE day < ?", (day_of(ts).isoformat(),)
            )
        return cur.rowcount

    def delete_all(self) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM activity")
            self.conn.execute("DELETE FROM app_runtime")
        self.conn.execute("VACUUM")
