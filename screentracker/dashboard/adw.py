"""Ubuntu Settings style building blocks: boxed lists, rows, groups, switches, icons."""

from __future__ import annotations

import configparser
import os
import sys
from datetime import date, timedelta
from functools import lru_cache
from pathlib import Path
from typing import Callable

from PyQt6.QtCore import QDate, QPropertyAnimation, QRectF, QSize, Qt, pyqtProperty
from PyQt6.QtGui import QColor, QIcon, QPainter, QPixmap, QTextCharFormat
from PyQt6.QtWidgets import (
    QAbstractButton,
    QCalendarWidget,
    QDateEdit,
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from . import theme

# --------------------------------------------------------------------- icons
_THEME_SET = False


def _ensure_icon_theme() -> None:
    global _THEME_SET
    if _THEME_SET or sys.platform == "win32":  # Windows: keep Qt's own icons for the standard names
        return
    _THEME_SET = True
    # Qt only knows the system icon folders when it runs inside a desktop session; add them always
    data_dirs = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":")
    paths = [str(Path.home() / ".local/share/icons"), str(Path.home() / ".icons"),
             *[str(Path(d) / "icons") for d in data_dirs], "/usr/share/pixmaps"]
    QIcon.setThemeSearchPaths([*QIcon.themeSearchPaths(), *[p for p in paths if Path(p).is_dir()]])
    QIcon.setFallbackSearchPaths(["/usr/share/pixmaps"])
    if QIcon.themeName() in ("", "hicolor"):
        QIcon.setThemeName(theme._gsetting("icon-theme") or "Yaru")
    QIcon.setFallbackThemeName("Adwaita")


def symbolic(name: str, color: str | None = None, size: int = 16) -> QIcon:
    """A GNOME symbolic icon recoloured to the text colour (symbolic SVGs are drawn dark)."""
    _ensure_icon_theme()
    icon = QIcon.fromTheme(f"{name}-symbolic")
    if icon.isNull():
        icon = QIcon.fromTheme(name)
    if icon.isNull():
        return icon
    pm = icon.pixmap(QSize(size, size), 2.0)
    tinted = QPixmap(pm.size())
    tinted.setDevicePixelRatio(pm.devicePixelRatio())
    tinted.fill(Qt.GlobalColor.transparent)
    p = QPainter(tinted)
    p.drawPixmap(0, 0, pm)
    p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    p.fillRect(tinted.rect(), QColor(color or theme.current().text))
    p.end()
    return QIcon(tinted)


_DESKTOP_DIRS = [
    Path.home() / ".local/share/applications",
    Path("/var/lib/snapd/desktop/applications"),
    Path.home() / ".local/share/flatpak/exports/share/applications",
    Path("/var/lib/flatpak/exports/share/applications"),
    *[Path(d) / "applications" for d in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":")],
]


@lru_cache(maxsize=1)
def _desktop_index() -> dict[str, str]:
    """Lower-case desktop id, Name and StartupWMClass -> Icon, from every installed .desktop file."""
    index: dict[str, str] = {}
    for d in _DESKTOP_DIRS:
        try:
            files = sorted(d.glob("*.desktop"))
        except OSError:
            continue
        for f in files:
            cp = configparser.ConfigParser(interpolation=None, strict=False)
            try:
                cp.read(f, encoding="utf-8")
                entry = cp["Desktop Entry"]
            except (configparser.Error, UnicodeDecodeError, KeyError):
                continue
            icon = entry.get("Icon", "")
            if not icon:
                continue
            for key in (f.stem, entry.get("Name", ""), entry.get("StartupWMClass", "")):
                if key:
                    index.setdefault(key.lower(), icon)
    return index


@lru_cache(maxsize=512)
def app_icon(app: str, app_id: str = "") -> QIcon:
    """The app's real icon, matched through its .desktop file (id, name or window class)."""
    _ensure_icon_theme()
    index = _desktop_index()
    for key in (app_id, app, app.replace(" ", "-")):
        icon = index.get(key.lower()) if key else None
        if icon:
            q = QIcon(icon) if icon.startswith("/") else QIcon.fromTheme(icon)
            if not q.isNull():
                return q
    q = QIcon.fromTheme(app.lower().replace(" ", "-"))
    return q if not q.isNull() else QIcon.fromTheme("application-x-executable")


def usage_row(title: str, subtitle: str, seconds: float, fraction: float, color: str,
              icon: QIcon | None = None) -> "ActionRow":
    """A list row for an app, window or category: icon, name, a share bar and the time."""
    from screentracker.common.timeutil import format_duration

    row = ActionRow(title, subtitle, icon=icon, suffix=ShareBar(fraction, color, 140), icon_size=28)
    row.title.setWordWrap(False)
    row.set(value=format_duration(seconds), strong=True)
    row.value.setMinimumWidth(64)
    return row


