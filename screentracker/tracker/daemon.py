"""The background tracking loop.

Every ``sample_interval`` seconds the focused window, idle time and lock
state are sampled. Consecutive identical samples are merged into one row of
the ``activity`` table, which is written to disk every few seconds (so at most
``FLUSH_INTERVAL`` seconds are lost on a crash or power cut).
"""

from __future__ import annotations

import os
import signal
import threading
import time
from dataclasses import dataclass
from datetime import date, timedelta

from loguru import logger

from screentracker.analytics.engine import Analytics
from screentracker.common.timeutil import day_of, format_duration
from screentracker.config.manager import ConfigManager
from screentracker.constants import (
    FLUSH_INTERVAL,
    HEARTBEAT_INTERVAL,
    MAX_SAMPLE_GAP,
    RUNTIME_INTERVAL,
)
from screentracker.database import Activity, Database
from screentracker.paths import IS_WINDOWS, lock_file

from .backends import DesktopProbe, WindowInfo
from .notifier import Notifier

UNKNOWN_WINDOW = WindowInfo("Unknown", "unknown", "")
CONFIG_CHECK_INTERVAL = 5.0
GOALS_CHECK_INTERVAL = 60.0
MIN_SESSION = 0.5  # sessions shorter than this are dropped
FOCUS_NUDGE_EVERY = 120.0  # seconds between "you drifted" reminders during a focus block
MEDIA_MAX_IDLE = 3 * 3600  # an idle inhibitor (video) is trusted for at most this long


@dataclass
class _Session:
    start: float
    end: float
    app: str
    app_id: str
    title: str
    state: str
    row_id: int | None = None

    def matches(self, app: str, title: str, state: str) -> bool:
        return self.app == app and self.state == state and (state == "idle" or self.title == title)

    def as_activity(self) -> Activity:
        return Activity(self.row_id or -1, self.start, self.end, self.app, self.app_id, self.title, self.state)


