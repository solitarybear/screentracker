"""Turns raw activity rows into reports."""

from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from screentracker.common.timeutil import day_bounds, day_of, days_between, range_bounds
from screentracker.database import Activity, Database

from .categories import Categorizer

FOCUS_GAP = 60.0  # seconds of other activity tolerated inside a focus streak


@dataclass(frozen=True)
class Segment:
    start: float
    end: float
    app: str
    app_id: str
    title: str
    state: str
    category: str

    @property
    def duration(self) -> float:
        return self.end - self.start


@dataclass
class Summary:
    first_day: date
    last_day: date
    active: float = 0.0
    idle: float = 0.0
    productive: float = 0.0
    neutral: float = 0.0
    distracting: float = 0.0
    first_ts: float | None = None
    last_ts: float | None = None
    switches: int = 0
    sessions: int = 0
    longest_focus: float = 0.0
    longest_focus_category: str = ""
    days_with_data: int = 0

    @property
    def screen_on(self) -> float:
        return self.active + self.idle

    @property
    def productive_share(self) -> float:
        return 100.0 * self.productive / self.active if self.active else 0.0

    @property
    def distracting_share(self) -> float:
        return 100.0 * self.distracting / self.active if self.active else 0.0

    @property
    def daily_average(self) -> float:
        return self.active / self.days_with_data if self.days_with_data else 0.0


@dataclass
class AppUsage:
    app: str
    category: str
    seconds: float
    share: float = 0.0
    runtime: float = 0.0
    color: str = "#94a3b8"


@dataclass
class CategoryUsage:
    category: str
    seconds: float
    share: float
    color: str
    kind: str


@dataclass
class DayTotal:
    day: date
    active: float = 0.0
    idle: float = 0.0
    by_category: dict[str, float] = field(default_factory=dict)
    productive: float = 0.0
    distracting: float = 0.0


@dataclass
class Block:
    start: float
    end: float
    app: str
    title: str
    category: str
    state: str
    color: str

    @property
    def duration(self) -> float:
        return self.end - self.start


