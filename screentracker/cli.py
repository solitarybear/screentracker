"""Command line interface: ``python -m screentracker <command>``."""

from __future__ import annotations

import argparse
import sys
from datetime import date, timedelta

from screentracker.common.timeutil import format_clock, format_duration, parse_day
from screentracker.version import APP_NAME, __version__


def _range(args) -> tuple[date, date]:
    today = date.today()
    if getattr(args, "week", False):
        return today - timedelta(days=today.weekday()), today
    if getattr(args, "month", False):
        return today.replace(day=1), today
    if getattr(args, "days", None):
        return today - timedelta(days=args.days - 1), today
    first = parse_day(args.start) if getattr(args, "start", None) else parse_day(getattr(args, "day", "today") or "today")
    last = parse_day(args.end) if getattr(args, "end", None) else first
    if last < first:
        first, last = last, first
    return first, last


def _add_range_args(p: argparse.ArgumentParser) -> None:
    g = p.add_mutually_exclusive_group()
    g.add_argument("--day", default="today", help="today, yesterday, -N or YYYY-MM-DD")
    g.add_argument("--week", action="store_true", help="this week (Mon-today)")
    g.add_argument("--month", action="store_true", help="this month")
    g.add_argument("--days", type=int, help="last N days including today")
    g.add_argument("--from", dest="start", help="first day (use with --to)")
    p.add_argument("--to", dest="end", help="last day")


def _analytics():
    from screentracker.analytics import Analytics
    from screentracker.config.manager import ConfigManager
    from screentracker.database import Database

    db = Database()
    return db, Analytics(db, ConfigManager().load())


def _bar(fraction: float, width: int = 24) -> str:
    full = int(round(max(0.0, min(1.0, fraction)) * width))
    return "█" * full + "·" * (width - full)


# ------------------------------------------------------------------ commands
def cmd_daemon(args) -> int:
    from screentracker.common.logger import configure_logger
    from screentracker.tracker.daemon import run_daemon

    configure_logger("tracker", args.verbose)
    return run_daemon()


def cmd_dashboard(args) -> int:
    from screentracker.common.logger import configure_logger
    from screentracker.dashboard.app import run_dashboard

    configure_logger("dashboard", args.verbose)
    return run_dashboard()


def cmd_status(args) -> int:
    from screentracker.analytics.engine import tracker_status

    db, an = _analytics()
    st = tracker_status(db)
    backend = st["backend"] or "-"
    print(f"{APP_NAME} {__version__}")
    print(f"  Tracker : {'running' if st['running'] else 'NOT running'} ({st['state']})")
    print(f"  Backend : {backend}")
    if backend == "gnome-xwayland-only":
        print("            ! GNOME extension not active: run `python -m screentracker setup`, then log out/in")
    print(f"  Database: {db.path} ({db.row_count()} sessions)")
    s = an.summary(date.today())
    print(f"  Today   : {format_duration(s.active)} active, {format_duration(s.idle)} idle, "
          f"{s.productive_share:.0f}% productive")
    return 0 if st["running"] else 1


def cmd_report(args) -> int:
    db, an = _analytics()
    first, last = _range(args)
    s = an.summary(first, last)
    title = first.strftime("%A %d %B %Y") if first == last else f"{first:%d %b} – {last:%d %b %Y}"
    print(f"\n  Screen time · {title}\n  " + "─" * 52)
    if not s.active and not s.idle:
        print("  No activity recorded for this period.\n")
        return 0
    print(f"  Active       {format_duration(s.active):>10}")
    if first != last:
        print(f"  Daily avg    {format_duration(s.daily_average):>10}   over {s.days_with_data} day(s)")
    print(f"  Idle         {format_duration(s.idle):>10}")
    print(f"  Productive   {format_duration(s.productive):>10}   {s.productive_share:.0f}%")
    print(f"  Distracting  {format_duration(s.distracting):>10}   {s.distracting_share:.0f}%")
    if s.longest_focus:
        print(f"  Best focus   {format_duration(s.longest_focus):>10}   ({s.longest_focus_category})")
    if first == last and s.first_ts:
        print(f"  First/last   {format_clock(s.first_ts)} – {format_clock(s.last_ts)}   {s.switches} app switches")
    print("\n  Categories")
    for c in an.by_category(first, last):
        print(f"  {c.category:<16}{format_duration(c.seconds):>9}  {_bar(c.share / 100)} {c.share:4.0f}%")
    print("\n  Top apps")
    apps = an.by_app(first, last, limit=args.top)
    top = apps[0].seconds if apps else 1
    for a in apps:
        print(f"  {a.app[:22]:<23}{format_duration(a.seconds):>9}  {_bar(a.seconds / top, 18)}  {a.category}")
    notes = an.insights(last)
    if notes:
        print("\n  Insights")
        for n in notes:
            print(f"  - {n}")
    print()
    return 0


def cmd_export(args) -> int:
    from screentracker.export.exporters import default_export_name, export_report
    from screentracker.paths import export_path

    _db, an = _analytics()
    first, last = _range(args)
    out = args.output or str(export_path() / default_export_name(first, last, args.format))
    path = export_report(an, first, last, args.format, out)
    print(f"Exported {first} → {last} as {args.format.upper()}: {path}")
    return 0