class Tracker:
    def __init__(self, db: Database, probe: DesktopProbe, config: ConfigManager,
                 notifier: Notifier | None = None, clock=time.time):
        self.db = db
        self.probe = probe
        self.config = config
        self.clock = clock
        self.settings = config.load()
        self._config_mtime = config.mtime()
        self.notifier = notifier or Notifier(self.settings["notifications"])
        self.analytics = Analytics(db, self.settings)

        self.current: _Session | None = None
        self.last_sample: float | None = None
        self.last_flush = 0.0
        self.last_heartbeat = 0.0
        self.last_config_check = 0.0
        self.last_goals_check = 0.0
        self.last_runtime = None
        self.continuous_since: float | None = None
        self.last_inhibited = 0.0
        self.last_focus_nudge = 0.0
        self.notified: set[str] = set()
        self.notified_day: date | None = None
        self.state = "starting"

    # ----------------------------------------------------------- lifecycle
    @property
    def backend_name(self) -> str:
        return getattr(self.probe, "detail", getattr(self.probe, "name", "unknown"))

    def run(self, stop: threading.Event) -> None:
        logger.info(f"Tracker started (backend: {self.backend_name})")
        self._purge_old()
        try:
            while not stop.is_set():
                started = time.monotonic()
                try:
                    self.tick()
                except Exception:  # keep tracking no matter what
                    logger.exception("Error during sample")
                interval = float(self.settings["sample_interval"])
                stop.wait(max(0.05, interval - (time.monotonic() - started)))
        finally:
            self.shutdown()

    def shutdown(self) -> None:
        now = self.clock()
        self._close(now if self.last_sample and now - self.last_sample < MAX_SAMPLE_GAP
                    else (self.last_sample or now))
        self.state = "stopped"
        try:
            self.db.heartbeat(self.backend_name, "stopped")
        except Exception:
            logger.exception("Could not write final heartbeat")
        logger.info("Tracker stopped")

    # ---------------------------------------------------------------- core
    def tick(self) -> None:
        now = self.clock()
        self._maybe_reload_config(now)

        if self.last_sample is not None and now - self.last_sample > MAX_SAMPLE_GAP:
            logger.info(f"Gap of {now - self.last_sample:.0f}s (suspend?) - closing session")
            self._close(self.last_sample)
            self.continuous_since = None
            self.last_runtime = None

        if self.probe.is_locked():
            self._close(now)
            self.continuous_since = None
            self.last_runtime = None
            self._set_state("locked", now)
            self.last_sample = now
            return

        idle = max(0.0, self.probe.idle_seconds())
        idle_timeout = float(self.settings["idle_timeout"])
        inhibited = (
            idle >= idle_timeout
            and idle < MEDIA_MAX_IDLE
            and self.settings["media_counts_as_active"]
            and self._idle_inhibited()
        )
        state = "idle" if idle >= idle_timeout and not inhibited else "active"
        if inhibited:
            self.last_inhibited = now

        win = self.probe.focused_window() or UNKNOWN_WINDOW
        if self._excluded(win):
            self._close(now)
            self._set_state("paused", now)
            self.last_sample = now
            return
        title = win.title if self.settings["store_titles"] else ""
        if state == "idle":
            title = ""

        cur = self.current
        if state == "idle" and cur is not None and cur.state == "active":
            # No input for `idle` seconds: that time was not really active.
            cut = max(cur.start, min(now, now - idle), min(now, self.last_inhibited))
            cur.end = cut
            self._finalize(cur)
            self.current = _Session(cut, now, win.app, win.app_id, "", "idle")
        elif cur is not None and cur.matches(win.app, title, state):
            cur.end = now
        else:
            start = now
            if cur is not None:
                cur.end = now
                self._finalize(cur)
            self.current = _Session(start, now, win.app, win.app_id, title, state)

        self._track_breaks(now, idle, state)
        self._track_focus(now, win, title, state)
        self._track_runtime(now)
        self._set_state(state, now)
        self.last_sample = now

        if now - self.last_flush >= FLUSH_INTERVAL:
            self._flush(now)
        if now - self.last_goals_check >= GOALS_CHECK_INTERVAL:
            self.last_goals_check = now
            self._check_goals(now)

    # ------------------------------------------------------------- helpers
    def _idle_inhibited(self) -> bool:
        fn = getattr(self.probe, "idle_inhibited", None)
        try:
            return bool(fn()) if fn else False
        except Exception:
            return False

    def _excluded(self, win: WindowInfo) -> bool:
        excluded = self.settings.get("excluded_apps") or []
        name = f"{win.app} {win.app_id}".lower()
        return any(e.lower() in name for e in excluded)

    def _set_state(self, state: str, now: float) -> None:
        changed = state != self.state
        self.state = state
        if changed or now - self.last_heartbeat >= HEARTBEAT_INTERVAL:
            self.last_heartbeat = now
            self.db.heartbeat(self.backend_name, state)

    def _finalize(self, sess: _Session) -> None:
        if sess.end - sess.start < MIN_SESSION:
            if sess.row_id is not None:  # already on disk; keep it consistent
                self.db.update_activity_end(sess.row_id, max(sess.end, sess.start))
            return
        self._write(sess)

    def _write(self, sess: _Session) -> None:
        if sess.row_id is None:
            sess.row_id = self.db.insert_activity(
                sess.start, sess.end, sess.app, sess.app_id, sess.title, sess.state
            )
        else:
            self.db.update_activity_end(sess.row_id, sess.end)

    def _close(self, end: float) -> None:
        if self.current is not None:
            self.current.end = max(self.current.start, end)
            self._finalize(self.current)
            self.current = None
        self.last_flush = self.clock()

    def _flush(self, now: float) -> None:
        if self.current is not None and self.current.end - self.current.start >= MIN_SESSION:
            self._write(self.current)
        self.last_flush = now

    def _track_runtime(self, now: float) -> None:
        if self.last_runtime is None:
            self.last_runtime = now
            return
        elapsed = now - self.last_runtime
        if elapsed < RUNTIME_INTERVAL:
            return
        self.last_runtime = now
        try:
            apps = self.probe.open_apps()
        except Exception:
            apps = []
        if apps:
            excluded = [e.lower() for e in self.settings.get("excluded_apps") or []]
            apps = [a for a in apps if not any(e in a.lower() for e in excluded)]
            self.db.add_runtime(day_of(now).isoformat(), {a: elapsed for a in apps})

    def _track_breaks(self, now: float, idle: float, state: str) -> None:
        minutes = int(self.settings["break_reminder_minutes"])
        if minutes <= 0:
            return
        if state != "active" or idle >= self.settings["break_reset_minutes"] * 60:
            self.continuous_since = None
            return
        if self.continuous_since is None:
            self.continuous_since = now
        elif now - self.continuous_since >= minutes * 60:
            self.notifier.send(
                "Time for a break",
                f"You've been at the screen for {format_duration(now - self.continuous_since)}. "
                "Look 20 ft away for 20 s, stretch, drink some water.",
            )
            self.continuous_since = now

    def _track_focus(self, now: float, win: WindowInfo, title: str, state: str) -> None:
        """Focus blocks are started from the dashboard or CLI by writing focus_start/focus_end to meta."""
        try:
            end = float(self.db.get_meta("focus_end", "") or 0)
        except ValueError:
            end = 0.0
        if not end:
            return
        if now < end:
            cat = self.analytics.cat.categorize(win.app, win.app_id, title)
            if (state == "active" and self.analytics.cat.category_type(cat) == "distracting"
                    and now - self.last_focus_nudge >= FOCUS_NUDGE_EVERY):
                self.last_focus_nudge = now
                self.notifier.send(f"Focus block: {win.app} is a distraction",
                                   f"{format_duration(end - now)} left. Switch back when you're ready.")
            return
        start = float(self.db.get_meta("focus_start", "") or end)
        self.db.set_meta("focus_end", "")
        self.analytics.extra = [self.current.as_activity()] if self.current else []
        kinds = self.analytics.kind_seconds(start, end)
        self.analytics.extra = []
        active = sum(kinds.values())
        share = 100 * kinds.get("productive", 0.0) / active if active else 0.0
        self.notifier.send("Focus block finished",
                           f"{format_duration(end - start)} block, {share:.0f}% of it on productive work. "
                           "Take a short break.")

    def _daily_recap(self, today: date) -> None:
        """Once a day, summarise yesterday (sent at the first goals check of the day)."""
        yesterday = today - timedelta(days=1)
        if self.db.get_meta("recap_day") == yesterday.isoformat():
            return
        self.db.set_meta("recap_day", yesterday.isoformat())
        s = self.analytics.summary(yesterday)
        if s.active < 600:
            return
        top = self.analytics.by_app(yesterday, limit=1)
        self.notifier.send(
            "Yesterday on screen",
            f"{format_duration(s.active)} active, {s.productive_share:.0f}% productive"
            + (f". Most time in {top[0].app}." if top else "."),
        )

    def _check_goals(self, now: float) -> None:
        today = day_of(now)
        if self.notified_day != today:
            self.notified_day = today
            self.notified = set()
            self._daily_recap(today)
        limits: dict[str, int] = self.settings.get("daily_limits") or {}
        goal = int(self.settings.get("daily_goal_minutes") or 0)
        if not limits and not goal:
            return
        self.analytics.extra = [self.current.as_activity()] if self.current else []
        usage = self.analytics.usage_today_by_key(today)
        self.analytics.extra = []
        for name, minutes in limits.items():
            used = usage.get(name, 0.0)
            for frac, label in ((1.0, "limit"), (0.8, "80%")):
                key = f"{name}:{label}"
                if used >= minutes * 60 * frac and key not in self.notified:
                    self.notified.add(key)
                    if frac >= 1.0:
                        self.notified.add(f"{name}:80%")
                        self.notifier.send(f"Daily limit reached: {name}",
                                           f"{format_duration(used)} used of your {minutes} min limit.",
                                           "critical")
                    else:
                        self.notifier.send(f"{name}: 80% of daily limit",
                                           f"{format_duration(used)} of {minutes} min used.")
                    break
        if goal and usage.get("__productive__", 0.0) >= goal * 60 and "goal" not in self.notified:
            self.notified.add("goal")
            self.notifier.send("Daily focus goal reached 🎯",
                               f"{format_duration(usage['__productive__'])} of productive work today. Nice!")

    def _maybe_reload_config(self, now: float) -> None:
        if now - self.last_config_check < CONFIG_CHECK_INTERVAL:
            return
        self.last_config_check = now
        mtime = self.config.mtime()
        if mtime != self._config_mtime:
            self._config_mtime = mtime
            self.settings = self.config.load()
            self.notifier.enabled = self.settings["notifications"]
            self.analytics = Analytics(self.db, self.settings)
            logger.info("Settings reloaded")

    def _purge_old(self) -> None:
        days = int(self.settings.get("retention_days") or 0)
        if days > 0:
            removed = self.db.purge_before(self.clock() - days * 86400)
            if removed:
                logger.info(f"Retention: removed {removed} old rows")


