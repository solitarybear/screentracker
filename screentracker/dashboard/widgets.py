"""Custom painted charts and small building blocks (no chart library)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timedelta

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import (
    QFrame,
    QGridLayout,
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


def scaled_font(base: QFont, factor: float, bold: bool = False, weight: int | None = None,
                minimum: float = 10.0) -> QFont:
    """Copy of ``base`` scaled by ``factor`` (works for point- and pixel-sized fonts)."""
    f = QFont(base)
    if f.pointSizeF() > 0:
        f.setPointSizeF(max(minimum * 0.75, f.pointSizeF() * factor))
    else:
        f.setPixelSize(int(max(minimum, (f.pixelSize() if f.pixelSize() > 0 else 14) * factor)))
    if bold:
        f.setBold(True)
    if weight is not None:
        f.setWeight(QFont.Weight(weight))
    return f


def qcolor(hex_: str, alpha: int | None = None) -> QColor:
    c = QColor(hex_)
    if alpha is not None:
        c.setAlpha(alpha)
    return c


def _esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


# ---------------------------------------------------------------- containers
class Card(QFrame):
    """A raised panel with an optional heading and a one-line note on the right."""

    def __init__(self, title: str | None = None, parent=None, subtitle: str | None = None,
                 hero: bool = False):
        super().__init__(parent)
        self.setObjectName("Hero" if hero else "Panel")
        self.lay = QVBoxLayout(self)
        pad = 26 if hero else 20
        self.lay.setContentsMargins(pad, pad - 4, pad, pad - 2)
        self.lay.setSpacing(12)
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


class FigureList(QWidget):
    """Label / value / note rows: denser and easier to scan than a row of tiles."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setHorizontalSpacing(18)
        self.grid.setVerticalSpacing(9)
        self.grid.setColumnStretch(2, 1)
        self._rows: dict[str, tuple[QLabel, QLabel, QLabel]] = {}

    def row(self, key: str, label: str) -> None:
        r = len(self._rows)
        lab, val, note = QLabel(label), QLabel("–"), QLabel("")
        lab.setObjectName("FigLabel")
        val.setObjectName("FigValue")
        note.setObjectName("FigNote")
        val.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.grid.addWidget(lab, r, 0)
        self.grid.addWidget(val, r, 1)
        self.grid.addWidget(note, r, 2)
        self._rows[key] = (lab, val, note)

    def set(self, key: str, value: str, note: str = "", tone: str | None = None) -> None:
        _lab, val, n = self._rows[key]
        val.setText(value)
        n.setText(note)
        n.setObjectName({"good": "Good", "bad": "Bad"}.get(tone or "", "FigNote"))
        n.style().unpolish(n)
        n.style().polish(n)


class Figure(QWidget):
    """A single headline figure: large light numerals over a short label."""

    def __init__(self, label: str, parent=None):
        super().__init__(parent)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(2)
        self.value = QLabel("–")
        self.value.setObjectName("BigFig")
        self.label = QLabel(label)
        self.label.setObjectName("FigLabel")
        self.note = QLabel("")
        self.note.setObjectName("FigNote")
        self.note.setWordWrap(True)
        for w in (self.value, self.label, self.note):
            lay.addWidget(w)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def set(self, value: str, note: str = "", tone: str | None = None):
        self.value.setText(value)
        self.note.setText(note)
        self.note.setObjectName({"good": "Good", "bad": "Bad"}.get(tone or "", "FigNote"))
        self.note.style().unpolish(self.note)
        self.note.style().polish(self.note)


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


