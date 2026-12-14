# ScreenTracker

A privacy-first, **fully offline** screen time tracker for Ubuntu (GNOME, Wayland or X11) and Windows 10/11.
It records which app/window you actually use, separates *active* time from *idle* time,
categorises everything as productive / neutral / distracting, and shows it in a fast
desktop dashboard. It can also nudge you with break reminders, daily limits and a focus goal.

![Today page](docs/screenshots/overview.png)

**It never touches the internet.** ScreenTracker has no network code at all. On Linux the background
tracker also runs under a systemd rule (`RestrictAddressFamilies=AF_UNIX`) that makes the kernel refuse
any network connection from it (Windows has no such per-program lock without admin rights). Everything it records stays in one SQLite file on your computer.
A test (`tests/test_offline.py`) fails the build if network code is ever added.

## Features

- **Accurate tracking**: focused app + window title every second. Idle time (no keyboard/mouse
  input) is detected and cut back, so a coffee break doesn't count as "active". Locked screen and
  suspend are never counted. Watching a video (apps that block screen dimming) still counts as active.
- **Active vs. open time**: how long each app was *focused* versus how long it was *open*.
- **Categories**: about 200 built-in rules (VS Code → Development, Steam → Games, …). Browser tabs are
  refined by title (YouTube → Entertainment, GitHub → Development, Google Docs → Productivity).
  Re-assign any app with one click; changes apply to all past data.
- **Dashboard** (PyQt6), laid out like Ubuntu Settings. It follows your Ubuntu light/dark style and
  accent colour, and shows each app with its real icon:
  - *Today*: active time and how it splits into productive, neutral and distracting, focus goal,
    longest stretch on one thing, app switches, insights, hour-by-hour chart, categories, apps and
    websites. Browse back to any earlier day.
  - *Trends*: 7/14/30/90-day stacked chart, comparison with the previous period, average day and weekday patterns.
  - *Activity log*: a timeline of the day and a searchable list of every session; delete sessions you don't want kept.
  - *System health*: failed system services, program crashes from the last 7 days, the programs
    logging the most errors since startup, and ScreenTracker's own warnings. All read locally from
    the systemd journal and `/var/crash`. On Windows it shows the uptime and ScreenTracker's own warnings.
  - *Categories*, *Goals & limits*, *Settings* (including proof that the tracker is cut off from the network).
- **Focus blocks**: start a 25, 50 or 90 minute block from the Today page or `screentracker focus 25`.
  Open a distracting app during the block and you get a nudge (at most every 2 minutes); when it ends
  you get a recap of how much of it went to productive work.
- **Insights**: plain sentences worked out from your last two weeks: your most productive hours,
  your biggest distraction, goal streaks, distraction trends, constant app switching, late nights
  and apps that still need a category. Shown on the Today page and at the end of `screentracker report`.
- **Morning recap**: one notification with yesterday's active time, productive share and top app.
- **Wellbeing**: break reminders (default: after 50 min of continuous use), daily limits per app
  or category (warnings at 80% and 100%), and a daily productive-time goal, all shown as desktop notifications.
