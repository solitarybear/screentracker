"""Multi-day view: daily stacked bars, averages, patterns."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from screentracker.common.timeutil import format_duration

from ..adw import ActionRow, PrefGroup, app_icon, symbolic, usage_row
from ..widgets import BarDatum, CategoryBar, Segmented, StackedBarChart
from .base import Page


class TrendsPage(Page):
    title = "Trends"

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self.days = 7
        self.range_sel = Segmented([("7 days", 7), ("14 days", 14), ("30 days", 30), ("90 days", 90)])
        self.range_sel.changed.connect(self._set_days)
        self.header.addWidget(self.range_sel)

        self.summary = PrefGroup()
        self.r_avg = self.summary.add(ActionRow("Active a day, on average", icon=symbolic("today")))
        self.r_total = self.summary.add(ActionRow("Active in total", icon=symbolic("computer")))
        self.r_prod = self.summary.add(ActionRow("Productive share", icon=symbolic("starred")))
        self.r_goal = self.summary.add(ActionRow("Days at your focus goal", icon=symbolic("speedometer")))
        self.r_best = self.summary.add(ActionRow("Best focus day", icon=symbolic("month")))
        self.body.addWidget(self.summary)

        daily = PrefGroup("Each day", "Active time by category. The dashed line is your focus goal. "
                          "Click a day to open it.")
        self.daily = daily.add_content(StackedBarChart(min_height=260, unit="hours"))
        self.daily.clicked.connect(self._open_day)
        self._days: list = []
        self.body.addWidget(daily)

        cat = PrefGroup("Categories", "Active time in each category over the period")
        self.cats = cat.add_content(CategoryBar())
        self.body.addWidget(cat)

        prof = PrefGroup("Your average day", "Active minutes in each hour, averaged over days you used the computer")
        self.profile = prof.add_content(StackedBarChart(min_height=210, unit="minutes"))
        self.body.addWidget(prof)

        wd = PrefGroup("By weekday", "Average active time on each day of the week")
        self.weekday = wd.add_content(StackedBarChart(min_height=220, unit="hours"))
        self.body.addWidget(wd)

        self.apps = PrefGroup("Apps", "Time in front of you over the period")
        self.body.addWidget(self.apps)
        self.body.addStretch()

    def _open_day(self, idx: int):
        win = self.window()
        if hasattr(win, "open_day") and idx < len(self._days):
            win.open_day(self._days[idx])

    def _set_days(self, n):
        self.days = n
        self.refresh()

    def is_live(self) -> bool:
        return True

    def refresh(self):
        an = self.ctx.analytics
        last = date.today()
        first = last - timedelta(days=self.days - 1)
        prev_first, prev_last = first - timedelta(days=self.days), first - timedelta(days=1)
        s = an.summary(first, last)
        ps = an.summary(prev_first, prev_last)
        totals = an.daily_totals(first, last)

        self.r_total.set(subtitle=f"Plus {format_duration(s.idle)} idle", value=format_duration(s.active),
                         strong=True)
        avg_sub = ""
        if ps.daily_average > 60:
            diff = s.daily_average - ps.daily_average
            pct = abs(100 * diff / ps.daily_average)
            avg_sub = (f"About the same as the {self.days} days before" if pct < 1 else
                       f"{pct:.0f}% {'more' if diff >= 0 else 'less'} than the {self.days} days before")
        self.r_avg.set(subtitle=avg_sub, value=format_duration(s.daily_average), strong=True)
        if ps.active > 600:
            d = s.productive_share - ps.productive_share
            self.r_prod.set(subtitle=f"{abs(d):.0f} points {'up' if d >= 0 else 'down'} on the {self.days} days before",
                            value=f"{s.productive_share:.0f}%", tone="good" if d >= 0 else "bad")
        else:
            self.r_prod.set(subtitle=f"{s.distracting_share:.0f}% went to distracting apps",
                            value=f"{s.productive_share:.0f}%", strong=True)
        goal = int(self.ctx.settings.get("daily_goal_minutes") or 0) * 60
        self.r_goal.setVisible(bool(goal))
        if goal:
            met = sum(1 for d in totals if d.productive >= goal)
            self.r_goal.set(subtitle=f"Goal: {format_duration(goal)} of productive work a day",
                            value=f"{met} of {len(totals)}", strong=True)
        best = max(totals, key=lambda d: d.productive, default=None)
        if best and best.productive > 0:
            self.r_best.set(subtitle=f"{format_duration(best.productive)} of productive work",
                            value=f"{best.day:%a} {best.day.day} {best.day:%b}", strong=True)
        else:
            self.r_best.set(subtitle="", value="–")
        apps = an.by_app(first, last)

        cat_order = [c.category for c in an.by_category(first, last)]
        bars = []
        for d in totals:
            parts = [(c, d.by_category.get(c, 0.0), an.cat.color(c)) for c in cat_order]
            label = d.day.strftime("%a") if self.days <= 7 else d.day.strftime("%d")
            bars.append(BarDatum(label, parts, d.day.strftime("%A %d %b"), highlight=d.day == last))
        self._days = [d.day for d in totals]
        self.daily.set_data(bars, label_every=1 if self.days <= 14 else 3 if self.days <= 30 else 10,
                            goal_line=goal or None)

        # average day profile (only days with data count)
        n_days = max(1, s.days_with_data)
        prof: list[dict[str, float]] = [defaultdict(float) for _ in range(24)]
        if self.days <= 30:
            for d in totals:
                if d.active <= 0:
                    continue
                for h, parts in enumerate(an.hourly(d.day)):
                    for c, v in parts.items():
                        if c != "_idle":
                            prof[h][c] += v / n_days
        else:  # cheaper approximation for long ranges: sample the last 30 days
            recent = [d for d in totals[-30:] if d.active > 0]
            for d in recent:
                for h, parts in enumerate(an.hourly(d.day)):
                    for c, v in parts.items():
                        if c != "_idle":
                            prof[h][c] += v / max(1, len(recent))
        self.profile.set_data([
            BarDatum(f"{h:02d}", sorted(((c, v, an.cat.color(c)) for c, v in prof[h].items()), key=lambda x: -x[1]),
                     f"{h:02d}:00 – {h + 1:02d}:00 (average)")
            for h in range(24)
        ], label_every=3)

        cats = an.by_category(first, last)
        self.cats.set_data([(c.category, c.seconds, c.color) for c in cats])

        days = max(1, s.days_with_data)
        self.apps.clear()
        top = apps[0].seconds if apps else 1
        for a in apps[:10]:
            self.apps.add(usage_row(a.app, f"{a.category} · about {format_duration(a.seconds / days)} a day",
                                    a.seconds, a.seconds / top, a.color, app_icon(a.app)))
        self.apps.setVisible(bool(apps))
        sums: dict[int, list[float]] = defaultdict(list)
        weekday_cats: dict[int, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        for d in totals:
            if d.active > 0:
                sums[d.day.weekday()].append(d.active)
                for c, v in d.by_category.items():
                    weekday_cats[d.day.weekday()][c] += v
        names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
        wbars = []
        for i, name in enumerate(names):
            cnt = len(sums[i]) or 1
            parts = [(c, weekday_cats[i].get(c, 0.0) / cnt, an.cat.color(c)) for c in cat_order]
            wbars.append(BarDatum(name, parts, f"Average {name}"))
        self.weekday.set_data(wbars)