# ---------------------------------------------------------------- entry
class AlreadyRunning(RuntimeError):
    pass


def acquire_lock():
    path = lock_file()
    path.parent.mkdir(parents=True, exist_ok=True)
    fh = open(path, "a+")
    try:
        if IS_WINDOWS:
            import msvcrt

            # Windows locks block reads, so lock a byte past the pid that uninstall reads
            fh.seek(4096)
            msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)  # released when the file closes
        else:
            import fcntl

            fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:  # BlockingIOError on Linux, PermissionError on Windows
        fh.close()
        raise AlreadyRunning("Another ScreenTracker daemon is already running") from None
    fh.seek(0)
    fh.truncate()
    fh.write(str(os.getpid()))
    fh.flush()
    return fh


def run_daemon() -> int:
    from .backends import create_probe

    try:
        lock = acquire_lock()
    except AlreadyRunning as exc:
        logger.error(str(exc))
        return 1
    stop = threading.Event()

    def _stop(signum, _frame):
        logger.info(f"Received signal {signum}, shutting down")
        stop.set()

    for name in ("SIGTERM", "SIGINT", "SIGHUP", "SIGBREAK"):  # each exists on only some systems
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), _stop)
    try:
        probe = create_probe()
    except RuntimeError as exc:
        logger.error(str(exc))
        return 2
    db = Database()
    try:
        Tracker(db, probe, ConfigManager()).run(stop)
    finally:
        db.close()
        lock.close()
    return 0
