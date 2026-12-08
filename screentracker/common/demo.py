"""Realistic sample data so the dashboard can be explored without waiting."""

from __future__ import annotations

import random
from datetime import date, datetime, time, timedelta

from screentracker.database import Database

APPS = {
    "work": [
        ("Visual Studio Code", "code", ["tracker.py — ScreenTracker", "engine.py — ScreenTracker", "README.md — ScreenTracker"], 30),
        ("Terminal", "org.gnome.Terminal", ["~/Projects/ScreenTracker", "pytest", "htop"], 14),
        ("Firefox", "firefox", ["Pull requests · GitHub", "python - Stack Overflow", "sqlite3 — Python docs",
                                "Course: Algorithms - Coursera", "LeetCode - Two Sum"], 16),
        ("LibreOffice Writer", "libreoffice-writer", ["Report.odt"], 6),
        ("Obsidian", "obsidian", ["Daily notes - Obsidian"], 5),
        ("Slack", "slack", ["#general - Team"], 6),
        ("Thunderbird", "thunderbird", ["Inbox - Thunderbird"], 4),
        ("Firefox", "firefox", ["Inbox (3) - Gmail", "Calendar - Google Calendar"], 4),
        ("Firefox", "firefox", ["YouTube", "Reddit - Dive into anything"], 5),
        ("Files", "org.gnome.Nautilus", ["Downloads"], 2),
    ],
    "leisure": [
        ("Firefox", "firefox", ["Lo-fi beats - YouTube", "Trailer - YouTube", "Netflix"], 30),
        ("Firefox", "firefox", ["Instagram", "r/linux - Reddit", "Home / X"], 18),
        ("Spotify", "spotify", ["Spotify Premium"], 8),
        ("Discord", "discord", ["#gaming - Discord"], 10),
        ("Steam", "steam", ["Steam"], 8),
        ("Telegram", "org.telegram.desktop", ["Telegram"], 6),
        ("Visual Studio Code", "code", ["side-project.py — hobby"], 10),
    ],
}


def _pick(rng: random.Random, pool):
    weights = [p[3] for p in pool]
    app, app_id, titles, _ = rng.choices(pool, weights=weights)[0]
    return app, app_id, rng.choice(titles)


def _block(rng, rows, runtime, start: float, end: float, mode: str) -> None:
    t = start
    while t < end:
        app, app_id, title = _pick(rng, APPS[mode])
        dur = min(end - t, rng.expovariate(1 / (420 if mode == "work" else 600)) + 20)
        rows.append((t, t + dur, app, app_id, title, "active"))
        runtime[app] = runtime.get(app, 0) + dur * rng.uniform(1.5, 3.0)
        t += dur
        if rng.random() < 0.06:  # short idle
            idle = rng.uniform(300, 900)
            idle_end = min(end, t + idle)
            if idle_end > t:
                rows.append((t, idle_end, app, app_id, "", "idle"))
            t = idle_end


def generate_demo_data(db: Database, days: int = 21, seed: int = 7) -> int:
    rng = random.Random(seed)
    db.delete_all()
    total = 0
    today = date.today()
    now = datetime.now().timestamp()
    for i in range(days - 1, -1, -1):
        day = today - timedelta(days=i)
        weekend = day.weekday() >= 5
        rows: list[tuple] = []
        runtime: dict[str, float] = {}

        def at(h: float) -> float:
            return datetime.combine(day, time()).timestamp() + h * 3600 + rng.uniform(-900, 900)

        if weekend:
            plan = [(10.5, 12.5, "leisure"), (14, 16, "work"), (20, 23.5, "leisure")]
        else:
            plan = [(9, 12.8, "work"), (13.6, 17.8, "work"), (18.5, 19.5, "leisure"),
                    (21, 23 + rng.random(), "leisure" if rng.random() < .7 else "work")]
        for h1, h2, mode in plan:
            s, e = at(h1), at(h2)
            e = min(e, now)
            if s < e:
                _block(rng, rows, runtime, s, e, mode)
        rows = [r for r in rows if r[0] < now]
        db.insert_many(rows)
        db.add_runtime(day.isoformat(), runtime)
        total += len(rows)
    db.heartbeat("demo", "stopped")
    return total
