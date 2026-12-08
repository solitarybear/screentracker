"""Dashboard main window."""

from __future__ import annotations

import sys

from PyQt6.QtCore import QSize, Qt, QTimer
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from screentracker.analytics.engine import tracker_status
from screentracker.common.timeutil import format_duration
from screentracker.paths import RESOURCES_DIR
from screentracker.version import APP_NAME, __version__

from . import theme
from .context import Context
from .pages.activity import ActivityPage
from .pages.categories import CategoriesPage
from .pages.goals import GoalsPage
from .pages.overview import OverviewPage
from .pages.settings import SettingsPage
from .pages.trends import TrendsPage

REFRESH_MS = 30_000
STATUS_MS = 5_000


class MainWindow(QMainWindow):
    def __init__(self, ctx: Context):
        super().__init__()
        self.ctx = ctx
        self.setWindowTitle(APP_NAME)
        self.resize(1320, 900)
        self.setMinimumSize(QSize(1000, 680))
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # sidebar
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(220)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(14, 20, 14, 16)
        sl.setSpacing(4)
        brand = QLabel("◔  ScreenTracker")
        brand.setObjectName("Brand")
        sub = QLabel(f"offline screen time · v{__version__}")
        sub.setObjectName("BrandSub")
        sl.addWidget(brand)
        sl.addWidget(sub)
        sl.addSpacing(18)

        self.stack = QStackedWidget()
        self.pages = [
            ("Overview", OverviewPage(ctx)),
            ("Trends", TrendsPage(ctx)),
            ("Activity log", ActivityPage(ctx)),
            ("Categories", CategoriesPage(ctx)),
            ("Goals & limits", GoalsPage(ctx)),
            ("Settings", SettingsPage(ctx)),
        ]
        icons = ["◉", "▤", "☰", "◈", "◎", "⚙"]
        self.nav = QButtonGroup(self)
        self.nav.setExclusive(True)
        for i, ((name, page), ic) in enumerate(zip(self.pages, icons)):
            self.stack.addWidget(page)
            b = QPushButton(f"{ic}   {name.replace('&', '&&')}")
            b.setObjectName("Nav")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, idx=i: self.show_page(idx))
            self.nav.addButton(b, i)
            sl.addWidget(b)
        sl.addStretch()

        # tracker status
        self.status_dot = QLabel("●")
        self.status_text = QLabel("")
        self.status_text.setWordWrap(True)
        self.status_text.setObjectName("Muted")
        st = QHBoxLayout()
        st.addWidget(self.status_dot, 0, Qt.AlignmentFlag.AlignTop)
        st.addWidget(self.status_text, 1)
        sl.addLayout(st)
        self.today_lbl = QLabel("")
        self.today_lbl.setObjectName("Faint")
        sl.addWidget(self.today_lbl)

        lay.addWidget(side)
        lay.addWidget(self.stack, 1)

        ctx.settings_changed.connect(self._on_settings_changed)
        ctx.data_changed.connect(self._on_data_changed)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self._auto_refresh)
        self.timer.start(REFRESH_MS)
        self.status_timer = QTimer(self)
        self.status_timer.timeout.connect(self.update_status)
        self.status_timer.start(STATUS_MS)
        self.nav.button(0).setChecked(True)
        self.show_page(0)
        self.update_status()

    # -------------------------------------------------------------- pages
    def current_page(self):
        return self.stack.currentWidget()

    def show_page(self, idx: int):
        self.nav.button(idx).setChecked(True)
        self.stack.setCurrentIndex(idx)
        self._safe_refresh(self.pages[idx][1])

    def _safe_refresh(self, page):
        try:
            page.refresh()
        except Exception:  # never let a page bug kill the app
            from loguru import logger
            logger.exception(f"Refreshing {type(page).__name__} failed")

    def _on_settings_changed(self):
        page = self.current_page()
        if page.refresh_on_settings:
            QTimer.singleShot(0, lambda: self._safe_refresh(page))

    def _on_data_changed(self):
        QTimer.singleShot(0, lambda: self._safe_refresh(self.current_page()))

    def _auto_refresh(self):
        page = self.current_page()
        if page.is_live() and self.isVisible() and not self.isMinimized():
            # settings may have been changed by another process (CLI)
            if self.ctx.config.mtime() != getattr(self, "_cfg_mtime", None):
                self._cfg_mtime = self.ctx.config.mtime()
                self.ctx.settings = self.ctx.config.load()
                from screentracker.analytics import Analytics
                self.ctx.analytics = Analytics(self.ctx.db, self.ctx.settings)
            self._safe_refresh(page)

    def update_status(self):
        t = theme.current()
        st = tracker_status(self.ctx.db)
        if st["running"]:
            state = {"active": "Tracking", "idle": "Tracking · you're idle", "locked": "Paused · screen locked",
                     "paused": "Paused · excluded app"}.get(st["state"], "Tracking")
            color = t.good if st["state"] in ("active", "idle") else t.warn
            txt = state
            if st["backend"] == "gnome-xwayland-only":
                color = t.warn
                txt += "<br><small>Extension inactive – log out/in (see Settings)</small>"
        else:
            color, txt = t.bad, "Tracker not running<br><small>Start it in Settings</small>"
        self.status_dot.setStyleSheet(f"color:{color}; font-size: 14px;")
        self.status_text.setText(txt)
        try:
            from datetime import date
            s = self.ctx.analytics.summary(date.today())
            self.today_lbl.setText(f"Today: {format_duration(s.active)} active")
        except Exception:
            pass

    def apply_theme(self, name: str):
        t = theme.set_theme(name)
        QApplication.instance().setStyleSheet(theme.stylesheet(t))
        self._safe_refresh(self.current_page())
        self.update_status()


def run_dashboard() -> int:
    QApplication.setApplicationName(APP_NAME)
    QApplication.setDesktopFileName("screentracker")
    app = QApplication.instance() or QApplication(sys.argv)
    icon = RESOURCES_DIR / "icons" / "screentracker.svg"
    if icon.exists():
        app.setWindowIcon(QIcon(str(icon)))
    ctx = Context()
    t = theme.set_theme(ctx.settings.get("theme", "dark"))
    app.setStyleSheet(theme.stylesheet(t))
    win = MainWindow(ctx)
    win.show()
    return app.exec()
