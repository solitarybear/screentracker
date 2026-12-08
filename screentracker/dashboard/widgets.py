"""Custom painted charts and small building blocks (no extra chart library)."""

from __future__ import annotations

import math
from dataclasses import dataclass

from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from screentracker.common.timeutil import format_clock, format_duration

from . import theme


def scaled_font(base: QFont, factor: float, bold: bool = False, minimum: float = 9.0) -> QFont:
    """Copy of ``base`` scaled by ``factor`` (works for point- and pixel-sized fonts)."""
    f = QFont(base)
    if f.pointSizeF() > 0:
        f.setPointSizeF(max(minimum * 0.75, f.pointSizeF() * factor))
    else:
        f.setPixelSize(int(max(minimum, (f.pixelSize() if f.pixelSize() > 0 else 13) * factor)))
    if bold:
        f.setBold(True)
    return f


def qcolor(hex_: str, alpha: int | None = None) -> QColor:
    c = QColor(hex_)
    if alpha is not None:
        c.setAlpha(alpha)
    return c


# ---------------------------------------------------------------- containers
class Card(QFrame):
    def __init__(self, title: str | None = None, parent=None, subtitle: str | None = None):
        super().__init__(parent)
        self.setObjectName("Card")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(18, 16, 18, 16)
        self.lay.setSpacing(10)
        if title:
            head = QHBoxLayout()
            self.title_label = QLabel(title)
            self.title_label.setObjectName("H2")
            head.addWidget(self.title_label)
            head.addStretch()
            self.head = head
            if subtitle:
                self.subtitle_label = QLabel(subtitle)
                self.subtitle_label.setObjectName("Faint")
                head.addWidget(self.subtitle_label)
            self.lay.addLayout(head)

    def add(self, widget, stretch: int = 0):
        self.lay.addWidget(widget, stretch)
        return widget


class StatCard(QFrame):
    def __init__(self, label: str, parent=None):
        super().__init__(parent)
        self.setObjectName("Card")
        lay = QVBoxLayout(self)
        lay.setContentsMargins(16, 14, 16, 14)
        lay.setSpacing(2)
        self.label = QLabel(label)
        self.label.setObjectName("StatLabel")
        self.value = QLabel("–")
        self.value.setObjectName("StatValue")
        self.sub = QLabel("")
        self.sub.setObjectName("StatSub")
        self.sub.setWordWrap(True)
        lay.addWidget(self.label)
        lay.addWidget(self.value)
        lay.addWidget(self.sub)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set(self, value: str, sub: str = "", tone: str | None = None):
        self.value.setText(value)
        self.sub.setText(sub)
        self.sub.setObjectName({"good": "Good", "bad": "Bad"}.get(tone or "", "StatSub"))
        self.sub.style().unpolish(self.sub)
        self.sub.style().polish(self.sub)


class Segmented(QWidget):
    """Row of exclusive toggle buttons."""

    changed = pyqtSignal(object)

    def __init__(self, options: list[tuple[str, object]], parent=None):
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        self.buttons: list[tuple[QPushButton, object]] = []
        for text, value in options:
            b = QPushButton(text)
            b.setObjectName("Seg")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _=False, v=value: self.select(v))
            lay.addWidget(b)
            self.buttons.append((b, value))
        if self.buttons:
            self.buttons[0][0].setChecked(True)
        self.value = options[0][1] if options else None

    def select(self, value, emit: bool = True):
        self.value = value
        for b, v in self.buttons:
            b.setChecked(v == value)
        if emit:
            self.changed.emit(value)


# -------------------------------------------------------------------- charts
@dataclass
class BarDatum:
    label: str
    parts: list[tuple[str, float, str]]  # (name, value seconds, colour)
    tooltip_title: str = ""
    highlight: bool = False

    @property
    def total(self) -> float:
        return sum(v for _, v, _ in self.parts)


def _nice_step(max_value_h: float) -> float:
    for step in (0.25, 0.5, 1, 2, 3, 4, 6, 8, 12):
        if max_value_h / step <= 5:
            return step
    return 24


