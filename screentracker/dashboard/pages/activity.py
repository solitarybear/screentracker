"""Detailed session log for one day, with search and deletion."""

from __future__ import annotations

from datetime import date

from PyQt6.QtCore import QDate, Qt
from PyQt6.QtGui import QColor
from PyQt6.QtWidgets import (
    QAbstractItemView,
    QCheckBox,
    QDateEdit,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
)

from screentracker.common.timeutil import day_bounds, format_clock, format_duration

from .. import theme
from ..widgets import Card, Timeline
from .base import Page
from .overview import _icon_button

MERGE_GAP = 5.0


class ActivityPage(Page):
    title = "Activity log"

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self.day = date.today()
        self.rows: list[dict] = []
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("ddd d MMM yyyy")
        self.date_edit.setMaximumDate(QDate.currentDate())
        self.date_edit.setDate(QDate.currentDate())
        self.date_edit.dateChanged.connect(self._date_changed)
        prev_b, next_b = _icon_button("go-previous", "Previous day"), _icon_button("go-next", "Next day")
        prev_b.clicked.connect(lambda: self.date_edit.setDate(self.date_edit.date().addDays(-1)))
        next_b.clicked.connect(lambda: self.date_edit.setDate(self.date_edit.date().addDays(1)))
        self.header_start.addWidget(prev_b)
        self.header_start.addWidget(next_b)
        self.header.addWidget(self.date_edit)

        tl = Card("The day at a glance", subtitle="Hover a block for details; hatched means idle")
        self.timeline = Timeline()
        tl.add(self.timeline)
        self.body.addWidget(tl)

        card = Card()
        tools = QHBoxLayout()
        self.search = QLineEdit()
        self.search.setPlaceholderText("Search apps, categories or window titles")
        self.search.textChanged.connect(self._fill)
        self.hide_idle = QCheckBox("Hide idle")
        self.hide_idle.setChecked(True)
        self.hide_idle.toggled.connect(self._fill)
        self.total_label = QLabel("")
        self.total_label.setObjectName("Muted")
        self.delete_btn = QPushButton("Delete selected")
        self.delete_btn.setObjectName("Destructive")
        self.delete_btn.setToolTip("Permanently remove the selected sessions from the database")
        self.delete_btn.clicked.connect(self._delete_selected)
        tools.addWidget(self.search, 1)
        tools.addWidget(self.hide_idle)
        tools.addWidget(self.total_label)
        tools.addWidget(self.delete_btn)
        card.lay.addLayout(tools)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Start", "End", "Duration", "App", "Category", "Window title"])
        self.table.verticalHeader().setVisible(False)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setAlternatingRowColors(True)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        hh = self.table.horizontalHeader()
        for i in range(5):
            hh.setSectionResizeMode(i, QHeaderView.ResizeMode.ResizeToContents)
        hh.setSectionResizeMode(5, QHeaderView.ResizeMode.Stretch)
        self.table.setMinimumHeight(520)
        card.add(self.table, 1)
        self.body.addWidget(card, 1)

    def _date_changed(self, qd: QDate):
        self.day = qd.toPyDate()
        self.refresh()

    def is_live(self) -> bool:
        return self.day == date.today()

    def show_day(self, day: date):
        self.date_edit.setDate(QDate(day.year, day.month, day.day))

    def refresh(self):
        self.date_edit.setMaximumDate(QDate.currentDate())
        start, end = day_bounds(self.day)
        merged: list[dict] = []
        for s in self.ctx.analytics.segments(start, end):
            last = merged[-1] if merged else None
            if (last and last["app"] == s.app and last["title"] == s.title and last["state"] == s.state
                    and s.start - last["end"] <= MERGE_GAP):
                last["end"] = s.end
                last["active"] += s.duration if s.state == "active" else 0
                continue
            merged.append({"start": s.start, "end": s.end, "app": s.app, "title": s.title, "state": s.state,
                           "category": s.category, "active": s.duration if s.state == "active" else 0.0})
        self.rows = merged
        self.timeline.set_data(self.ctx.analytics.timeline(self.day), start, end)
        self._fill()

    def _fill(self):
        t = theme.current()
        needle = self.search.text().strip().lower()
        rows = [r for r in self.rows
                if not (self.hide_idle.isChecked() and r["state"] == "idle")
                and (not needle or needle in f"{r['app']} {r['category']} {r['title']}".lower())]
        self.visible = rows
        self.table.setUpdatesEnabled(False)
        self.table.setRowCount(len(rows))
        total = 0.0
        for i, r in enumerate(rows):
            dur = r["end"] - r["start"]
            if r["state"] == "active":
                total += dur
            cat = "Idle" if r["state"] == "idle" else r["category"]
            values = [format_clock(r["start"]), format_clock(r["end"]), format_duration(dur), r["app"], cat, r["title"]]
            for j, v in enumerate(values):
                item = QTableWidgetItem(v)
                if j == 4:
                    item.setForeground(QColor(t.faint if r["state"] == "idle" else self.ctx.color(r["category"])))
                if j == 2:
                    item.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                if r["state"] == "idle":
                    item.setForeground(QColor(t.faint))
                if j == 5 and v:
                    item.setToolTip(v)
                self.table.setItem(i, j, item)
        self.table.setUpdatesEnabled(True)
        self.total_label.setText(f"{len(rows)} entries, {format_duration(total)} active")

    def _delete_selected(self):
        idx = sorted({i.row() for i in self.table.selectedIndexes()})
        if not idx:
            QMessageBox.information(self, "Delete sessions", "Select one or more rows first.")
            return
        rows = [self.visible[i] for i in idx]
        secs = sum(r["end"] - r["start"] for r in rows)
        if QMessageBox.question(
            self, "Delete sessions",
            f"Permanently delete {len(rows)} session(s) ({format_duration(secs)})?\nThis cannot be undone.",
        ) != QMessageBox.StandardButton.Yes:
            return
        for r in rows:
            self.ctx.db.delete_range(r["start"], r["end"])
        self.ctx.data_changed.emit()
        self.refresh()