def icon_label(icon: QIcon, size: int = 24) -> QLabel:
    lbl = QLabel()
    lbl.setFixedSize(size, size)
    if not icon.isNull():
        lbl.setPixmap(icon.pixmap(QSize(size, size)))
    return lbl


# ------------------------------------------------------------------- switch
class Switch(QAbstractButton):
    """The GNOME on/off switch."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(48, 26)
        self._pos = 0.0
        self._anim = QPropertyAnimation(self, b"knob", self)
        self._anim.setDuration(120)
        self.toggled.connect(self._animate)

    def _get_knob(self) -> float:
        return self._pos

    def _set_knob(self, v: float) -> None:
        self._pos = v
        self.update()

    knob = pyqtProperty(float, _get_knob, _set_knob)

    def _animate(self, on: bool) -> None:
        self._anim.stop()
        self._anim.setEndValue(1.0 if on else 0.0)
        self._anim.start()

    def setChecked(self, on: bool) -> None:  # noqa: N802 - Qt API
        super().setChecked(on)
        self._anim.stop()
        self._pos = 1.0 if on else 0.0
        self.update()

    def paintEvent(self, _ev):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        track = QColor(t.accent) if self.isChecked() else QColor(t.line)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0, 0, 48, 26), 13, 13)
        p.setBrush(QColor("#FFFFFF"))
        x = 3 + self._pos * 22
        p.drawEllipse(QRectF(x, 3, 20, 20))
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QColor(t.accent))
            p.drawRoundedRect(QRectF(0.5, 0.5, 47, 25), 13, 13)
        p.end()


# --------------------------------------------------------------- date picker
def _char_format(color: str, bold: bool = False) -> QTextCharFormat:
    f = QTextCharFormat()
    f.setForeground(QColor(color))
    if bold:
        f.setFontWeight(700)
    return f


class DatePicker(QDateEdit):
    """A date field with a themed pop-up calendar: no week numbers, today marked, future days
    greyed out, and (given ``has_data``) the days with recorded activity in full colour."""

    def __init__(self, display_format: str = "ddd d MMM yyyy",
                 has_data: Callable[[date, date], set[date]] | None = None, parent=None):
        super().__init__(parent)
        self.has_data = has_data
        self.setCalendarPopup(True)
        self.setDisplayFormat(display_format)
        cal = self.calendarWidget()
        cal.setVerticalHeaderFormat(QCalendarWidget.VerticalHeaderFormat.NoVerticalHeader)
        cal.setHorizontalHeaderFormat(QCalendarWidget.HorizontalHeaderFormat.ShortDayNames)
        cal.setGridVisible(False)
        cal.setMinimumSize(320, 280)
        cal.currentPageChanged.connect(lambda *_: self.mark_days())
        self.restyle()

    def restyle(self) -> None:
        """Re-apply theme colours and move "today" (call after a theme change or past midnight)."""
        self.setMaximumDate(QDate.currentDate())
        self.calendarWidget().setHeaderTextFormat(_char_format(theme.current().muted, bold=True))
        self.mark_days()

    def mark_days(self) -> None:
        t = theme.current()
        cal = self.calendarWidget()
        cal.setDateTextFormat(QDate(), QTextCharFormat())  # a null date clears every per-day format
        base = _char_format(t.faint if self.has_data else t.text)
        for day in Qt.DayOfWeek:  # also replaces Qt's red weekends
            cal.setWeekdayTextFormat(day, base)
        if self.has_data:
            first = date(cal.yearShown(), cal.monthShown(), 1) - timedelta(days=7)
            try:
                days = self.has_data(first, first + timedelta(days=50))
            except Exception:  # a hint only; never break the picker
                days = set()
            for d in days:
                cal.setDateTextFormat(QDate(d.year, d.month, d.day), _char_format(t.text, bold=True))
        today = QDate.currentDate()
        cal.setDateTextFormat(today, _char_format(t.accent, bold=True))


# ------------------------------------------------------------ boxed lists
class BoxedList(QFrame):
    """Rounded card holding rows separated by hairlines."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("BoxedList")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(0)
        self._count = 0

    def add(self, widget: QWidget) -> QWidget:
        if self._count:
            sep = QFrame()
            sep.setObjectName("Separator")
            self.lay.addWidget(sep)
        self.lay.addWidget(widget)
        self._count += 1
        return widget

    def clear(self) -> None:
        while self.lay.count():
            w = self.lay.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        self._count = 0


