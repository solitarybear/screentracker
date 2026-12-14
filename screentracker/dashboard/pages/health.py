"""System health: failed services, crashes and errors on this computer, plus ScreenTracker's own log."""

from __future__ import annotations

import time
from datetime import datetime

from PyQt6.QtCore import QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import QPushButton

from screentracker import health
from screentracker.analytics.engine import tracker_status
from screentracker.common.timeutil import format_duration
from screentracker.paths import IS_WINDOWS, log_path

from ..adw import ActionRow, PrefGroup, symbolic
from .base import Page


def _when(ts: float) -> str:
    d = datetime.fromtimestamp(ts)
    return f"{d:%H:%M}" if d.date() == datetime.now().date() else f"{d:%a} {d.day} {d:%b, %H:%M}"


class HealthPage(Page):
    title = "System health"
    refresh_on_settings = False

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        again = QPushButton(" Check again")
        again.setIcon(symbolic("view-refresh"))
        again.clicked.connect(self.refresh)
        self.header.addWidget(again)

        self.overview = PrefGroup(description="Read from this computer's own logs. Nothing is sent anywhere.")
        self.r_up = ActionRow("Computer on for", icon=symbolic("power-profile-balanced"))
        self.r_failed = ActionRow("Failed services", icon=symbolic("dialog-warning"))
        self.r_crash = ActionRow("Program crashes", "In the last 7 days", icon=symbolic("dialog-warning"))
        self.r_errors = ActionRow("Errors logged since startup", icon=symbolic("view-list"))
        self.r_tracker = ActionRow("ScreenTracker", icon=symbolic("computer"))
        linux_only = (self.r_failed, self.r_crash, self.r_errors)  # Windows has only the uptime and our own log
        for row in (self.r_up, *linux_only, self.r_tracker):
            if not (IS_WINDOWS and row in linux_only):
                self.overview.add(row)
        self.body.addWidget(self.overview)

        self.failed = PrefGroup("Failed services", "These system services stopped with an error. "
                                "See why with: systemctl status <name>")
        self.crashes = PrefGroup("Crashes", "Ubuntu saved a crash report for these programs (in /var/crash)")
        self.errors = PrefGroup("Programs logging the most errors",
                                "A few errors are normal. A program logging hundreds is worth a look. "
                                "Full details: journalctl -b -p err")
        open_logs = QPushButton("Open log folder")
        open_logs.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(log_path()))))
        self.own = PrefGroup("ScreenTracker's own log", "Warnings and errors from the tracker and this window",
                             header_suffix=open_logs)
        for g in (self.failed, self.crashes, self.errors, self.own):
            self.body.addWidget(g)
        self.body.addStretch()

    def refresh(self):
        h = health.collect()
        if h.boot_time:
            self.r_up.set(subtitle=f"Started {_when(h.boot_time)}",
                          value=format_duration(time.time() - h.boot_time), strong=True)
        n = len(h.failed_units)
        self.r_failed.set(subtitle="Services that stopped with an error" if n else "Every service is running normally",
                          value=str(n) if n else "None", tone="bad" if n else "good")
        n = len(h.crashes)
        self.r_crash.set(value=str(n) if n else "None", tone="warn" if n else "good")
        if h.journal_readable:
            self.r_errors.set(subtitle=f"From {len(h.error_sources)} programs" if h.error_total else "",
                              value=str(h.error_total), strong=True)
        else:
            self.r_errors.set(subtitle="Your account can't read the system journal "
                              "(it needs the adm or systemd-journal group)", value="Unknown")
        st = tracker_status(self.ctx.db)
        self.r_tracker.set(subtitle="Tracking in the background" if st["running"]
                           else "The tracker isn't running. Start it in Settings.",
                           value="Running" if st["running"] else "Stopped", tone="good" if st["running"] else "bad")

        self.failed.clear()
        for unit in h.failed_units:
            self.failed.add(ActionRow(unit))
        self.failed.setVisible(bool(h.failed_units))

        self.crashes.clear()
        for program, when in h.crashes[:10]:
            self.crashes.add(ActionRow(program.rsplit("/", 1)[-1], program).set(value=_when(when)))
        self.crashes.setVisible(bool(h.crashes))

        self.errors.clear()
        for src in h.error_sources[:10]:
            row = ActionRow(src.name, src.last_message)
            row.subtitle.setWordWrap(False)
            row.subtitle.setToolTip(src.last_message)
            self.errors.add(row.set(value=f"{src.count}×, last at {_when(src.last_time)}"))
        self.errors.setVisible(bool(h.error_sources))

        self.own.clear()
        for when, level, msg in h.app_log:
            self.own.add(ActionRow(msg, when).set(value=level.title(), tone="bad" if level != "WARNING" else "warn"))
        if not h.app_log:
            self.own.add(ActionRow("No problems logged", icon=symbolic("security-high")))