class StackedBarChart(QWidget):
    """Vertical stacked bars (seconds), y-axis in minutes or hours."""

    def __init__(self, parent=None, unit: str = "auto", min_height: int = 210):
        super().__init__(parent)
        self.data: list[BarDatum] = []
        self.unit = unit
        self.goal_line: float | None = None
        self.setMinimumHeight(min_height)
        self.setMouseTracking(True)
        self._bars: list[tuple[QRectF, int]] = []
        self._hover = -1
        self.label_every = 1

    def set_data(self, data: list[BarDatum], label_every: int = 1, goal_line: float | None = None):
        self.data = data
        self.label_every = max(1, label_every)
        self.goal_line = goal_line
        self.update()

    def _fmt_axis(self, seconds: float, in_hours: bool) -> str:
        if in_hours:
            h = seconds / 3600
            return f"{h:g}h"
        return f"{int(seconds // 60)}m"

    def paintEvent(self, _ev):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        left, right, top, bottom = 40, 8, 10, 24
        plot = QRectF(left, top, w - left - right, h - top - bottom)
        max_total = max([d.total for d in self.data] + [self.goal_line or 0, 1.0])
        in_hours = self.unit == "hours" or (self.unit == "auto" and max_total > 3600 * 1.5)
        if in_hours:
            step = _nice_step(max_total / 3600) * 3600
        else:
            mins = max_total / 60
            step = next((s for s in (5, 10, 15, 20, 30) if mins / s <= 4), 60) * 60
        top_val = max(step, math.ceil(max_total / step) * step)
        small = scaled_font(self.font(), 0.78)
        p.setFont(small)
        # grid
        v = 0.0
        while v <= top_val + 1e-6:
            y = plot.bottom() - plot.height() * v / top_val
            p.setPen(QPen(qcolor(t.grid), 1))
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            p.setPen(qcolor(t.faint))
            p.drawText(QRectF(0, y - 8, left - 6, 16),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self._fmt_axis(v, in_hours))
            v += step
        if not self.data:
            p.end()
            return
        n = len(self.data)
        slot = plot.width() / n
        bar_w = max(2.0, min(34.0, slot * 0.66))
        self._bars = []
        for i, d in enumerate(self.data):
            x = plot.left() + slot * i + (slot - bar_w) / 2
            y = plot.bottom()
            hovered = i == self._hover
            for j, (_name, val, col) in enumerate(d.parts):
                if val <= 0:
                    continue
                bh = plot.height() * val / top_val
                rect = QRectF(x, y - bh, bar_w, bh)
                c = qcolor(col)
                if self._hover >= 0 and not hovered:
                    c.setAlpha(150)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(c)
                is_top = all(v2 <= 0 for _, v2, _ in d.parts[j + 1:])
                if is_top and bh > 6:
                    r = min(4.0, bar_w / 2)
                    p.drawRoundedRect(rect, r, r)
                    p.drawRect(QRectF(x, y - bh + r, bar_w, bh - r))
                else:
                    p.drawRect(rect)
                y -= bh
            self._bars.append((QRectF(plot.left() + slot * i, plot.top(), slot, plot.height()), i))
            if i % self.label_every == 0 or d.highlight:
                p.setPen(qcolor(t.text if d.highlight else t.faint))
                p.drawText(QRectF(plot.left() + slot * i - 20, plot.bottom() + 4, slot + 40, 16),
                           Qt.AlignmentFlag.AlignHCenter, d.label)
        if self.goal_line:
            gy = plot.bottom() - plot.height() * self.goal_line / top_val
            pen = QPen(qcolor(t.good), 1.2, Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.drawLine(QPointF(plot.left(), gy), QPointF(plot.right(), gy))
        p.end()

    def mouseMoveEvent(self, ev):
        pos = ev.position()
        idx = next((i for r, i in self._bars if r.contains(pos)), -1)
        if idx != self._hover:
            self._hover = idx
            self.update()
        if idx >= 0:
            d = self.data[idx]
            lines = [f"<b>{d.tooltip_title or d.label}</b> — {format_duration(d.total)}"]
            for name, val, col in sorted(d.parts, key=lambda x: -x[1]):
                if val >= 30:
                    lines.append(f"<span style='color:{col}'>■</span> {name}: {format_duration(val)}")
            QToolTip.showText(ev.globalPosition().toPoint(), "<br>".join(lines), self)
        else:
            QToolTip.hideText()

    def leaveEvent(self, _ev):
        self._hover = -1
        self.update()


class DonutChart(QWidget):
    def __init__(self, parent=None, size: int = 170):
        super().__init__(parent)
        self.parts: list[tuple[str, float, str]] = []
        self.center_title = ""
        self.center_sub = ""
        self.setMinimumSize(size, size)
        self.setMouseTracking(True)
        self._hover = -1

    def set_data(self, parts, center_title: str = "", center_sub: str = ""):
        self.parts = [p for p in parts if p[1] > 0]
        self.center_title, self.center_sub = center_title, center_sub
        self.update()

    def _geometry(self) -> tuple[QRectF, float]:
        side = min(self.width(), self.height()) - 8
        rect = QRectF((self.width() - side) / 2, (self.height() - side) / 2, side, side)
        return rect, max(12.0, side * 0.13)

    def paintEvent(self, _ev):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect, thick = self._geometry()
        inner = rect.adjusted(thick / 2, thick / 2, -thick / 2, -thick / 2)
        total = sum(v for _, v, _ in self.parts)
        if total <= 0:
            p.setPen(QPen(qcolor(t.surface2), thick))
            p.drawArc(inner, 0, 360 * 16)
        else:
            angle = 90.0
            gap = 1.2 if len(self.parts) > 1 else 0
            for i, (_name, val, col) in enumerate(self.parts):
                span = 360.0 * val / total
                pen = QPen(qcolor(col), thick + (4 if i == self._hover else 0))
                pen.setCapStyle(Qt.PenCapStyle.FlatCap)
                p.setPen(pen)
                p.drawArc(inner, int((angle - gap / 2) * 16), int(-(span - gap) * 16))
                angle -= span
        p.setPen(qcolor(t.text))
        p.setFont(scaled_font(self.font(), 1.45, bold=True))
        p.drawText(rect.adjusted(0, -12, 0, -12), Qt.AlignmentFlag.AlignCenter, self.center_title)
        p.setFont(scaled_font(self.font(), 0.88))
        p.setPen(qcolor(t.muted))
        p.drawText(rect.adjusted(0, 22, 0, 22), Qt.AlignmentFlag.AlignCenter, self.center_sub)
        p.end()

    def mouseMoveEvent(self, ev):
        rect, thick = self._geometry()
        c = rect.center()
        dx, dy = ev.position().x() - c.x(), c.y() - ev.position().y()
        r = math.hypot(dx, dy)
        idx = -1
        total = sum(v for _, v, _ in self.parts)
        if total and rect.width() / 2 - thick - 4 <= r <= rect.width() / 2 + 4:
            ang = (90 - math.degrees(math.atan2(dy, dx))) % 360
            acc = 0.0
            for i, (_n, v, _c) in enumerate(self.parts):
                acc += 360 * v / total
                if ang <= acc:
                    idx = i
                    break
        if idx != self._hover:
            self._hover = idx
            self.update()
        if idx >= 0:
            n, v, col = self.parts[idx]
            QToolTip.showText(ev.globalPosition().toPoint(),
                              f"<span style='color:{col}'>■</span> <b>{n}</b><br>{format_duration(v)} "
                              f"({100 * v / total:.0f}%)", self)
        else:
            QToolTip.hideText()

    def leaveEvent(self, _ev):
        self._hover = -1
        self.update()


class Legend(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(0, 0, 0, 0)
        self.lay.setSpacing(6)

    def set_items(self, items: list[tuple[str, str, str]]):
        """``(colour, name, right-hand text)``."""
        while self.lay.count():
            w = self.lay.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        for col, name, right in items:
            row = QWidget()
            h = QHBoxLayout(row)
            h.setContentsMargins(0, 0, 0, 0)
            dot = QLabel("●")
            dot.setStyleSheet(f"color:{col}; font-size: 12px;")
            lab = QLabel(name)
            val = QLabel(right)
            val.setObjectName("Muted")
            h.addWidget(dot)
            h.addWidget(lab, 1)
            h.addWidget(val)
            self.lay.addWidget(row)
        self.lay.addStretch()


class Timeline(QWidget):
    """A day strip: coloured blocks for active time, grey for idle."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.blocks = []
        self.start = 0.0
        self.end = 1.0
        self.setMinimumHeight(64)
        self.setMouseTracking(True)
        self._rects: list[tuple[QRectF, object]] = []

    def set_data(self, blocks, start: float, end: float):
        self.blocks = blocks
        if blocks:
            # zoom to the used part of the day, rounded to whole hours
            first = min(b.start for b in blocks)
            last = max(b.end for b in blocks)
            start = max(start, first - (first - start) % 3600)
            end = min(end, last + (3600 - (last - start) % 3600) % 3600)
            if end - start < 3 * 3600:
                end = min(start + 3 * 3600, max(end, start + 3600))
        self.start, self.end = start, max(end, start + 1)
        self.update()

    def paintEvent(self, _ev):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        bar = QRectF(0, 6, w, self.height() - 30)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcolor(t.surface2))
        p.drawRoundedRect(bar, 6, 6)
        span = self.end - self.start
        self._rects = []
        for b in self.blocks:
            x1 = bar.left() + bar.width() * (b.start - self.start) / span
            x2 = bar.left() + bar.width() * (b.end - self.start) / span
            if x2 - x1 < 0.6:
                x2 = x1 + 0.6
            r = QRectF(x1, bar.top(), x2 - x1, bar.height())
            if b.state == "idle":
                p.setBrush(QBrush(qcolor(t.idle), Qt.BrushStyle.BDiagPattern))
            else:
                p.setBrush(qcolor(b.color))
            p.drawRect(r)
            self._rects.append((r, b))
        # hour ticks
        small = scaled_font(self.font(), 0.78)
        p.setFont(small)
        hours = span / 3600
        every = 1 if hours <= 12 else 2 if hours <= 20 else 3
        first_hour = self.start + (3600 - (self.start % 3600)) % 3600
        # align to local hours
        from datetime import datetime, timedelta
        dt = datetime.fromtimestamp(self.start).replace(minute=0, second=0, microsecond=0)
        if dt.timestamp() < self.start:
            dt += timedelta(hours=1)
        del first_hour
        while dt.timestamp() <= self.end:
            if dt.hour % every == 0:
                x = bar.left() + bar.width() * (dt.timestamp() - self.start) / span
                p.setPen(QPen(qcolor(t.border), 1))
                p.drawLine(QPointF(x, bar.bottom()), QPointF(x, bar.bottom() + 4))
                p.setPen(qcolor(t.faint))
                lx = min(max(x - 20, 0), w - 40)
                p.drawText(QRectF(lx, bar.bottom() + 5, 40, 16), Qt.AlignmentFlag.AlignHCenter,
                           dt.strftime("%H:%M"))
            dt += timedelta(hours=1)
        if not self.blocks:
            p.setPen(qcolor(t.faint))
            p.drawText(bar, Qt.AlignmentFlag.AlignCenter, "No activity recorded")
        p.end()

    def mouseMoveEvent(self, ev):
        pos = ev.position()
        hit = None
        for r, b in self._rects:
            if r.adjusted(-1.5, 0, 1.5, 0).contains(pos):
                hit = b
        if hit is not None:
            title = hit.title.replace("<", "&lt;")[:90] if hit.title else ""
            state = " (idle)" if hit.state == "idle" else ""
            QToolTip.showText(
                ev.globalPosition().toPoint(),
                f"<b>{hit.app}</b>{state}<br><span style='color:{hit.color}'>■</span> {hit.category}<br>"
                f"{format_clock(hit.start)} – {format_clock(hit.end)} · {format_duration(hit.duration)}"
                + (f"<br><i>{title}</i>" if title else ""),
                self,
            )
        else:
            QToolTip.hideText()


class UsageList(QWidget):
    """Rows of: colour dot, name, sub text, proportional bar, duration."""

    def __init__(self, parent=None, max_rows: int = 8):
        super().__init__(parent)
        self.rows: list[tuple[str, str, float, str, str]] = []
        self.max_rows = max_rows
        self.row_h = 40
        self.setMouseTracking(True)
        self.empty_text = "Nothing here yet"

    def sizeHint(self):
        from PyQt6.QtCore import QSize
        return QSize(300, max(60, len(self.rows) * self.row_h))

    def minimumSizeHint(self):
        return self.sizeHint()

    def set_rows(self, rows: list[tuple[str, str, float, str, str]]):
        """``(name, sub, seconds, colour, right-text)``; right-text defaults to duration."""
        self.rows = rows[: self.max_rows]
        self.setMinimumHeight(max(60, len(self.rows) * self.row_h))
        self.updateGeometry()
        self.update()

    def paintEvent(self, _ev):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        if not self.rows:
            p.setPen(qcolor(t.faint))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, self.empty_text)
            p.end()
            return
        top = max(r[2] for r in self.rows) or 1
        f = QFont(self.font())
        small = scaled_font(self.font(), 0.82)
        fm0 = p.fontMetrics()
        right_w = max(70, max(fm0.horizontalAdvance(r[4] or format_duration(r[2])) for r in self.rows) + 6)
        for i, (name, sub, secs, col, right) in enumerate(self.rows):
            y = i * self.row_h
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor(col))
            p.drawEllipse(QRectF(0, y + 7, 9, 9))
            p.setFont(f)
            p.setPen(qcolor(t.text))
            fm = p.fontMetrics()
            name_txt = fm.elidedText(name, Qt.TextElideMode.ElideRight, int(w - right_w - 120))
            p.drawText(QRectF(16, y, w - right_w - 16, 22), Qt.AlignmentFlag.AlignVCenter, name_txt)
            if sub:
                p.setFont(small)
                p.setPen(qcolor(t.faint))
                name_w = fm.horizontalAdvance(name_txt)
                sub_txt = p.fontMetrics().elidedText(sub, Qt.TextElideMode.ElideRight,
                                                      int(max(0, w - right_w - 30 - name_w)))
                p.drawText(QRectF(24 + name_w, y, w - right_w - 30 - name_w, 22),
                           Qt.AlignmentFlag.AlignVCenter, sub_txt)
            p.setFont(f)
            p.setPen(qcolor(t.muted))
            p.drawText(QRectF(w - right_w, y, right_w, 22),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter,
                       right or format_duration(secs))
            track = QRectF(16, y + 25, w - 16, 5)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor(t.surface2))
            p.drawRoundedRect(track, 2.5, 2.5)
            p.setBrush(qcolor(col))
            p.drawRoundedRect(QRectF(track.left(), track.top(), max(4.0, track.width() * secs / top), 5), 2.5, 2.5)
        p.end()


class ProgressRing(QWidget):
    def __init__(self, parent=None, size: int = 64):
        super().__init__(parent)
        self.value = 0.0
        self.color = None
        self.setFixedSize(size, size)

    def set_value(self, fraction: float, color: str | None = None):
        self.value = max(0.0, fraction)
        self.color = color
        self.update()

    def paintEvent(self, _ev):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(5, 5, self.width() - 10, self.height() - 10)
        p.setPen(QPen(qcolor(t.surface2), 7))
        p.drawArc(r, 0, 360 * 16)
        pen = QPen(qcolor(self.color or t.accent), 7)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        p.setPen(pen)
        p.drawArc(r, 90 * 16, int(-360 * 16 * min(1.0, self.value)))
        p.setPen(qcolor(t.text))
        f = QFont(self.font())
        f.setBold(True)
        p.setFont(f)
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, f"{int(round(self.value * 100))}%")
        p.end()