class Analytics:
    def __init__(self, db: Database, settings: dict):
        self.db = db
        self.settings = settings
        self.cat = Categorizer(settings)
        self.extra: list[Activity] = []  # in-memory rows not yet flushed (daemon)

    # ----------------------------------------------------------- primitives
    def segments(self, start: float, end: float, state: str | None = None) -> list[Segment]:
        """Activity clipped to ``[start, end)``, categorised."""
        rows = self.db.fetch_activity(start, end, state)
        if self.extra:
            replaced = {r.id for r in self.extra if r.id >= 0}
            rows = [r for r in rows if r.id not in replaced] + [
                r for r in self.extra
                if r.start < end and r.end > start and (state is None or r.state == state)
            ]
        out = []
        for r in rows:
            s, e = max(r.start, start), min(r.end, end)
            if e <= s:
                continue
            out.append(Segment(s, e, r.app, r.app_id, r.title, r.state,
                               self.cat.categorize(r.app, r.app_id, r.title)))
        out.sort(key=lambda x: x.start)
        return out

    def _range(self, first: date, last: date | None) -> tuple[float, float]:
        return range_bounds(first, last or first)

    # -------------------------------------------------------------- summary
    def summary(self, first: date, last: date | None = None) -> Summary:
        last = last or first
        start, end = self._range(first, last)
        segs = self.segments(start, end)
        summ = Summary(first, last)
        days = set()
        prev_app = None
        prev_end = None
        idle_timeout = float(self.settings.get("idle_timeout", 300))
        for s in segs:
            if s.state == "idle":
                summ.idle += s.duration
                continue
            summ.active += s.duration
            days.add(day_of(s.start))
            kind = self.cat.category_type(s.category)
            setattr(summ, kind, getattr(summ, kind) + s.duration)
            summ.first_ts = s.start if summ.first_ts is None else summ.first_ts
            summ.last_ts = s.end
            if prev_app is not None and s.app != prev_app and s.start - prev_end < idle_timeout:
                summ.switches += 1
            if prev_end is None or s.start - prev_end >= idle_timeout:
                summ.sessions += 1
            prev_app, prev_end = s.app, s.end
        summ.days_with_data = len(days)
        streak = self._longest_focus(segs)
        if streak:
            summ.longest_focus, summ.longest_focus_category = streak
        return summ

    def _longest_focus(self, segs: list[Segment]) -> tuple[float, str] | None:
        best: tuple[float, str] | None = None
        cur_cat, cur_start, cur_end = None, 0.0, 0.0
        for s in segs:
            if s.state != "active":
                continue
            if s.category == cur_cat and s.start - cur_end <= FOCUS_GAP:
                cur_end = s.end
            else:
                if cur_cat is not None and (best is None or cur_end - cur_start > best[0]):
                    best = (cur_end - cur_start, cur_cat)
                cur_cat, cur_start, cur_end = s.category, s.start, s.end
        if cur_cat is not None and (best is None or cur_end - cur_start > best[0]):
            best = (cur_end - cur_start, cur_cat)
        return best

    # ------------------------------------------------------------ breakdowns
    def by_app(self, first: date, last: date | None = None, limit: int | None = None) -> list[AppUsage]:
        start, end = self._range(first, last)
        totals: dict[str, float] = defaultdict(float)
        cats: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        for s in self.segments(start, end, "active"):
            totals[s.app] += s.duration
            cats[s.app][s.category] += s.duration
        grand = sum(totals.values()) or 1.0
        runtime = self.db.runtime((first).isoformat(), (last or first).isoformat())
        out = []
        for app, secs in sorted(totals.items(), key=lambda kv: -kv[1]):
            cat = max(cats[app].items(), key=lambda kv: kv[1])[0]
            out.append(AppUsage(app, cat, secs, 100.0 * secs / grand,
                                max(runtime.get(app, 0.0), secs), self.cat.color(cat)))
        return out[:limit] if limit else out

    def by_category(self, first: date, last: date | None = None) -> list[CategoryUsage]:
        start, end = self._range(first, last)
        totals: dict[str, float] = defaultdict(float)
        for s in self.segments(start, end, "active"):
            totals[s.category] += s.duration
        grand = sum(totals.values()) or 1.0
        return [
            CategoryUsage(c, v, 100.0 * v / grand, self.cat.color(c), self.cat.category_type(c))
            for c, v in sorted(totals.items(), key=lambda kv: -kv[1])
        ]

    def by_title(self, first: date, last: date | None = None, app: str | None = None,
                 limit: int = 50) -> list[tuple[str, str, float, str]]:
        """``(title, app, seconds, category)`` sorted by time."""
        start, end = self._range(first, last)
        totals: dict[tuple[str, str], float] = defaultdict(float)
        cats: dict[tuple[str, str], str] = {}
        for s in self.segments(start, end, "active"):
            if app and s.app != app:
                continue
            key = (s.title or "(no title)", s.app)
            totals[key] += s.duration
            cats[key] = s.category
        rows = sorted(totals.items(), key=lambda kv: -kv[1])[:limit]
        return [(t, a, secs, cats[(t, a)]) for (t, a), secs in rows]

    def hourly(self, day: date) -> list[dict[str, float]]:
        """24 buckets of ``{category: active seconds}`` (plus ``_idle``)."""
        start, end = day_bounds(day)
        buckets: list[dict[str, float]] = [defaultdict(float) for _ in range(24)]
        for s in self.segments(start, end):
            t = s.start
            while t < s.end:
                dt = datetime.fromtimestamp(t)
                hour_end = (dt.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)).timestamp()
                chunk_end = min(hour_end, s.end)
                key = "_idle" if s.state == "idle" else s.category
                buckets[dt.hour][key] += chunk_end - t
                t = chunk_end
        return [dict(b) for b in buckets]

    def daily_totals(self, first: date, last: date) -> list[DayTotal]:
        start, end = range_bounds(first, last)
        days = {d: DayTotal(d) for d in days_between(first, last)}
        for s in self.segments(start, end):
            # split at midnight
            t = s.start
            while t < s.end:
                d = day_of(t)
                d_end = min(day_bounds(d)[1], s.end)
                total = days.get(d)
                if total is not None:
                    dur = d_end - t
                    if s.state == "idle":
                        total.idle += dur
                    else:
                        total.active += dur
                        total.by_category[s.category] = total.by_category.get(s.category, 0.0) + dur
                        kind = self.cat.category_type(s.category)
                        if kind == "productive":
                            total.productive += dur
                        elif kind == "distracting":
                            total.distracting += dur
                t = d_end
        return list(days.values())

    def timeline(self, day: date, merge_gap: float = 5.0) -> list[Block]:
        """Merged blocks for drawing: consecutive same-app segments join up."""
        start, end = day_bounds(day)
        blocks: list[Block] = []
        for s in self.segments(start, end):
            last = blocks[-1] if blocks else None
            if last and last.app == s.app and last.state == s.state and s.start - last.end <= merge_gap:
                last.end = max(last.end, s.end)
                if s.duration > 0 and s.title:
                    last.title = s.title
                continue
            blocks.append(Block(s.start, s.end, s.app, s.title, s.category, s.state,
                                self.cat.color(s.category)))
        return blocks

    def runtime_vs_active(self, first: date, last: date | None = None) -> list[AppUsage]:
        """Apps sorted by how long they were open, with active (focused) time."""
        active = {a.app: a for a in self.by_app(first, last)}
        runtime = self.db.runtime(first.isoformat(), (last or first).isoformat())
        out = []
        for app in set(active) | set(runtime):
            a = active.get(app)
            cat = a.category if a else self.cat.app_category(app)
            secs = a.seconds if a else 0.0
            out.append(AppUsage(app, cat, secs, 0.0, max(runtime.get(app, 0.0), secs), self.cat.color(cat)))
        return sorted(out, key=lambda u: -u.runtime)

    def usage_today_by_key(self, day: date | None = None) -> dict[str, float]:
        """Active seconds today keyed by app name AND category name (for limits)."""
        day = day or date.today()
        start, end = day_bounds(day)
        out: dict[str, float] = defaultdict(float)
        for s in self.segments(start, end, "active"):
            out[s.app] += s.duration
            out[s.category] += s.duration
            out["__productive__" if self.cat.category_type(s.category) == "productive" else "__other__"] += s.duration
        return dict(out)


def tracker_status(db: Database) -> dict:
    """Whether the daemon is alive, judged from its heartbeat."""
    try:
        hb = float(db.get_meta("heartbeat", "0") or 0)
    except ValueError:
        hb = 0.0
    state = db.get_meta("tracker_state", "stopped") or "stopped"
    age = time.time() - hb if hb else None
    running = age is not None and age < 60 and state != "stopped"
    return {
        "running": running,
        "state": state if running else "stopped",
        "backend": db.get_meta("backend", "") or "",
        "heartbeat_age": age,
    }
