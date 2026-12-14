"""Tracking, privacy, data management, export and system integration."""

from __future__ import annotations

import os
from datetime import date

from PyQt6.QtCore import QDate, Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QComboBox,
    QFileDialog,
    QLabel,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSpinBox,
)

from screentracker import installer
from screentracker.analytics.engine import tracker_status
from screentracker.common.timeutil import day_bounds
from screentracker.export.exporters import default_export_name, export_report
from screentracker.paths import IS_WINDOWS, data_root, export_path
from screentracker.version import APP_NAME, __version__

from ..adw import ActionRow, DatePicker, PrefGroup, Switch, symbolic
from .base import Page


class SettingsPage(Page):
    title = "Settings"
    refresh_on_settings = False

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self._loading = True
        # offline promise, shown with the proof
        off = PrefGroup("Offline by design", "ScreenTracker has no network code and needs no internet. "
                        "Everything it records stays in one file on this computer.")
        self.r_net = off.add(ActionRow("Network access for the tracker", icon=symbolic("network-offline")))
        self.r_store = off.add(ActionRow("Where your data is", str(data_root()), icon=symbolic("folder-open")))
        open_b = QPushButton("Open")
        open_b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(data_root()))))
        self.r_store.suffix.addWidget(open_b)
        self.body.addWidget(off)

        # tracking
        tr = PrefGroup("Tracking")
        self.idle = QSpinBox()
        self.idle.setRange(1, 60)
        self.idle.setSuffix(" min")
        self.idle.setMinimumWidth(110)
        self.idle.valueChanged.connect(lambda v: self._save(idle_timeout=v * 60))
        tr.add(ActionRow("Count as idle after no input for", icon=symbolic("timer"), suffix=self.idle))
        self.media = Switch()
        self.media.setAccessibleName("Count videos and calls as active")
        self.media.toggled.connect(lambda v: self._save(media_counts_as_active=v))
        tr.add(ActionRow("Count videos and calls as active",
                         "While a video or call keeps the screen awake, time counts even without typing",
                         suffix=self.media))
        self.theme = QComboBox()
        self.theme.addItem("Follow the system", "system")
        self.theme.addItem("Dark", "dark")
        self.theme.addItem("Light", "light")
        self.theme.setAccessibleName("Appearance")
        self.theme.currentIndexChanged.connect(lambda _i: self._theme_changed(self.theme.currentData()))
        tr.add(ActionRow("Appearance", "Follows your system's light or dark style and accent colour by default",
                         icon=symbolic("weather-clear-night"), suffix=self.theme))
        self.body.addWidget(tr)

        # privacy
        pr = PrefGroup("Privacy")
        self.titles = Switch()
        self.titles.setAccessibleName("Record window titles")
        self.titles.toggled.connect(lambda v: self._save(store_titles=v))
        pr.add(ActionRow("Record window titles", "Shows which websites and documents you used",
                         icon=symbolic("security-high"), suffix=self.titles))
        self.excluded = QPlainTextEdit()
        self.excluded.setPlaceholderText("KeePassXC\nBitwarden")
        self.excluded.setFixedHeight(84)
        self.excluded.setAccessibleName("Apps never tracked")
        save_ex = QPushButton("Save list")
        save_ex.clicked.connect(self._save_excluded)
        ex_row = ActionRow("Never track these apps", "One per line. Part of the name is enough.")
        ex_row.suffix.addWidget(self.excluded, 1)
        ex_row.suffix.addWidget(save_ex, 0, Qt.AlignmentFlag.AlignBottom)
        pr.add(ex_row)
        self.body.addWidget(pr)

        # export
        ex = PrefGroup("Export", "Save a report or your raw data as a file")
        self.ex_from = DatePicker("d MMM yyyy", ctx.db.active_days)
        self.ex_to = DatePicker("d MMM yyyy", ctx.db.active_days)
        for d, name in ((self.ex_from, "Export from"), (self.ex_to, "Export to")):
            d.setAccessibleName(name)
        self.ex_from.setDate(QDate.currentDate().addDays(-6))
        self.ex_to.setDate(QDate.currentDate())
        ex.add(ActionRow("Days", icon=symbolic("month"), suffix=[self.ex_from, QLabel("to"), self.ex_to]))
        self.ex_fmt = QComboBox()
        self.ex_fmt.addItems(["PDF report", "HTML report", "Excel workbook (xlsx)", "CSV sessions", "JSON (everything)"])
        self.ex_fmt.setAccessibleName("Export format")
        go = QPushButton("Export…")
        go.setObjectName("Suggested")
        go.clicked.connect(self._export)
        ex.add(ActionRow("Format", suffix=[self.ex_fmt, go]))
        self.body.addWidget(ex)

        # data
        da = PrefGroup("Data")
        self.retention = QSpinBox()
        self.retention.setRange(0, 3650)
        self.retention.setSpecialValueText("Keep forever")
        self.retention.setSuffix(" days")
        self.retention.setMinimumWidth(140)
        self.retention.valueChanged.connect(lambda v: self._save(retention_days=v))
        da.add(ActionRow("Delete activity older than", icon=symbolic("document-open-recent"),
                         suffix=self.retention))
        self.r_data = da.add(ActionRow("Stored activity", icon=symbolic("view-list")))
        del_today = QPushButton("Delete today")
        del_today.setObjectName("Destructive")
        del_today.clicked.connect(self._delete_today)
        del_all = QPushButton("Delete everything")
        del_all.setObjectName("Destructive")
        del_all.clicked.connect(self._delete_all)
        da.add(ActionRow("Delete recorded activity", "Permanent. Your settings are kept.",
                         icon=symbolic("user-trash"), suffix=[del_today, del_all]))
        self.body.addWidget(da)

        # system
        sy = PrefGroup("System integration")
        self.start_btn = QPushButton("Start")
        self.start_btn.clicked.connect(self._start_tracker)
        self.r_tracker = sy.add(ActionRow("Tracker", icon=symbolic("computer"), suffix=self.start_btn))
        self.r_ext = ActionRow("GNOME Shell extension", "Tells the tracker which window is in front",
                               icon=symbolic("view-grid"))
        if not IS_WINDOWS:
            sy.add(self.r_ext)
        self.r_svc = sy.add(ActionRow("Start at login", "Starts the tracker when you sign in, for your user only",
                                      icon=symbolic("power-profile-balanced")))
        setup = QPushButton("Set up or repair")
        setup.setObjectName("Suggested")
        setup.clicked.connect(self._run_setup)
        sy.add(ActionRow("Set up or repair tracking",
                         "Starts tracking at sign-in and adds ScreenTracker to the Start menu" if IS_WINDOWS
                         else "Installs the extension, the service and the app launcher", suffix=setup))
        self.body.addWidget(sy)
        about = QLabel(f"{APP_NAME} {__version__} · MIT License")
        about.setObjectName("Faint")
        about.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.body.addWidget(about)
        self.body.addStretch()
        self._loading = False

    # ------------------------------------------------------------- helpers
    def _save(self, **changes):
        if not self._loading:
            self.ctx.save_settings(**changes)

    def _theme_changed(self, name: str):
        if self._loading:
            return
        self.ctx.save_settings(theme=name)
        win = self.window()
        if hasattr(win, "apply_theme"):
            win.apply_theme(name)

    def _save_excluded(self):
        apps = [line.strip() for line in self.excluded.toPlainText().splitlines() if line.strip()]
        self.ctx.save_settings(excluded_apps=apps)
        QMessageBox.information(self, "Privacy", f"Saved. {len(apps)} app(s) will not be tracked "
                                "(the tracker picks this up within a few seconds).")

    def _export(self):
        first, last = self.ex_from.date().toPyDate(), self.ex_to.date().toPyDate()
        if last < first:
            first, last = last, first
        fmt = ["pdf", "html", "xlsx", "csv", "json"][self.ex_fmt.currentIndex()]
        suggested = str(export_path() / default_export_name(first, last, fmt))
        path, _ = QFileDialog.getSaveFileName(self, "Export", suggested, f"{fmt.upper()} (*.{fmt})")
        if not path:
            return
        try:
            out = export_report(self.ctx.analytics, first, last, fmt, path)
        except Exception as exc:
            QMessageBox.critical(self, "Export failed", str(exc))
            return
        if QMessageBox.question(self, "Export finished", f"Saved to\n{out}\n\nOpen it now?") == \
                QMessageBox.StandardButton.Yes:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(out)))

    def _delete_today(self):
        if QMessageBox.question(self, "Delete today's data",
                                "Permanently delete everything recorded today? This cannot be undone.") \
                != QMessageBox.StandardButton.Yes:
            return
        self.ctx.db.delete_range(*day_bounds(date.today()))
        self.ctx.data_changed.emit()
        self.refresh()

    def _delete_all(self):
        if QMessageBox.warning(self, "Delete ALL data",
                               "Permanently delete ALL tracked activity? Settings are kept. This cannot be undone.",
                               QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.Cancel,
                               QMessageBox.StandardButton.Cancel) != QMessageBox.StandardButton.Yes:
            return
        self.ctx.db.delete_all()
        self.ctx.data_changed.emit()
        self.refresh()

    def _run_setup(self):
        steps = ("• start the tracker when you sign in to Windows\n• add ScreenTracker to the Start menu"
                 if IS_WINDOWS else
                 "• install & enable the ScreenTracker GNOME Shell extension\n"
                 "• add a systemd user service so tracking starts at login\n"
                 "• add ScreenTracker to your app grid")
        if QMessageBox.question(self, "Install integration", f"This will (for your user only):\n\n{steps}\n\n"
                                "Continue?") != QMessageBox.StandardButton.Yes:
            return
        try:
            msgs = installer.setup(start_service=True)
        except Exception as exc:
            QMessageBox.critical(self, "Setup failed", str(exc))
            return
        QMessageBox.information(self, "Setup", "\n\n".join(msgs))
        self.refresh()

    def _start_tracker(self):
        try:
            installer.start_tracker()
        except OSError as exc:
            QMessageBox.critical(self, "Tracker", f"Could not start the tracker: {exc}")
            return
        QMessageBox.information(self, "Tracker", "Tracker starting… the status in the sidebar updates "
                                "within a few seconds.")

    def refresh(self):
        self._loading = True
        s = self.ctx.settings
        self.idle.setValue(max(1, int(s["idle_timeout"]) // 60))
        self.media.setChecked(bool(s["media_counts_as_active"]))
        self.theme.setCurrentIndex(max(0, self.theme.findData(s.get("theme", "system"))))
        self.titles.setChecked(bool(s["store_titles"]))
        self.excluded.setPlainText("\n".join(s["excluded_apps"]))
        self.retention.setValue(int(s["retention_days"]))
        self._loading = False

        db = self.ctx.db
        first, last = db.time_span()
        try:
            size = os.path.getsize(db.path) / 1024 / 1024
        except OSError:
            size = 0.0
        span = ""
        if first:
            d = date.fromtimestamp(first)
            span = f" since {d.day} {d:%b %Y}"
        self.r_data.set(subtitle=f"{db.row_count():,} sessions{span}", value=f"{size:.1f} MB")

        if IS_WINDOWS:  # Windows can't lock one program off the network without admin rights
            self.r_net.set(subtitle="ScreenTracker has no network code. Windows can't block it for one "
                           "program without admin rights, so that extra lock isn't added.", value="")
        else:
            offline = installer.service_offline()
            self.r_net.set(subtitle=("Blocked by the system: the tracker service can only use local sockets"
                                     if offline else "No network code, but the service isn't locked down yet. "
                                     "Run Set up or repair below."),
                           value="Blocked" if offline else "Not locked", tone="good" if offline else "warn")
        st = tracker_status(db)
        backend = st["backend"] or "unknown"
        self.r_tracker.set(subtitle=f"Window detection: {backend}" if st["running"] else "Not running",
                           value="Running" if st["running"] else "", tone="good")
        self.start_btn.setVisible(not st["running"])
        ext = installer.EXT_DST.exists()
        if backend == "gnome-xwayland-only":
            self.r_ext.set(subtitle="Installed. Log out and back in to turn it on; until then some apps "
                           "show as Unknown.", value="Waiting", tone="warn")
        else:
            self.r_ext.set(value="Installed" if ext else "Not installed", tone="good" if ext else "bad")
        svc = installer.autostart_enabled()
        self.r_svc.set(value="On" if svc else "Off", tone="good" if svc else None)
        self.ex_from.restyle()
        self.ex_to.restyle()