# ------------------------------------------------------------------- day dial
class DayDial(QWidget):
    """A 24-hour clock face. Active time is drawn as category-coloured arcs,
    idle time as a faint inner track, and a brass hand marks the current time.
    The centre reads out the total, or whatever the pointer is over."""

    def __init__(self, parent=None, size: int = 320):
        super().__init__(parent)
        self.blocks = []
        self.day_start = 0.0
        self.now: float | None = None
        self.total_text = "0m"
        self.caption = "active"
        self._hover = None
        self.setMinimumSize(size, size)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def sizeHint(self):
        return QSize(self.minimumWidth(), self.minimumHeight())

    def set_data(self, blocks, day_start: float, total_text: str, caption: str, now: float | None):
        self.blocks = blocks
        self.day_start = day_start
        self.total_text = total_text
        self.caption = caption
        self.now = now
        self._hover = None
        self.update()

    # geometry ---------------------------------------------------------
    def _geo(self):
        side = min(self.width(), self.height())
        c = QPointF(self.width() / 2, self.height() / 2)
        r_outer = side / 2 - 26          # room for hour labels
        thick = max(16.0, side * 0.07)
        return c, r_outer, thick

    def _angle(self, ts: float) -> float:
        """Qt angle in degrees (0 = 3 o'clock, CCW positive) with midnight at the top."""
        frac = (ts - self.day_start) / 86400.0
        return 90.0 - 360.0 * frac

    def paintEvent(self, _ev):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        c, r_out, thick = self._geo()
        r_mid = r_out - thick / 2
        ring = QRectF(c.x() - r_mid, c.y() - r_mid, 2 * r_mid, 2 * r_mid)
        r_idle = r_out - thick - 7
        idle_ring = QRectF(c.x() - r_idle, c.y() - r_idle, 2 * r_idle, 2 * r_idle)

        # track
        pen = QPen(qcolor(t.panel2), thick)
        pen.setCapStyle(Qt.PenCapStyle.FlatCap)
        p.setPen(pen)
        p.drawArc(ring, 0, 360 * 16)

        # hour ticks + labels
        small = scaled_font(self.font(), 0.86)
        p.setFont(small)
        for h in range(24):
            ang = math.radians(90 - 15 * h)
            major = h % 6 == 0
            r1, r2 = r_out + 4, r_out + (10 if major else 7)
            p.setPen(QPen(qcolor(t.faint if major else t.line), 1.4 if major else 1))
            p.drawLine(QPointF(c.x() + r1 * math.cos(ang), c.y() - r1 * math.sin(ang)),
                       QPointF(c.x() + r2 * math.cos(ang), c.y() - r2 * math.sin(ang)))
            if major:
                rl = r_out + 19
                pos = QPointF(c.x() + rl * math.cos(ang), c.y() - rl * math.sin(ang))
                p.setPen(qcolor(t.faint))
                p.drawText(QRectF(pos.x() - 14, pos.y() - 9, 28, 18), Qt.AlignmentFlag.AlignCenter, f"{h:02d}")

        # blocks
        for b in self.blocks:
            a1 = self._angle(b.start)
            span = -360.0 * max(b.end - b.start, 45.0) / 86400.0  # keep tiny blocks visible
            if b.state == "idle":
                pen = QPen(qcolor(t.idle), 5)
                pen.setCapStyle(Qt.PenCapStyle.FlatCap)
                p.setPen(pen)
                p.drawArc(idle_ring, int(a1 * 16), int(span * 16))
            else:
                hovered = self._hover is b
                pen = QPen(qcolor(b.color), thick + (6 if hovered else 0))
                pen.setCapStyle(Qt.PenCapStyle.FlatCap)
                p.setPen(pen)
                p.drawArc(ring, int(a1 * 16), int(span * 16))

        # now hand
        if self.now is not None:
            ang = math.radians(self._angle(self.now))
            r1, r2 = r_idle - 12, r_out + 3
            hand = QPen(qcolor(t.brass), 2.2)
            hand.setCapStyle(Qt.PenCapStyle.RoundCap)
            p.setPen(hand)
            p.drawLine(QPointF(c.x() + r1 * math.cos(ang), c.y() - r1 * math.sin(ang)),
                       QPointF(c.x() + r2 * math.cos(ang), c.y() - r2 * math.sin(ang)))
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor(t.brass))
            p.drawEllipse(QPointF(c.x() + r1 * math.cos(ang), c.y() - r1 * math.sin(ang)), 3.5, 3.5)

        # centre readout
        inner_w = 2 * (r_idle - 16)
        box = QRectF(c.x() - inner_w / 2, c.y() - inner_w / 2, inner_w, inner_w)
        if self._hover is not None:
            b = self._hover
            p.setPen(qcolor(b.color if b.state == "active" else t.muted))
            p.setFont(scaled_font(self.font(), 1.15, bold=True))
            fm = p.fontMetrics()
            name = fm.elidedText(b.app if b.state == "active" else f"Idle in {b.app}",
                                 Qt.TextElideMode.ElideRight, int(inner_w))
            p.drawText(QRectF(box.left(), c.y() - 34, inner_w, 24), Qt.AlignmentFlag.AlignCenter, name)
            p.setPen(qcolor(t.text))
            p.setFont(scaled_font(self.font(), 1.9, weight=300))
            p.drawText(QRectF(box.left(), c.y() - 12, inner_w, 40), Qt.AlignmentFlag.AlignCenter,
                       format_duration(b.duration))
            p.setPen(qcolor(t.muted))
            p.setFont(scaled_font(self.font(), 0.93))
            p.drawText(QRectF(box.left(), c.y() + 28, inner_w, 20), Qt.AlignmentFlag.AlignCenter,
                       f"{format_clock(b.start)} to {format_clock(b.end)}")
        else:
            p.setPen(qcolor(t.text))
            p.setFont(scaled_font(self.font(), 3.0, weight=300))
            p.drawText(QRectF(box.left(), c.y() - 36, inner_w, 56), Qt.AlignmentFlag.AlignCenter, self.total_text)
            p.setPen(qcolor(t.muted))
            p.setFont(scaled_font(self.font(), 1.0))
            p.drawText(QRectF(box.left(), c.y() + 22, inner_w, 22), Qt.AlignmentFlag.AlignCenter, self.caption)
        p.end()

    def mouseMoveEvent(self, ev):
        c, r_out, thick = self._geo()
        dx, dy = ev.position().x() - c.x(), c.y() - ev.position().y()
        r = math.hypot(dx, dy)
        hit = None
        r_idle = r_out - thick - 7
        if r_idle - 8 <= r <= r_out + 6:
            deg_from_top = (90 - math.degrees(math.atan2(dy, dx))) % 360
            ts = self.day_start + deg_from_top / 360.0 * 86400.0
            want_idle = r < r_out - thick - 1
            tolerance = 86400.0 / 360.0 * 1.2  # ~1.2 degrees
            best = None
            for b in self.blocks:
                if (b.state == "idle") != want_idle:
                    continue
                if b.start - tolerance <= ts <= b.end + tolerance:
                    d = 0 if b.start <= ts <= b.end else min(abs(ts - b.start), abs(ts - b.end))
                    if best is None or d < best[0]:
                        best = (d, b)
            hit = best[1] if best else None
        if hit is not self._hover:
            self._hover = hit
            self.update()
        if hit is not None and hit.title:
            QToolTip.showText(ev.globalPosition().toPoint(), _esc(hit.title[:100]), self)
        else:
            QToolTip.hideText()

    def leaveEvent(self, _ev):
        self._hover = None
        self.update()


