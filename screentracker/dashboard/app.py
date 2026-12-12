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
from screentracker.version import APP_NAME

from . import theme
from .adw import symbolic
from .csd import HeaderDrag, ResizeGrips, WindowButtons
from .context import Context
from .pages.activity import ActivityPage
from .pages.categories import CategoriesPage
from .pages.goals import GoalsPage
from .pages.health import HealthPage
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
        self.setMinimumSize(QSize(1040, 700))
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint)  # GNOME style: our header bar is the title bar
        self._drag = HeaderDrag(self)
        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        lay = QHBoxLayout(root)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)

        # sidebar, laid out like Ubuntu Settings
        side = QFrame()
        side.setObjectName("Sidebar")
        side.setFixedWidth(236)
        sl = QVBoxLayout(side)
        sl.setContentsMargins(0, 0, 0, 14)
        sl.setSpacing(0)
        top = QFrame()
        top.setObjectName("SidebarHeader")
        top.setFixedHeight(52)
        tl = QHBoxLayout(top)
        tl.setContentsMargins(12, 0, 12, 0)
        brand = QLabel(APP_NAME)
        brand.setObjectName("SidebarTitle")
        tl.addWidget(brand, 1, Qt.AlignmentFlag.AlignCenter)
        top.installEventFilter(self._drag)
        sl.addWidget(top)
        sl.addSpacing(8)

        self.stack = QStackedWidget()
        self.pages = [
            ("Today", "today", OverviewPage(ctx)),
            ("Trends", "month", TrendsPage(ctx)),
            ("Activity log", "view-list", ActivityPage(ctx)),
            ("Categories", "tag", CategoriesPage(ctx)),
            ("Goals & limits", "speedometer", GoalsPage(ctx)),
            ("System health", "utilities-system-monitor", HealthPage(ctx)),
            ("Settings", "emblem-system", SettingsPage(ctx)),
        ]
        self.nav = QButtonGroup(self)
        self.nav.setExclusive(True)
        self._nav_icons = []
        for i, (name, icon, page) in enumerate(self.pages):
            self.stack.addWidget(page)
            b = QPushButton(f" {name.replace('&', '&&')}")
            b.setObjectName("Nav")
            b.setCheckable(True)
            b.setIconSize(QSize(16, 16))
            b.setFocusPolicy(Qt.FocusPolicy.TabFocus)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, idx=i: self.show_page(idx))
            self.nav.addButton(b, i)
            self._nav_icons.append((b, icon))
            row = QHBoxLayout()
            row.setContentsMargins(8, 1, 8, 1)
            row.addWidget(b)
            sl.addLayout(row)
        self.pages = [(name, page) for name, _icon, page in self.pages]
        self.win_buttons = []
        for _name, page in self.pages:
            page.header_bar.installEventFilter(self._drag)
            wb = WindowButtons(self)
            page.window_slot.addWidget(wb)
            self.win_buttons.append(wb)
        sl.addStretch()

        # tracker status and the offline promise
        self.status_dot = QLabel("●")
        self.status_text = QLabel("")
        self.status_text.setWordWrap(True)
        st = QHBoxLayout()
        st.setContentsMargins(20, 0, 16, 0)
        st.addWidget(self.status_dot, 0, Qt.AlignmentFlag.AlignTop)
        st.addWidget(self.status_text, 1)
        sl.addLayout(st)
        self.today_lbl = QLabel("")
        self.today_lbl.setObjectName("Faint")
        self.today_lbl.setContentsMargins(38, 2, 16, 0)
        sl.addWidget(self.today_lbl)
        sl.addSpacing(12)
        off = QHBoxLayout()
        off.setContentsMargins(20, 0, 16, 0)
        self.offline_icon = QLabel()
        self.offline_text = QLabel("Works offline. Your data never leaves this computer.")
        self.offline_text.setObjectName("Faint")
        self.offline_text.setWordWrap(True)
        off.addWidget(self.offline_icon, 0, Qt.AlignmentFlag.AlignTop)
        off.addWidget(self.offline_text, 1)
        sl.addLayout(off)
        self._paint_icons()

        lay.addWidget(side)
        lay.addWidget(self.stack, 1)
        self.grips = ResizeGrips(self)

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

    # ------------------------------------------------------------- window
    def resizeEvent(self, ev):  # noqa: N802 - Qt API
        super().resizeEvent(ev)
        self.grips.place()

    def changeEvent(self, ev):  # noqa: N802 - Qt API
        super().changeEvent(ev)
        if ev.type() == ev.Type.WindowStateChange:
            self.grips.place()
            for wb in self.win_buttons:
                wb.repaint_icons()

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
            state = {"active": "Tracking", "idle": "Tracking, you're idle", "locked": "Paused while locked",
                     "paused": "Paused for an excluded app"}.get(st["state"], "Tracking")
            color = t.good if st["state"] in ("active", "idle") else t.warn
            txt = state
            if st["backend"] == "gnome-xwayland-only":
                color = t.warn
                txt += "<br><small>Apps show as Unknown until you log out and back in</small>"
        else:
            color, txt = t.bad, "Not tracking<br><small>Start the tracker in Settings</small>"
        self.status_dot.setStyleSheet(f"color:{color}; font-size: 13px;")
        self.status_text.setText(txt)
        try:
            from datetime import date
            s = self.ctx.analytics.summary(date.today())
            self.today_lbl.setText(f"{format_duration(s.active)} active today")
        except Exception:
            pass

    def _paint_icons(self):
        for b, icon in self._nav_icons:
            b.setIcon(symbolic(icon))
        for wb in getattr(self, "win_buttons", []):
            wb.repaint_icons()
        self.offline_icon.setPixmap(symbolic("network-offline", theme.current().muted).pixmap(QSize(14, 14)))

    def apply_theme(self, name: str):
        t = theme.set_theme(name)
        QApplication.instance().setStyleSheet(theme.stylesheet(t))
        self._paint_icons()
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
    t = theme.set_theme(ctx.settings.get("theme", "system"))
    app.setStyleSheet(theme.stylesheet(t))
    win = MainWindow(ctx)
    win.show()
    return app.exec()