- **Export**: PDF report, HTML report, Excel workbook, CSV sessions, JSON.
- **CLI**: `status`, `report`, `export`, `purge`, … for the terminal.
- **Privacy**: data lives in `~/.local/share/ScreenTracker/` (Windows: `%LOCALAPPDATA%\ScreenTracker\`) as SQLite. Nothing is uploaded. You can
  turn off title recording, exclude apps (password managers etc.), set automatic retention, or delete data.

## Install

### Windows 10 / 11

1. Download `ScreenTracker-vX.Y.Z-windows.zip` from the [latest release](https://github.com/solitarybear/screentracker/releases/latest).
2. Unzip it anywhere you like (for example `Documents\ScreenTracker`) and open `ScreenTracker.exe`.
   Windows may warn that the app is from an unknown publisher (it isn't code-signed): choose
   **More info → Run anyway**.
3. In **Settings → System integration**, click **Set up or repair**. This starts the tracker,
   starts it again every time you sign in, and adds ScreenTracker to the Start menu. No admin rights needed.

To remove it, open a terminal in that folder and run `.\ScreenTracker.exe uninstall`: it stops the
tracker and removes the sign-in entry and the Start menu shortcut. Then delete the folder. Your data
stays in `%LOCALAPPDATA%\ScreenTracker` until you delete that too.

With Python 3.12 installed you can use the package instead of the .exe:
`pipx install screentracker-X.Y.Z-py3-none-any.whl`, then `screentracker setup`
(and `screentracker uninstall` to remove it).

Differences from Linux: videos without keyboard or mouse input count as idle after the idle
timeout, apps show without their icons, and notifications show "Windows PowerShell" as their sender.

### Ubuntu

```bash
./scripts/install.sh
```

This creates/uses `.venv`, installs the package and then (for your user only, no sudo):

1. installs the **ScreenTracker Window Info** GNOME Shell extension. GNOME on Wayland does not let
   normal programs see which window is focused; this small extension exposes only that over the
   local session D-Bus.
2. installs and starts a **systemd user service**, so tracking runs in the background and starts at login.
3. adds **ScreenTracker** to your app grid.

**On Wayland, log out and back in once** so GNOME loads the extension. Until then, apps that run
natively on Wayland appear as "Unknown" (XWayland apps are still identified).

Uninstall (keeps your data): `./scripts/uninstall.sh`

## Usage

| Command | What it does |
|---|---|
| `screentracker` | open the dashboard |
| `screentracker status` | is the tracker running? which detection backend? today's totals |
| `screentracker report` | today's report in the terminal (`--day yesterday`, `--week`, `--month`, `--days 30`, `--from 2026-01-01 --to 2026-01-31`) |
| `screentracker export -f pdf --week` | export (`csv`, `json`, `xlsx`, `html`, `pdf`) to `~/.local/share/ScreenTracker/exports` or `-o FILE` |
| `screentracker demo` | explore the dashboard on 3 weeks of generated data (separate database, your real data is untouched) |
| `screentracker focus 25` | start a 25-minute focus block (`focus stop` ends it, `focus` shows time left) |
| `screentracker daemon` | run the tracker in the foreground (the service does this for you) |
| `screentracker purge --before 2026-01-01` | delete old data (`--all` for everything) |
| `screentracker setup` / `uninstall` | (re)install or remove extension, service and launcher |

The `screentracker` command lives in the project's virtual environment, so in a new terminal either
run it as `.venv/bin/screentracker`, or run `source .venv/bin/activate` once (that lasts until you
close the terminal). On Windows, `ScreenTracker.exe daemon` or `ScreenTracker.exe dashboard` work the same way.

Service logs: `journalctl --user -u screentracker -f` and `~/.local/share/ScreenTracker/logs/`.

## How the numbers are computed

- **Active**: the focused window had keyboard/mouse input within the idle timeout (default 5 min).
  When you become idle, the idle period is removed from the active session retroactively.
- **Idle**: the screen was on and unlocked, but there was no input.
- **Screen on** = active + idle. Locked/suspended time is not recorded.
- **Productive share** = time in *productive* categories ÷ active time.
- **Longest focus** = longest stretch in one category (interruptions under 60 s tolerated).
- **App switches**: changes of focused app within a session.

## Development

```bash
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest            # tracker logic, analytics, config, exports, Windows helpers, GUI smoke test
.venv/bin/ruff check screentracker tests
```

The tracker is tested with a fake desktop probe and a fake clock (see `tests/test_tracker.py`),
so idle, lock, suspend, video playback, limits and break reminders are all covered without a real desktop.

GitHub Actions runs the tests and the linter on Ubuntu and Windows for every push to `main`
(`.github/workflows/ci.yml`).

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) and [docs/DATABASE.md](docs/DATABASE.md).

## Releasing

1. Set the new version in `screentracker/version.py` (for example `1.2.0`), commit and push.
2. Tag that commit with the same version and push the tag:
   ```bash
   git tag v1.2.0
   git push origin v1.2.0
   ```
3. `.github/workflows/release.yml` checks the tag matches `version.py`, builds the Python package and
   `ScreenTracker-v1.2.0-windows.zip`, and publishes them on the Releases page with notes made from
   the commits since the last release.

## Requirements

Ubuntu 22.04+ (tested on 24.04, GNOME 46 Wayland), Python 3.12+. Other X11 desktops work through
`xprop` (install `xprintidle` for idle detection). Windows 10 or 11 (the .exe needs nothing else installed).

## License

MIT
