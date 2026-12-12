"""Daily focus goal, break reminders and per-app/category time limits."""

from __future__ import annotations

from datetime import date

from PyQt6.QtWidgets import QComboBox, QProgressBar, QPushButton, QSpinBox

from screentracker.common.timeutil import format_duration
from screentracker.tracker.notifier import Notifier

from .. import theme
from ..adw import ActionRow, PrefGroup, ShareBar, Switch, app_icon, symbolic
from .base import Page


def _spin(lo: int, hi: int, suffix: str, step: int = 5) -> QSpinBox:
    s = QSpinBox()
    s.setRange(lo, hi)
    s.setSingleStep(step)
    s.setSuffix(suffix)
    s.setMinimumWidth(120)
    return s


class GoalsPage(Page):
    title = "Goals & limits"
    refresh_on_settings = False

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self._loading = True
        goal = PrefGroup("Daily focus goal", "Time in categories of type “productive” counts. "
                         "You get a notification when you reach it.")
        self.goal = _spin(0, 960, " min", 15)
        self.goal.setSpecialValueText("Off")
        self.goal.valueChanged.connect(lambda v: self._save(daily_goal_minutes=v))
        goal.add(ActionRow("Productive time per day", icon=symbolic("starred"), suffix=self.goal))
        self.goal_bar = QProgressBar()
        self.goal_bar.setRange(0, 1000)
        self.goal_bar.setTextVisible(False)
        self.goal_bar.setFixedWidth(160)
        self.goal_row = goal.add(ActionRow("Today so far", suffix=self.goal_bar))
        self.body.addWidget(goal)

        brk = PrefGroup("Break reminders", "Every 20 minutes, look about 6 metres away for 20 seconds; "
                        "every hour, get up.")
        self.break_min = _spin(0, 240, " min", 5)
        self.break_min.setSpecialValueText("Off")
        self.break_min.valueChanged.connect(lambda v: self._save(break_reminder_minutes=v))
        self.break_reset = _spin(1, 30, " min", 1)
        self.break_reset.valueChanged.connect(lambda v: self._save(break_reset_minutes=v))
        brk.add(ActionRow("Remind me after using the computer for", icon=symbolic("alarm"), suffix=self.break_min))
        brk.add(ActionRow("A pause counts as a break after", "Being idle or locked this long resets the timer",
                          suffix=self.break_reset))
        self.body.addWidget(brk)

        notif = PrefGroup("Notifications")
        self.notify = Switch()
        self.notify.setAccessibleName("Desktop notifications")
        self.notify.toggled.connect(lambda v: self._save(notifications=v))
        notif.add(ActionRow("Desktop notifications", "Goals, limits, breaks, focus blocks and the morning recap",
                            icon=symbolic("dialog-information"), suffix=self.notify))
        test = QPushButton("Send test")
        test.clicked.connect(lambda: Notifier(True).send("ScreenTracker", "Notifications are working."))
        notif.add(ActionRow("Test notification", "Check that notifications show up on this desktop", suffix=test))
        self.body.addWidget(notif)

        self.target = QComboBox()
        self.target.setEditable(True)
        self.target.setMinimumWidth(200)
        self.target.setPlaceholderText("Category or app")
        self.target.setAccessibleName("Category or app to limit")
        self.minutes = _spin(5, 1440, " min", 5)
        self.minutes.setValue(60)
        add = QPushButton("Add limit")
        add.setObjectName("Suggested")
        add.clicked.connect(self._add_limit)
        new = PrefGroup("Daily limits", "You're warned at 80% and again at 100% of a limit")
        new.add(ActionRow("New limit", icon=symbolic("speedometer"), suffix=[self.target, self.minutes, add]))
        self.body.addWidget(new)
        self.limits = PrefGroup()
        self.body.addWidget(self.limits)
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
            left = goal * 60 - prod
            self.goal_row.set(subtitle=f"{format_duration(prod)} of {format_duration(goal * 60)}",
                              value="Reached" if left <= 0 else f"{format_duration(left)} to go",
                              tone="good" if left <= 0 else None)
        else:
            self.goal_bar.setValue(0)
            self.goal_row.set(subtitle=f"{format_duration(prod)} productive", value="")
        self.goal_row.setVisible(True)

        self.limits.clear()
        limits = self.ctx.settings["daily_limits"]
        if not limits:
            self.limits.add(ActionRow("No limits yet",
                                      "For example, limit Entertainment or Social Media to 60 minutes a day"))
            return
        t = theme.current()
        cats = set(self.ctx.category_names())
        for name, minutes in sorted(limits.items()):
            used = usage.get(name, 0.0)
            frac = used / (minutes * 60)
            color = t.bad if frac >= 1 else t.warn if frac >= 0.8 else t.accent
            rm = QPushButton()
            rm.setObjectName("Flat")
            rm.setIcon(symbolic("user-trash"))
            rm.setToolTip(f"Remove the limit on {name}")
            rm.setAccessibleName(f"Remove the limit on {name}")
            rm.clicked.connect(lambda _=False, n=name: self._remove_limit(n))
            icon = None if name in cats else app_icon(name)
            row = ActionRow(name, f"{'Category' if name in cats else 'App'} · {minutes} min a day", icon=icon,
                            suffix=[ShareBar(frac, color, 140), rm], icon_size=28)
            row.set(value=f"{format_duration(used)} used", tone="bad" if frac >= 1 else "warn" if frac >= 0.8 else None)
            self.limits.add(row)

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