# -------------------------------------------------------------- bar charts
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
        if max_value_h / step <= 4:
            return step
    return 24


class StackedBarChart(QWidget):
    """Vertical stacked bars (seconds), y-axis in minutes or hours."""

    def __init__(self, parent=None, unit: str = "auto", min_height: int = 220):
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

    @staticmethod
    def _fmt_axis(seconds: float, in_hours: bool) -> str:
        return f"{seconds / 3600:g}h" if in_hours else f"{int(seconds // 60)}m"

    def paintEvent(self, _ev):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w, h = self.width(), self.height()
        left, right, top, bottom = 42, 6, 12, 28
        plot = QRectF(left, top, w - left - right, h - top - bottom)
        max_total = max([d.total for d in self.data] + [self.goal_line or 0, 1.0])
        in_hours = self.unit == "hours" or (self.unit == "auto" and max_total > 3600 * 1.5)
        if in_hours:
            step = _nice_step(max_total / 3600) * 3600
        else:
            mins = max_total / 60
            step = next((s for s in (5, 10, 15, 20, 30) if mins / s <= 4), 60) * 60
        top_val = max(step, math.ceil(max_total / step) * step)
        p.setFont(scaled_font(self.font(), 0.88))
        v = 0.0
        while v <= top_val + 1e-6:
            y = plot.bottom() - plot.height() * v / top_val
            p.setPen(QPen(qcolor(t.line), 1, Qt.PenStyle.SolidLine if v == 0 else Qt.PenStyle.DotLine))
            p.drawLine(QPointF(plot.left(), y), QPointF(plot.right(), y))
            p.setPen(qcolor(t.faint))
            p.drawText(QRectF(0, y - 9, left - 8, 18),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self._fmt_axis(v, in_hours))
            v += step
        if not self.data:
            p.end()
            return
        n = len(self.data)
        slot = plot.width() / n
        bar_w = max(3.0, min(28.0, slot * 0.58))
        self._bars = []
        for i, d in enumerate(self.data):
            x = plot.left() + slot * i + (slot - bar_w) / 2
            y = plot.bottom()
            dim = self._hover >= 0 and i != self._hover
            parts = [(nm, val, col) for nm, val, col in d.parts if val > 0]
            for j, (_name, val, col) in enumerate(parts):
                bh = plot.height() * val / top_val
                c = qcolor(col, 110 if dim else None)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(c)
                rect = QRectF(x, y - bh, bar_w, max(0.0, bh - (1.0 if j < len(parts) - 1 else 0)))
                if j == len(parts) - 1 and bh > 5:
                    r = min(3.0, bar_w / 2)
                    p.drawRoundedRect(rect, r, r)
                    p.drawRect(QRectF(x, y - bh + r, bar_w, bh - r))
                else:
                    p.drawRect(rect)
                y -= bh
            self._bars.append((QRectF(plot.left() + slot * i, plot.top(), slot, plot.height()), i))
            if i % self.label_every == 0 or d.highlight:
                if d.highlight:
                    p.setPen(qcolor(t.brass))
                    p.setFont(scaled_font(self.font(), 0.88, bold=True))
                else:
                    p.setPen(qcolor(t.faint))
                    p.setFont(scaled_font(self.font(), 0.88))
                p.drawText(QRectF(plot.left() + slot * i - 20, plot.bottom() + 6, slot + 40, 18),
                           Qt.AlignmentFlag.AlignHCenter, d.label)
        if self.goal_line:
            gy = plot.bottom() - plot.height() * self.goal_line / top_val
            p.setPen(QPen(qcolor(t.brass), 1.4, Qt.PenStyle.DashLine))
            p.drawLine(QPointF(plot.left(), gy), QPointF(plot.right(), gy))
            p.setFont(scaled_font(self.font(), 0.82))
            p.drawText(QRectF(plot.right() - 60, gy - 18, 60, 16), Qt.AlignmentFlag.AlignRight, "goal")
        p.end()

    def mouseMoveEvent(self, ev):
        pos = ev.position()
        idx = next((i for r, i in self._bars if r.contains(pos)), -1)
        if idx != self._hover:
            self._hover = idx
            self.update()
        if idx >= 0:
            d = self.data[idx]
            lines = [f"<b>{d.tooltip_title or d.label}</b>&nbsp;&nbsp;{format_duration(d.total)}"]
            for name, val, col in sorted(d.parts, key=lambda x: -x[1]):
                if val >= 30:
                    lines.append(f"<span style='color:{col}'>●</span> {name}&nbsp;&nbsp;{format_duration(val)}")
            QToolTip.showText(ev.globalPosition().toPoint(), "<br>".join(lines), self)
        else:
            QToolTip.hideText()

    def leaveEvent(self, _ev):
        self._hover = -1
        self.update()