def cmd_setup(args) -> int:
    from screentracker import installer

    for msg in installer.setup(start_service=not args.no_start, extension=not args.no_extension):
        print(f"• {msg}")
    return 0


def cmd_uninstall(args) -> int:
    from screentracker import installer

    for msg in installer.uninstall():
        print(f"• {msg}")
    return 0


def cmd_demo(args) -> int:
    import os

    from screentracker.paths import data_root

    if not os.environ.get("SCREENTRACKER_HOME"):
        os.environ["SCREENTRACKER_HOME"] = str(data_root().parent / "ScreenTracker-demo")
    from screentracker.common.demo import generate_demo_data
    from screentracker.database import Database

    db = Database()
    n = generate_demo_data(db, days=args.days)
    print(f"Demo data: {n} sessions over {args.days} days in {db.path}")
    db.close()
    if args.no_gui:
        return 0
    return cmd_dashboard(args)


def cmd_focus(args) -> int:
    from screentracker.analytics.engine import tracker_status

    db, _ = _analytics()
    if args.minutes == "stop":
        db.stop_focus()
        print("Focus block ended.")
        return 0
    if args.minutes is None:
        left = db.focus_remaining()
        print(f"Focus block: {format_duration(left)} left." if left else "No focus block running.")
        return 0
    if not args.minutes.isdigit() or not 1 <= int(args.minutes) <= 240:
        print("Give the length in minutes (1-240), or 'stop'.")
        return 2
    db.start_focus(int(args.minutes))
    print(f"Focus block started: {args.minutes} min. You'll be nudged if you open a distracting app.")
    if not tracker_status(db)["running"]:
        print("Note: the tracker isn't running, so there will be no nudges. Start it with `screentracker setup`.")
    return 0


def cmd_purge(args) -> int:
    from screentracker.common.timeutil import day_bounds

    db, _ = _analytics()
    if args.all:
        if not args.yes and input("Delete ALL tracked data? [y/N] ").strip().lower() != "y":
            print("Cancelled.")
            return 1
        db.delete_all()
        print("All activity deleted.")
        return 0
    if not args.before:
        print("Use --before YYYY-MM-DD or --all")
        return 2
    removed = db.purge_before(day_bounds(parse_day(args.before))[0])
    print(f"Removed {removed} sessions before {args.before}.")
    return 0


# --------------------------------------------------------------------- main
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="screentracker", description=f"{APP_NAME} – offline screen time tracker")
    p.add_argument("--version", action="version", version=f"{APP_NAME} {__version__}")
    p.add_argument("-v", "--verbose", action="store_true", help="debug logging")
    sub = p.add_subparsers(dest="command")

    sub.add_parser("daemon", help="run the background tracker (foreground process)").set_defaults(func=cmd_daemon)
    sub.add_parser("dashboard", help="open the dashboard (default)").set_defaults(func=cmd_dashboard)
    sub.add_parser("status", help="is the tracker running? + today's totals").set_defaults(func=cmd_status)

    r = sub.add_parser("report", help="print a usage report in the terminal")
    _add_range_args(r)
    r.add_argument("--top", type=int, default=10, help="number of apps to show")
    r.set_defaults(func=cmd_report)

    e = sub.add_parser("export", help="export data (csv, json, xlsx, html, pdf)")
    _add_range_args(e)
    e.add_argument("-f", "--format", default="csv", choices=["csv", "json", "xlsx", "html", "pdf"])
    e.add_argument("-o", "--output", help="output file (default: data dir/exports)")
    e.set_defaults(func=cmd_export)

    s = sub.add_parser("setup", help="install GNOME extension, autostart service and app launcher")
    s.add_argument("--no-start", action="store_true", help="enable the service but don't start it now")
    s.add_argument("--no-extension", action="store_true", help="skip the GNOME Shell extension")
    s.set_defaults(func=cmd_setup)
    sub.add_parser("uninstall", help="remove service, launcher and extension (keeps data)").set_defaults(func=cmd_uninstall)

    d = sub.add_parser("demo", help="open the dashboard on generated sample data (separate database)")
    d.add_argument("--days", type=int, default=21)
    d.add_argument("--no-gui", action="store_true")
    d.set_defaults(func=cmd_demo)

    f = sub.add_parser("focus", help="start a focus block (e.g. `focus 25`), `focus stop`, or show time left")
    f.add_argument("minutes", nargs="?", help="length in minutes, or 'stop'")
    f.set_defaults(func=cmd_focus)

    pg = sub.add_parser("purge", help="delete old data")
    pg.add_argument("--before", help="delete everything before this day")
    pg.add_argument("--all", action="store_true", help="delete everything")
    pg.add_argument("-y", "--yes", action="store_true")
    pg.set_defaults(func=cmd_purge)
    return p


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    func = getattr(args, "func", cmd_dashboard)
    try:
        return int(func(args) or 0)
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
