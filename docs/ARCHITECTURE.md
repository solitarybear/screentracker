# Architecture

```
            ┌──────────────── GNOME Shell ─────────────────┐
            │  screentracker@screentracker.local extension │  focused window / open windows
            │  Mutter IdleMonitor · ScreenSaver · SessionMgr│  idle ms / locked / idle-inhibit
            └───────────────────────┬──────────────────────┘
                                    │ session D-Bus (QtDBus)
┌──────────────────────────────┐    ▼
│ tracker/ (systemd user svc)  │  backends.py  → DesktopProbe (GnomeProbe | X11Probe)
│  daemon.Tracker.tick() 1 Hz  │  daemon.py    → merge samples into sessions, idle cut-back,
│                              │                 suspend/lock handling, runtime, notifications
└──────────────┬───────────────┘
               │ SQLite (WAL) ~/.local/share/ScreenTracker/database/screentracker.db
┌──────────────▼───────────────┐
│ analytics/                   │  categories.Categorizer (rules from settings.json)
│                              │  engine.Analytics: summary, by_app, by_category, hourly,
│                              │  daily_totals, timeline, by_title, runtime
└──────┬───────────────┬───────┘
       │               │
┌──────▼──────┐ ┌──────▼──────┐ ┌──────────────┐
│ dashboard/  │ │ cli.py      │ │ export/      │
│ PyQt6 GUI   │ │ report etc. │ │ csv/json/... │
└─────────────┘ └─────────────┘ └──────────────┘
```

## Modules

| Path | Responsibility |
|---|---|
| `screentracker/tracker/backends.py` | Reads desktop state. `GnomeProbe` uses the extension + Mutter over D-Bus, falls back to `xprop` for XWayland windows. `X11Probe` for other desktops. |
| `screentracker/tracker/daemon.py` | The 1 Hz loop. Keeps the current session in memory and flushes it every 15 s. Handles idle (with retroactive cut), media idle-inhibitors, lock, suspend gaps, excluded apps, config hot-reload, retention, break reminders, limits, the goal, and a single-instance lock. |
| `screentracker/database/db.py` | SQLite schema and queries. |
| `screentracker/analytics/` | Categorisation and every report. Categories are resolved at read time, so editing rules changes past data too. |
| `screentracker/dashboard/` | GUI: `app.py` (window, sidebar, auto-refresh), `pages/*`, `widgets.py` (charts drawn with QPainter, no chart dependency), `theme.py`. |
| `screentracker/export/` | Report builders. PDF is rendered from the HTML report with Qt. |
| `screentracker/installer.py` | Per-user setup: extension, systemd unit, .desktop launcher. |
| `screentracker/resources/gnome-extension/` | GNOME Shell 45+ extension (ESM). |

## Reliability notes

- At most 15 s of data can be lost on a crash or power cut (flush interval).
- A gap of more than 20 s between samples (suspend, frozen process) closes the session at the last sample.
- Sessions crossing midnight are split at query time, never in storage.
- `settings.json` is written atomically. Invalid values fall back to defaults instead of crashing.
- The dashboard only reads. The daemon picks up settings changes within 5 s.