class ActionRow(QWidget):
    """Title and subtitle on the left, an optional value text and widgets on the right."""

    def __init__(self, title: str = "", subtitle: str = "", icon: QIcon | None = None,
                 suffix: QWidget | list[QWidget] | None = None, icon_size: int = 16, parent=None):
        super().__init__(parent)
        self.setObjectName("Row")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 11, 14, 11)
        h.setSpacing(12)
        self.setMinimumHeight(54)
        if icon is not None:
            h.addWidget(icon_label(icon, icon_size), 0, Qt.AlignmentFlag.AlignVCenter)
            h.addSpacing(4)
        text = QVBoxLayout()
        text.setSpacing(2)
        self.title = QLabel(title)
        self.title.setObjectName("RowTitle")
        self.title.setWordWrap(True)
        self.subtitle = QLabel(subtitle)
        self.subtitle.setObjectName("RowSubtitle")
        self.subtitle.setWordWrap(True)
        self.subtitle.setVisible(bool(subtitle))
        text.addWidget(self.title)
        text.addWidget(self.subtitle)
        h.addLayout(text, 1)
        self.value = QLabel("")
        self.value.setObjectName("RowValue")
        self.value.setVisible(False)
        self.value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        h.addWidget(self.value)
        self.suffix = h
        for w in (suffix if isinstance(suffix, list) else [suffix] if suffix else []):
            h.addWidget(w, 0, Qt.AlignmentFlag.AlignVCenter)

    def set(self, title: str | None = None, subtitle: str | None = None, value: str | None = None,
            strong: bool = False, tone: str | None = None) -> "ActionRow":
        if title is not None:
            self.title.setText(title)
        if subtitle is not None:
            self.subtitle.setText(subtitle)
            self.subtitle.setVisible(bool(subtitle))
        if value is not None:
            self.value.setText(value)
            self.value.setVisible(bool(value))
            name = {"good": "Good", "bad": "Bad", "warn": "Warn"}.get(tone or "",
                                                                       "RowValueStrong" if strong else "RowValue")
            self.value.setObjectName(name)
            self.value.style().unpolish(self.value)
            self.value.style().polish(self.value)
        return self


class PrefGroup(QWidget):
    """A titled group (like GNOME's AdwPreferencesGroup) with a boxed list underneath."""

    def __init__(self, title: str = "", description: str = "", header_suffix: QWidget | None = None,
                 parent=None):
        super().__init__(parent)
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(8)
        if title or header_suffix:
            head = QHBoxLayout()
            texts = QVBoxLayout()
            texts.setSpacing(2)
            self.title = QLabel(title)
            self.title.setObjectName("GroupTitle")
            texts.addWidget(self.title)
            self.desc = QLabel(description)
            self.desc.setObjectName("GroupDesc")
            self.desc.setWordWrap(True)
            self.desc.setVisible(bool(description))
            texts.addWidget(self.desc)
            head.addLayout(texts, 1)
            if header_suffix:
                head.addWidget(header_suffix, 0, Qt.AlignmentFlag.AlignBottom)
            head.setContentsMargins(4, 0, 0, 0)
            v.addLayout(head)
        self.list = BoxedList()
        v.addWidget(self.list)

    def add(self, widget: QWidget) -> QWidget:
        return self.list.add(widget)

    def add_content(self, widget: QWidget, margins: tuple[int, int, int, int] = (18, 14, 18, 12)) -> QWidget:
        """Put a free-form widget (a chart) in the card with padding."""
        holder = QWidget()
        holder.setObjectName("Row")
        lay = QVBoxLayout(holder)
        lay.setContentsMargins(*margins)
        lay.addWidget(widget)
        self.list.add(holder)
        return widget

    def clear(self) -> None:
        self.list.clear()


class ShareBar(QWidget):
    """A small horizontal bar for list rows (fraction 0..1)."""

    def __init__(self, fraction: float = 0.0, color: str | None = None, width: int = 120, parent=None):
        super().__init__(parent)
        self.fraction = max(0.0, min(1.0, fraction))
        self.color = color
        self.setFixedSize(width, 8)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def paintEvent(self, _ev):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(t.hover))
        p.drawRoundedRect(QRectF(0, 0, self.width(), 8), 4, 4)
        if self.fraction > 0:
            p.setBrush(QColor(self.color or t.accent))
            p.drawRoundedRect(QRectF(0, 0, max(8.0, self.width() * self.fraction), 8), 4, 4)
        p.end()


def chip(color: str, size: int = 12) -> QLabel:
    """A rounded colour square, used as a category marker."""
    lbl = QLabel()
    lbl.setFixedSize(size, size)
    lbl.setStyleSheet(f"background:{color}; border-radius:{size // 4}px;")
    return lbl

