"""Day view: the day dial, key figures, hour-by-hour chart, categories, apps and windows."""

from __future__ import annotations

import time
from datetime import date, datetime, timedelta

from PyQt6.QtCore import QDate, Qt
from PyQt6.QtWidgets import QDateEdit, QGridLayout, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout

from screentracker.common.timeutil import day_bounds, format_clock, format_duration
from screentracker.config.defaults import UNCATEGORIZED

from ..widgets import BarDatum, Card, CategoryBar, DayDial, FigureList, StackedBarChart, UsageList
from .base import Page


def _change(now: float, before: float) -> tuple[str, str | None]:
    if before <= 60:
        return "no data the day before", None
    diff = now - before
    word = "more" if diff >= 0 else "less"
    return f"{format_duration(abs(diff))} {word} than the day before", None


class OverviewPage(Page):
    title = "Today"

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self.day = date.today()

        self.prev_btn = QPushButton("‹")
        self.prev_btn.setObjectName("Icon")
        self.prev_btn.setToolTip("Previous day")
        self.next_btn = QPushButton("›")
        self.next_btn.setObjectName("Icon")
        self.next_btn.setToolTip("Next day")
        self.today_btn = QPushButton("Back to today")
        self.date_edit = QDateEdit()
        self.date_edit.setCalendarPopup(True)
        self.date_edit.setDisplayFormat("ddd d MMM yyyy")
        self.date_edit.setMaximumDate(QDate.currentDate())
        for w in (self.prev_btn, self.date_edit, self.next_btn, self.today_btn):
            self.header.addWidget(w)
        self.prev_btn.clicked.connect(lambda: self.set_day(self.day - timedelta(days=1)))
        self.next_btn.clicked.connect(lambda: self.set_day(self.day + timedelta(days=1)))
        self.today_btn.clicked.connect(lambda: self.set_day(date.today()))
        self.date_edit.dateChanged.connect(lambda qd: self.set_day(qd.toPyDate()))

        # hero: dial + reading of the day
        hero = Card(hero=True)
        row = QHBoxLayout()
        row.setSpacing(36)
        self.dial = DayDial(size=330)
        row.addWidget(self.dial, 0, Qt.AlignmentFlag.AlignVCenter)
        right = QVBoxLayout()
        right.setSpacing(14)
        right.addStretch()
        self.lede = QLabel("")
        self.lede.setObjectName("Lede")
        self.lede.setWordWrap(True)
        self.lede.setMaximumWidth(560)
        right.addWidget(self.lede)
        self.figs = FigureList()
        for key, label in (("screen", "Screen on"), ("prod", "Productive"), ("focus", "Longest focus"),
                           ("switch", "App switches"), ("span", "First to last")):
            self.figs.row(key, label)
        right.addWidget(self.figs)
        goal_row = QHBoxLayout()
        self.goal_lbl = QLabel("")
        self.goal_lbl.setObjectName("FigLabel")
        self.goal_bar = QProgressBar()
        self.goal_bar.setRange(0, 1000)
        self.goal_bar.setTextVisible(False)
        self.goal_note = QLabel("")
        self.goal_note.setObjectName("FigNote")
        goal_row.addWidget(self.goal_lbl)
        goal_row.addWidget(self.goal_bar, 1)
        goal_row.addWidget(self.goal_note)
        right.addSpacing(4)
        right.addLayout(goal_row)
        right.addStretch()
        row.addLayout(right, 1)
        hero.lay.addLayout(row)
        self.body.addWidget(hero)

        hourly_card = Card("Hour by hour", subtitle="Active minutes in each hour")
        self.hourly = StackedBarChart(min_height=220, unit="minutes")
        hourly_card.add(self.hourly)
        self.body.addWidget(hourly_card)

        cat_card = Card("Where the time went")
        self.cats = CategoryBar()
        cat_card.add(self.cats)
        self.body.addWidget(cat_card)

        grid = QGridLayout()
        grid.setSpacing(16)
        apps_card = Card("Apps", subtitle="Focused time")
        self.apps = UsageList(max_rows=8)
        apps_card.add(self.apps)
        apps_card.lay.addStretch()
        titles_card = Card("Windows and websites")
        self.titles = UsageList(max_rows=8)
        titles_card.add(self.titles)
        titles_card.lay.addStretch()
        grid.addWidget(apps_card, 0, 0)
        grid.addWidget(titles_card, 0, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.body.addLayout(grid)
        self.body.addStretch()
        self._sync_date_edit()

    def set_day(self, day: date):
        day = min(day, date.today())
        if day == self.day:
            return
        self.day = day
        self._sync_date_edit()
        self.refresh()

    def _sync_date_edit(self):
        self.date_edit.blockSignals(True)
        self.date_edit.setMaximumDate(QDate.currentDate())
        self.date_edit.setDate(QDate(self.day.year, self.day.month, self.day.day))
        self.date_edit.blockSignals(False)
        self.next_btn.setEnabled(self.day < date.today())
        self.today_btn.setVisible(self.day != date.today())

    def is_live(self) -> bool:
        return self.day == date.today()

    def refresh(self):
        an = self.ctx.analytics
        day, today = self.day, date.today()
        is_today = day == today
        self.h1.setText("Today" if is_today else "Yesterday" if day == today - timedelta(days=1)
                        else day.strftime("%A %-d %B"))
        s = an.summary(day)
        prev = an.summary(day - timedelta(days=1))

        start, end = day_bounds(day)
        self.dial.set_data(an.timeline(day), start, format_duration(s.active),
                           "active" if s.active else "nothing yet", time.time() if is_today else None)

        if s.active < 60:
            self.lede.setText("Nothing tracked for this day yet. Time appears here as soon as you use an app."
                              if is_today else "Nothing was tracked on this day.")
        else:
            top = an.by_app(day, limit=1)
            top_txt = f" Most of it went to {top[0].app}." if top else ""
            self.lede.setText(f"{format_duration(s.active)} at the screen, "
                              f"{s.productive_share:.0f}% of it productive.{top_txt}")

        change, _ = _change(s.active, prev.active)
        self.figs.set("screen", format_duration(s.screen_on), f"{format_duration(s.idle)} idle, {change}")
        tone = "good" if s.productive_share >= 50 else "bad" if s.distracting_share > 35 else None
        self.figs.set("prod", f"{s.productive_share:.0f}%",
                      f"{format_duration(s.productive)} productive, {s.distracting_share:.0f}% distracting", tone)
        self.figs.set("focus", format_duration(s.longest_focus) if s.longest_focus else "–",
                      f"in {s.longest_focus_category}" if s.longest_focus_category else "")
        per_hour = s.switches / max(s.active / 3600, 1 / 60)
        self.figs.set("switch", str(s.switches), f"about {per_hour:.0f} an hour" if s.active > 600 else "")
        if s.first_ts:
            self.figs.set("span", f"{format_clock(s.first_ts)}–{format_clock(s.last_ts)}",
                          f"{s.sessions} session{'s' if s.sessions != 1 else ''}")
        else:
            self.figs.set("span", "–", "")

        goal = int(self.ctx.settings.get("daily_goal_minutes") or 0)
        if goal:
            frac = s.productive / (goal * 60)
            self.goal_lbl.setText("Focus goal")
            self.goal_bar.setVisible(True)
            self.goal_bar.setValue(int(min(1.0, frac) * 1000))
            left = goal * 60 - s.productive
            self.goal_note.setText("reached" if left <= 0 else f"{format_duration(left)} to go of {format_duration(goal * 60)}")
        else:
            self.goal_lbl.setText("No focus goal set")
            self.goal_bar.setVisible(False)
            self.goal_note.setText("")

        hourly = an.hourly(day)
        cur_hour = datetime.now().hour if is_today else None
        bars = []
        for h, parts in enumerate(hourly):
            items = sorted(((c, v, an.cat.color(c)) for c, v in parts.items() if c != "_idle"), key=lambda x: -x[1])
            bars.append(BarDatum(f"{h:02d}", items, f"{h:02d}:00 to {h + 1:02d}:00", highlight=h == cur_hour))
        self.hourly.set_data(bars, label_every=3)

        self.cats.set_data([(c.category, c.seconds, c.color) for c in an.by_category(day)])

        apps = an.by_app(day, limit=8)
        self.apps.set_rows([
            (a.app,
             (a.category if a.category != UNCATEGORIZED else "Uncategorized")
             + (f", open {format_duration(a.runtime)}" if a.runtime > a.seconds + 300 else ""),
             a.seconds, a.color, "")
            for a in apps
        ])
        self.apps.empty_text = "No apps used yet"
        self.titles.set_rows([(title, app, secs, an.cat.color(cat), "")
                              for title, app, secs, cat in an.by_title(day, limit=8)])
        self.titles.empty_text = ("Window titles are turned off in Settings" if not self.ctx.settings["store_titles"]
                                  else "No windows yet")