class CategoryBar(QWidget):
    """One horizontal bar split by category, with a two-column legend under it."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.items: list[tuple[str, float, str]] = []
        self.row_h = 30
        self.bar_h = 14
        self.setMouseTracking(True)
        self._segs: list[tuple[QRectF, int]] = []
        self._hover = -1

    def set_data(self, items: list[tuple[str, float, str]]):
        self.items = [i for i in items if i[1] > 0]
        self._hover = -1
        self.setMinimumHeight(self._height())
        self.updateGeometry()
        self.update()

    def _height(self) -> int:
        rows = math.ceil(len(self.items) / 2) or 1
        return self.bar_h + 18 + rows * self.row_h

    def sizeHint(self):
        return QSize(360, self._height())

    def paintEvent(self, _ev):
        t = theme.current()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w = self.width()
        total = sum(v for _, v, _ in self.items)
        if total <= 0:
            p.setPen(qcolor(t.faint))
            p.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "No active time yet")
            p.end()
            return
        x = 0.0
        self._segs = []
        gap = 2.0
        for i, (_n, v, col) in enumerate(self.items):
            seg_w = max(2.0, (w - gap * (len(self.items) - 1)) * v / total)
            rect = QRectF(x, 0, seg_w, self.bar_h)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor(col, 120 if self._hover >= 0 and i != self._hover else None))
            p.drawRoundedRect(rect, 3, 3)
            self._segs.append((rect, i))
            x += seg_w + gap
        col_w = min((w - 48) / 2, 330.0)
        p.setFont(self.font())
        fm = p.fontMetrics()
        for i, (name, v, col) in enumerate(self.items):
            r, c = divmod(i, 2)
            ox = c * (col_w + 48)
            oy = self.bar_h + 18 + r * self.row_h
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor(col))
            p.drawRoundedRect(QRectF(ox, oy + 5, 10, 10), 2.5, 2.5)
            p.setPen(qcolor(t.text))
            right = f"{format_duration(v)}"
            pct = f"{100 * v / total:.0f}%"
            pct_w = fm.horizontalAdvance("100%")
            right_w = fm.horizontalAdvance(right)
            name_w = col_w - 18 - right_w - pct_w - 14
            p.drawText(QRectF(ox + 18, oy, name_w, 20), Qt.AlignmentFlag.AlignVCenter,
                       fm.elidedText(name, Qt.TextElideMode.ElideRight, int(name_w)))
            p.drawText(QRectF(ox + col_w - pct_w - 10 - right_w, oy, right_w, 20),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, right)
            p.setPen(qcolor(t.faint))
            p.drawText(QRectF(ox + col_w - pct_w, oy, pct_w, 20),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, pct)
        p.end()

    def mouseMoveEvent(self, ev):
        idx = next((i for r, i in self._segs if r.adjusted(0, -4, 0, 4).contains(ev.position())), -1)
        if idx != self._hover:
            self._hover = idx
            self.update()
        if idx >= 0:
            n, v, _c = self.items[idx]
            QToolTip.showText(ev.globalPosition().toPoint(), f"<b>{_esc(n)}</b>&nbsp;&nbsp;{format_duration(v)}", self)
        else:
            QToolTip.hideText()

    def leaveEvent(self, _ev):
        self._hover = -1
        self.update()


# ------------------------------------------------------------------ timeline
class Timeline(QWidget):
    """A linear day strip: coloured blocks for active time, hatched for idle."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.blocks = []
        self.start = 0.0
        self.end = 1.0
        self.setMinimumHeight(66)
        self.setMouseTracking(True)
        self._rects: list[tuple[QRectF, object]] = []

    def set_data(self, blocks, start: float, end: float):
        self.blocks = blocks
        if blocks:  # zoom to the used part of the day, rounded to whole hours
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
        bar = QRectF(0, 4, w, self.height() - 30)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(qcolor(t.panel2))
        p.drawRoundedRect(bar, 5, 5)
        span = self.end - self.start
        self._rects = []
        for b in self.blocks:
            x1 = bar.left() + bar.width() * (b.start - self.start) / span
            x2 = max(x1 + 0.8, bar.left() + bar.width() * (b.end - self.start) / span)
            r = QRectF(x1, bar.top(), x2 - x1, bar.height())
            p.setBrush(QBrush(qcolor(t.idle), Qt.BrushStyle.BDiagPattern) if b.state == "idle" else qcolor(b.color))
            p.drawRect(r)
            self._rects.append((r, b))
        p.setFont(scaled_font(self.font(), 0.86))
        hours = span / 3600
        every = 1 if hours <= 12 else 2 if hours <= 20 else 3
        dt = datetime.fromtimestamp(self.start).replace(minute=0, second=0, microsecond=0)
        if dt.timestamp() < self.start:
            dt += timedelta(hours=1)
        while dt.timestamp() <= self.end:
            if dt.hour % every == 0:
                x = bar.left() + bar.width() * (dt.timestamp() - self.start) / span
                p.setPen(QPen(qcolor(t.line), 1))
                p.drawLine(QPointF(x, bar.bottom()), QPointF(x, bar.bottom() + 4))
                p.setPen(qcolor(t.faint))
                lx = min(max(x - 20, 0), w - 40)
                p.drawText(QRectF(lx, bar.bottom() + 6, 40, 18), Qt.AlignmentFlag.AlignHCenter, dt.strftime("%H:%M"))
            dt += timedelta(hours=1)
        if not self.blocks:
            p.setPen(qcolor(t.faint))
            p.drawText(bar, Qt.AlignmentFlag.AlignCenter, "No activity recorded")
        p.end()

    def mouseMoveEvent(self, ev):
        hit = None
        for r, b in self._rects:
            if r.adjusted(-1.5, 0, 1.5, 0).contains(ev.position()):
                hit = b
        if hit is not None:
            title = _esc(hit.title[:90]) if hit.title else ""
            state = " (idle)" if hit.state == "idle" else ""
            QToolTip.showText(
                ev.globalPosition().toPoint(),
                f"<b>{_esc(hit.app)}</b>{state}<br><span style='color:{hit.color}'>●</span> {hit.category}<br>"
                f"{format_clock(hit.start)} to {format_clock(hit.end)}, {format_duration(hit.duration)}"
                + (f"<br><i>{title}</i>" if title else ""),
                self,
            )
        else:
            QToolTip.hideText()


