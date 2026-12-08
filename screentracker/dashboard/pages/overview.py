"""Day view: totals, hourly chart, categories, timeline, top apps and sites."""

from __future__ import annotations

from datetime import date, timedelta

from PyQt6.QtCore import QDate
from PyQt6.QtWidgets import QDateEdit, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from screentracker.common.timeutil import day_bounds, format_clock, format_duration
from screentracker.config.defaults import UNCATEGORIZED

from .. import theme
from ..widgets import BarDatum, Card, DonutChart, Legend, ProgressRing, StackedBarChart, StatCard, Timeline, UsageList
from .base import Page


def delta_text(now: float, before: float, unit: str = "vs yesterday") -> tuple[str, str | None]:
    if before <= 60:
        return "", None
    diff = now - before
    pct = 100 * diff / before
    arrow = "↑" if diff >= 0 else "↓"
    return f"{arrow} {format_duration(abs(diff))} ({abs(pct):.0f}%) {unit}", None


class OverviewPage(Page):
    title = "Today"

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self.day = date.today()

        # header: date navigation
        self.prev_btn = QPushButton("‹")
        self.prev_btn.setObjectName("Icon")
        self.next_btn = QPushButton("›")
        self.next_btn.setObjectName("Icon")
        self.today_btn = QPushButton("Today")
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

        self.subtitle = QLabel("")
        self.subtitle.setObjectName("Muted")
        self.body.addWidget(self.subtitle)

        # stat cards
        cards = QHBoxLayout()
        cards.setSpacing(12)
        self.c_active = StatCard("Active screen time")
        self.c_screen = StatCard("Screen on")
        self.c_prod = StatCard("Productive")
        self.c_focus = StatCard("Longest focus")
        self.c_switch = StatCard("App switches")
        for c in (self.c_active, self.c_screen, self.c_prod, self.c_focus, self.c_switch):
            cards.addWidget(c)
        self.body.addLayout(cards)

        # goal card + timeline
        self.goal_card = Card()
        gl = QHBoxLayout()
        self.goal_ring = ProgressRing(size=58)
        gl.addWidget(self.goal_ring)
        gtxt = QVBoxLayout()
        self.goal_title = QLabel("Daily focus goal")
        self.goal_title.setObjectName("H2")
        self.goal_sub = QLabel("")
        self.goal_sub.setObjectName("Muted")
        gtxt.addWidget(self.goal_title)
        gtxt.addWidget(self.goal_sub)
        gl.addLayout(gtxt, 1)
        self.goal_card.lay.addLayout(gl)
        self.goal_card.setFixedWidth(290)

        tl_card = Card("Timeline", subtitle="hover for details · hatched = idle")
        self.timeline = Timeline()
        tl_card.add(self.timeline)
        row0 = QHBoxLayout()
        row0.setSpacing(12)
        row0.addWidget(self.goal_card)
        row0.addWidget(tl_card, 1)
        self.body.addLayout(row0)

        # hourly + categories
        row1 = QHBoxLayout()
        row1.setSpacing(12)
        hourly_card = Card("Hour by hour", subtitle="active time per hour, by category")
        self.hourly = StackedBarChart(min_height=230, unit="minutes")
        hourly_card.add(self.hourly)
        row1.addWidget(hourly_card, 3)
        cat_card = Card("Categories")
        inner = QHBoxLayout()
        self.donut = DonutChart(size=170)
        self.legend = Legend()
        inner.addWidget(self.donut)
        inner.addWidget(self.legend, 1)
        cat_card.lay.addLayout(inner)
        row1.addWidget(cat_card, 2)
        self.body.addLayout(row1)

        # apps + titles
        grid = QGridLayout()
        grid.setSpacing(12)
        apps_card = Card("Top apps", subtitle="focused time · (open time)")
        self.apps = UsageList(max_rows=10)
        apps_card.add(self.apps)
        titles_card = Card("Top windows & websites")
        self.titles = UsageList(max_rows=10)
        titles_card.add(self.titles)
        grid.addWidget(apps_card, 0, 0)
        grid.addWidget(titles_card, 0, 1)
        grid.setColumnStretch(0, 1)
        grid.setColumnStretch(1, 1)
        self.body.addLayout(grid)
        self.body.addStretch()
        self._sync_date_edit()

    # -------------------------------------------------------------- actions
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
        self.today_btn.setEnabled(self.day != date.today())

    def is_live(self) -> bool:
        return self.day == date.today()

    # -------------------------------------------------------------- refresh
    def refresh(self):
        an = self.ctx.analytics
        t = theme.current()
        day = self.day
        today = date.today()
        self.h1.setText("Today" if day == today else "Yesterday" if day == today - timedelta(days=1)
                        else day.strftime("%A"))
        s = an.summary(day)
        prev = an.summary(day - timedelta(days=1))
        if s.first_ts:
            self.subtitle.setText(
                f"{day:%A, %d %B %Y} · first activity {format_clock(s.first_ts)}, last {format_clock(s.last_ts)}"
                f" · {s.sessions} session{'s' if s.sessions != 1 else ''}")
        else:
            self.subtitle.setText(f"{day:%A, %d %B %Y} · no activity recorded")

        d_txt, _ = delta_text(s.active, prev.active)
        self.c_active.set(format_duration(s.active), d_txt or " ")
        self.c_screen.set(format_duration(s.screen_on), f"{format_duration(s.idle)} idle")
        tone = "good" if s.productive_share >= 50 else "bad" if s.distracting_share > 35 else None
        self.c_prod.set(f"{s.productive_share:.0f}%",
                        f"{format_duration(s.productive)} productive · {s.distracting_share:.0f}% distracting", tone)
        self.c_focus.set(format_duration(s.longest_focus) if s.longest_focus else "–",
                         s.longest_focus_category or " ")
        hours_on = max(s.active / 3600, 1 / 60)
        self.c_switch.set(str(s.switches), f"{s.switches / hours_on:.0f} per active hour" if s.active > 600 else " ")

        goal = int(self.ctx.settings.get("daily_goal_minutes") or 0)
        if goal:
            frac = s.productive / (goal * 60)
            self.goal_ring.set_value(frac, t.good if frac >= 1 else None)
            left = goal * 60 - s.productive
            self.goal_sub.setText(
                f"{format_duration(s.productive)} of {format_duration(goal * 60)} productive"
                + ("\nGoal reached 🎉" if left <= 0 else f"\n{format_duration(left)} to go"))
        else:
            self.goal_ring.set_value(0)
            self.goal_sub.setText("No goal set (Goals & Limits)")

        start, end = day_bounds(day)
        self.timeline.set_data(an.timeline(day), start, end)

        hourly = an.hourly(day)
        cur_hour = None
        if day == today:
            from datetime import datetime
            cur_hour = datetime.now().hour
        bars = []
        for h, parts in enumerate(hourly):
            items = sorted(((c, v, an.cat.color(c)) for c, v in parts.items() if c != "_idle"),
                           key=lambda x: -x[1])
            bars.append(BarDatum(f"{h:02d}", items, f"{h:02d}:00 – {h + 1:02d}:00", highlight=h == cur_hour))
        self.hourly.set_data(bars, label_every=3)

        cats = an.by_category(day)
        self.donut.set_data([(c.category, c.seconds, c.color) for c in cats],
                            format_duration(s.active), "active")
        self.legend.set_items([(c.color, c.category, f"{format_duration(c.seconds)} · {c.share:.0f}%")
                               for c in cats[:8]])

        apps = an.by_app(day, limit=10)
        self.apps.set_rows([
            (a.app, a.category if a.category != UNCATEGORIZED else "uncategorised", a.seconds, a.color,
             format_duration(a.seconds) + (f" ({format_duration(a.runtime)})" if a.runtime > a.seconds + 300 else ""))
            for a in apps
        ])
        self.apps.empty_text = "No apps used"
        rows = []
        for title, app, secs, cat in an.by_title(day, limit=10):
            rows.append((title, app, secs, an.cat.color(cat), ""))
        self.titles.set_rows(rows)
        self.titles.empty_text = "No window titles (disabled in Settings?)" if not self.ctx.settings["store_titles"] else "Nothing yet"
