"""Tracking, privacy, data management, export and system integration."""

from __future__ import annotations

import os
import subprocess
import sys
from datetime import date

from PyQt6.QtCore import QDate, Qt, QUrl
from PyQt6.QtGui import QDesktopServices
from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDateEdit,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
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
from screentracker.paths import data_root, export_path
from screentracker.version import APP_NAME, __version__

from ..widgets import Card
from .base import Page


class SettingsPage(Page):
    title = "Settings"
    refresh_on_settings = False

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self._loading = True
        row = QHBoxLayout()
        row.setSpacing(12)

        # tracking
        tr = Card("Tracking")
        f = QFormLayout()
        f.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
        self.idle = QSpinBox()
        self.idle.setRange(1, 60)
        self.idle.setSuffix(" min")
        self.idle.valueChanged.connect(lambda v: self._save(idle_timeout=v * 60))
        f.addRow("Count as idle after no input for", self.idle)
        self.media = QCheckBox("Watching video / calls count as active")
        self.media.setToolTip("Apps that prevent the screen from dimming (video players, browsers playing video) "
                              "keep the time active even without keyboard/mouse input.")
        self.media.toggled.connect(lambda v: self._save(media_counts_as_active=v))
        f.addRow("", self.media)
        self.theme = QComboBox()
        self.theme.addItems(["dark", "light"])
        self.theme.currentTextChanged.connect(self._theme_changed)
        f.addRow("Dashboard theme", self.theme)
        tr.lay.addLayout(f)
        tr.lay.addStretch()
        row.addWidget(tr, 1)

        # privacy
        pr = Card("Privacy")
        self.titles = QCheckBox("Record window titles (shows websites, documents)")
        self.titles.toggled.connect(lambda v: self._save(store_titles=v))
        pr.add(self.titles)
        lab = QLabel("Never track these apps (one per line, part of the name is enough):")
        lab.setObjectName("Muted")
        lab.setWordWrap(True)
        pr.add(lab)
        self.excluded = QPlainTextEdit()
        self.excluded.setPlaceholderText("e.g.\nKeePassXC\nBitwarden")
        self.excluded.setFixedHeight(90)
        pr.add(self.excluded)
        save_ex = QPushButton("Save excluded apps")
        save_ex.clicked.connect(self._save_excluded)
        pr.add(save_ex)
        note = QLabel("All data stays on this computer in an SQLite file. Nothing is ever uploaded.")
        note.setObjectName("Faint")
        note.setWordWrap(True)
        pr.add(note)
        row.addWidget(pr, 1)
        self.body.addLayout(row)

        # export
        ex = Card("Export")
        el = QHBoxLayout()
        self.ex_from = QDateEdit()
        self.ex_to = QDateEdit()
        for d in (self.ex_from, self.ex_to):
            d.setCalendarPopup(True)
            d.setDisplayFormat("d MMM yyyy")
        self.ex_from.setDate(QDate.currentDate().addDays(-6))
        self.ex_to.setDate(QDate.currentDate())
        self.ex_fmt = QComboBox()
        self.ex_fmt.addItems(["PDF report", "HTML report", "Excel workbook (xlsx)", "CSV sessions", "JSON (everything)"])
        go = QPushButton("Export…")
        go.setObjectName("Primary")
        go.clicked.connect(self._export)
        el.addWidget(QLabel("From"))
        el.addWidget(self.ex_from)
        el.addWidget(QLabel("to"))
        el.addWidget(self.ex_to)
        el.addWidget(self.ex_fmt, 1)
        el.addWidget(go)
        ex.lay.addLayout(el)
        self.body.addWidget(ex)

        # data
        da = Card("Data")
        df = QFormLayout()
        df.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
        self.retention = QSpinBox()
        self.retention.setRange(0, 3650)
        self.retention.setSpecialValueText("Keep forever")
        self.retention.setSuffix(" days")
        self.retention.valueChanged.connect(lambda v: self._save(retention_days=v))
        df.addRow("Delete activity older than", self.retention)
        da.lay.addLayout(df)
        self.data_info = QLabel("")
        self.data_info.setObjectName("Muted")
        self.data_info.setWordWrap(True)
        da.add(self.data_info)
        dl = QHBoxLayout()
        open_b = QPushButton("Open data folder")
        open_b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(data_root()))))
        del_today = QPushButton("Delete today's data")
        del_today.setObjectName("Danger")
        del_today.clicked.connect(self._delete_today)
        del_all = QPushButton("Delete ALL data")
        del_all.setObjectName("Danger")
        del_all.clicked.connect(self._delete_all)
        dl.addWidget(open_b)
        dl.addStretch()
        dl.addWidget(del_today)
        dl.addWidget(del_all)
        da.lay.addLayout(dl)
        self.body.addWidget(da)

        # system
        sy = Card("System integration")
        self.sys_info = QLabel("")
        self.sys_info.setWordWrap(False)
        self.sys_info.setTextFormat(Qt.TextFormat.RichText)
        sy.add(self.sys_info)
        sl = QHBoxLayout()
        setup = QPushButton("Install / repair (extension + autostart + launcher)")
        setup.setObjectName("Primary")
        setup.clicked.connect(self._run_setup)
        self.start_btn = QPushButton("Start tracker now")
        self.start_btn.clicked.connect(self._start_tracker)
        sl.addWidget(setup)
        sl.addWidget(self.start_btn)
        sl.addStretch()
        sy.lay.addLayout(sl)
        about = QLabel(f"{APP_NAME} {__version__} · MIT License · data: {data_root()}")
        about.setObjectName("Faint")
        sy.add(about)
        self.body.addWidget(sy)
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
        if QMessageBox.question(
            self, "Install integration",
            "This will (for your user only):\n\n"
            "• install & enable the ScreenTracker GNOME Shell extension\n"
            "• add a systemd user service so tracking starts at login\n"
            "• add ScreenTracker to your app grid\n\nContinue?") != QMessageBox.StandardButton.Yes:
            return
        try:
            msgs = installer.setup(start_service=True)
        except Exception as exc:
            QMessageBox.critical(self, "Setup failed", str(exc))
            return
        QMessageBox.information(self, "Setup", "\n\n".join(msgs))
        self.refresh()

    def _start_tracker(self):
        if installer.SERVICE_FILE.exists():
            subprocess.run(["systemctl", "--user", "start", installer.SERVICE_NAME], check=False)
        else:
            subprocess.Popen([sys.executable, "-m", "screentracker", "daemon"],
                             cwd=str(installer.PROJECT_SOURCE_ROOT), start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             env={**os.environ})
        QMessageBox.information(self, "Tracker", "Tracker starting… the status in the sidebar updates "
                                "within a few seconds.")

    def refresh(self):
        self._loading = True
        s = self.ctx.settings
        self.idle.setValue(max(1, int(s["idle_timeout"]) // 60))
        self.media.setChecked(bool(s["media_counts_as_active"]))
        self.theme.setCurrentText(s.get("theme", "dark"))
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
            span = f" · since {date.fromtimestamp(first):%d %b %Y}"
        self.data_info.setText(f"{db.row_count():,} sessions{span} · {size:.1f} MB · {db.path}")

        st = tracker_status(db)
        ext_installed = installer.EXT_DST.exists()
        svc = installer.SERVICE_FILE.exists()
        backend = st["backend"] or "unknown"
        lines = [
            f"Tracker: <b>{'running' if st['running'] else 'not running'}</b>"
            f" (detection: {backend})",
            f"GNOME extension: {'installed' if ext_installed else 'not installed'}",
            f"Autostart service: {'installed' if svc else 'not installed'}",
        ]
        if backend == "gnome-xwayland-only":
            lines.append("<span style='color:#f59e0b'>The extension is not active yet – log out and back in.<br>"
                         "Until then native Wayland apps show as “Unknown”.</span>")
        self.sys_info.setText("<br>".join(lines))
        self.sys_info.setMinimumHeight(self.sys_info.sizeHint().height())
        self.start_btn.setEnabled(not st["running"])
        self.ex_to.setMaximumDate(QDate.currentDate())
