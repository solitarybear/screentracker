"""Daily focus goal, break reminders and per-app/category time limits."""

from __future__ import annotations

from datetime import date

from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QSpinBox,
    QWidget,
)

from screentracker.common.timeutil import format_duration
from screentracker.tracker.notifier import Notifier

from ..widgets import Card
from .base import Page


def _spin(lo: int, hi: int, suffix: str, step: int = 5) -> QSpinBox:
    s = QSpinBox()
    s.setRange(lo, hi)
    s.setSingleStep(step)
    s.setSuffix(suffix)
    s.setMinimumWidth(130)
    return s


class GoalsPage(Page):
    title = "Goals & limits"
    refresh_on_settings = False

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self._loading = True
        row = QHBoxLayout()
        row.setSpacing(12)

        goal = Card("Daily focus goal")
        gform = QFormLayout()
        gform.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
        self.goal = _spin(0, 960, " min", 15)
        self.goal.setSpecialValueText("Off")
        self.goal.valueChanged.connect(lambda v: self._save(daily_goal_minutes=v))
        gform.addRow("Productive time per day", self.goal)
        goal.lay.addLayout(gform)
        self.goal_bar = QProgressBar()
        self.goal_bar.setRange(0, 1000)
        self.goal_lbl = QLabel("")
        self.goal_lbl.setObjectName("Muted")
        goal.add(self.goal_bar)
        goal.add(self.goal_lbl)
        hint = QLabel("Time in categories of type “productive” counts towards the goal. "
                      "You get a notification when you reach it.")
        hint.setObjectName("Faint")
        hint.setWordWrap(True)
        goal.add(hint)
        goal.lay.addStretch()
        row.addWidget(goal, 1)

        brk = Card("Break reminders")
        bform = QFormLayout()
        bform.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)
        self.break_min = _spin(0, 240, " min", 5)
        self.break_min.setSpecialValueText("Off")
        self.break_min.valueChanged.connect(lambda v: self._save(break_reminder_minutes=v))
        self.break_reset = _spin(1, 30, " min", 1)
        self.break_reset.valueChanged.connect(lambda v: self._save(break_reset_minutes=v))
        bform.addRow("Remind me after continuous use of", self.break_min)
        bform.addRow("A pause counts as a break after", self.break_reset)
        brk.lay.addLayout(bform)
        self.notify = QCheckBox("Desktop notifications enabled")
        self.notify.toggled.connect(lambda v: self._save(notifications=v))
        brk.add(self.notify)
        test = QPushButton("Send test notification")
        test.clicked.connect(lambda: Notifier(True).send("ScreenTracker", "Notifications are working 👍"))
        brk.add(test)
        tip = QLabel("Tip: the 20-20-20 rule – every 20 minutes look 20 feet away for 20 seconds.")
        tip.setObjectName("Faint")
        tip.setWordWrap(True)
        brk.add(tip)
        brk.lay.addStretch()
        row.addWidget(brk, 1)
        self.body.addLayout(row)

        lim = Card("Daily limits", subtitle="warned at 80% and 100%")
        tools = QHBoxLayout()
        self.target = QComboBox()
        self.target.setEditable(True)
        self.target.setMinimumWidth(240)
        self.target.setPlaceholderText("Category or app name")
        self.minutes = _spin(5, 1440, " min", 5)
        self.minutes.setValue(60)
        add = QPushButton("Add limit")
        add.setObjectName("Primary")
        add.clicked.connect(self._add_limit)
        tools.addWidget(QLabel("Limit"))
        tools.addWidget(self.target)
        tools.addWidget(QLabel("to"))
        tools.addWidget(self.minutes)
        tools.addWidget(QLabel("per day"))
        tools.addStretch()
        tools.addWidget(add)
        lim.lay.addLayout(tools)
        self.limits_box = QWidget()
        self.limits_grid = QGridLayout(self.limits_box)
        self.limits_grid.setContentsMargins(0, 8, 0, 0)
        self.limits_grid.setHorizontalSpacing(14)
        self.limits_grid.setVerticalSpacing(10)
        lim.add(self.limits_box)
        self.body.addWidget(lim)
        self.body.addStretch()
        self._loading = False

    def is_live(self) -> bool:
        return True

    def _save(self, **changes):
        if self._loading:
            return
        self.ctx.save_settings(**changes)
        self._refresh_progress()

    def _add_limit(self):
        name = self.target.currentText().strip()
        if not name:
            return
        limits = dict(self.ctx.settings["daily_limits"])
        limits[name] = self.minutes.value()
        self.ctx.save_settings(daily_limits=limits)
        self.refresh()

    def _remove_limit(self, name: str):
        limits = {k: v for k, v in self.ctx.settings["daily_limits"].items() if k != name}
        self.ctx.save_settings(daily_limits=limits)
        self.refresh()

    def _refresh_progress(self):
        usage = self.ctx.analytics.usage_today_by_key(date.today())
        goal = self.ctx.settings["daily_goal_minutes"]
        prod = usage.get("__productive__", 0.0)
        if goal:
            self.goal_bar.setValue(int(min(1.0, prod / (goal * 60)) * 1000))
            self.goal_lbl.setText(f"Today: {format_duration(prod)} of {format_duration(goal * 60)}")
        else:
            self.goal_bar.setValue(0)
            self.goal_lbl.setText(f"Today: {format_duration(prod)} productive")
        # limits list
        while self.limits_grid.count():
            w = self.limits_grid.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        limits = self.ctx.settings["daily_limits"]
        if not limits:
            empty = QLabel("No limits yet. Example: limit “Entertainment” or “Social Media” to 60 min.")
            empty.setObjectName("Muted")
            self.limits_grid.addWidget(empty, 0, 0)
            return
        cats = set(self.ctx.category_names())
        for i, (name, minutes) in enumerate(sorted(limits.items())):
            used = usage.get(name, 0.0)
            frac = used / (minutes * 60)
            lbl = QLabel(f"<b>{name}</b> <span style='color:gray'>({'category' if name in cats else 'app'})</span>")
            bar = QProgressBar()
            bar.setRange(0, 1000)
            bar.setValue(int(min(1.0, frac) * 1000))
            if frac >= 1:
                bar.setStyleSheet("QProgressBar::chunk { background: #ef4444; }")
            elif frac >= 0.8:
                bar.setStyleSheet("QProgressBar::chunk { background: #f59e0b; }")
            txt = QLabel(f"{format_duration(used)} / {minutes} min")
            txt.setObjectName("Muted")
            rm = QPushButton("Remove")
            rm.setObjectName("Danger")
            rm.clicked.connect(lambda _=False, n=name: self._remove_limit(n))
            self.limits_grid.addWidget(lbl, i, 0)
            self.limits_grid.addWidget(bar, i, 1)
            self.limits_grid.addWidget(txt, i, 2)
            self.limits_grid.addWidget(rm, i, 3)
        self.limits_grid.setColumnStretch(1, 1)

    def refresh(self):
        self._loading = True
        s = self.ctx.settings
        self.goal.setValue(int(s["daily_goal_minutes"]))
        self.break_min.setValue(int(s["break_reminder_minutes"]))
        self.break_reset.setValue(int(s["break_reset_minutes"]))
        self.notify.setChecked(bool(s["notifications"]))
        current = self.target.currentText()
        self.target.clear()
        self.target.addItems(self.ctx.category_names() + [a for a, _, _ in self.ctx.db.known_apps()[:40]])
        self.target.setCurrentText(current or "Entertainment")
        self._loading = False
        self._refresh_progress()