# ----------------------------------------------------------------- usage list
class UsageList(QWidget):
    """Ranked rows: colour mark, name, secondary text, duration and a thin share bar."""

    def __init__(self, parent=None, max_rows: int = 8):
        super().__init__(parent)
        self.rows: list[tuple[str, str, float, str, str]] = []
        self.max_rows = max_rows
        self.row_h = 46
        self.empty_text = "Nothing here yet"

    def sizeHint(self):
        return QSize(300, max(64, len(self.rows) * self.row_h))

    def minimumSizeHint(self):
        return self.sizeHint()

    def set_rows(self, rows: list[tuple[str, str, float, str, str]]):
        """``(name, sub, seconds, colour, right-text)``; right-text defaults to the duration."""
        self.rows = rows[: self.max_rows]
        self.setMinimumHeight(self.sizeHint().height())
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
        small = scaled_font(self.font(), 0.88)
        p.setFont(f)
        fm = p.fontMetrics()
        right_w = max(fm.horizontalAdvance(r[4] or format_duration(r[2])) for r in self.rows) + 8
        for i, (name, sub, secs, col, right) in enumerate(self.rows):
            y = i * self.row_h
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor(col))
            p.drawRoundedRect(QRectF(0, y + 5, 4, 30), 2, 2)
            p.setFont(f)
            p.setPen(qcolor(t.text))
            name_txt = fm.elidedText(name, Qt.TextElideMode.ElideRight, int(w - right_w - 20))
            p.drawText(QRectF(14, y, w - right_w - 14, 22), Qt.AlignmentFlag.AlignVCenter, name_txt)
            p.drawText(QRectF(w - right_w, y, right_w, 22),
                       Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, right or format_duration(secs))
            # second line: sub text left, share bar right
            p.setFont(small)
            p.setPen(qcolor(t.faint))
            bar_w = min(160.0, w * 0.32)
            sub_w = w - bar_w - 30
            if sub:
                p.drawText(QRectF(14, y + 20, sub_w, 18), Qt.AlignmentFlag.AlignVCenter,
                           p.fontMetrics().elidedText(sub, Qt.TextElideMode.ElideRight, int(sub_w)))
            track = QRectF(w - bar_w, y + 27, bar_w, 4)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(qcolor(t.panel2))
            p.drawRoundedRect(track, 2, 2)
            p.setBrush(qcolor(col))
            p.drawRoundedRect(QRectF(track.left(), track.top(), max(3.0, bar_w * secs / top), 4), 2, 2)
        p.end()
