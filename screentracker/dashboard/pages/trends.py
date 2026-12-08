"""Multi-day view: daily stacked bars, averages, patterns."""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta

from PyQt6.QtWidgets import QHBoxLayout

from screentracker.common.timeutil import format_duration

from ..widgets import BarDatum, Card, DonutChart, Legend, Segmented, StackedBarChart, StatCard, UsageList
from .base import Page


class TrendsPage(Page):
    title = "Trends"

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self.days = 7
        self.range_sel = Segmented([("7 days", 7), ("14 days", 14), ("30 days", 30), ("90 days", 90)])
        self.range_sel.changed.connect(self._set_days)
        self.header.addWidget(self.range_sel)

        cards = QHBoxLayout()
        cards.setSpacing(12)
        self.c_total = StatCard("Total active")
        self.c_avg = StatCard("Daily average")
        self.c_prod = StatCard("Productive share")
        self.c_best = StatCard("Most productive day")
        self.c_top = StatCard("Most used app")
        for c in (self.c_total, self.c_avg, self.c_prod, self.c_best, self.c_top):
            cards.addWidget(c)
        self.body.addLayout(cards)

        daily = Card("Daily screen time", subtitle="by category · dashed line = focus goal")
        self.daily = StackedBarChart(min_height=260, unit="hours")
        daily.add(self.daily)
        self.body.addWidget(daily)

        row = QHBoxLayout()
        row.setSpacing(12)
        prof = Card("Your average day", subtitle="mean active minutes per hour")
        self.profile = StackedBarChart(min_height=200, unit="minutes")
        prof.add(self.profile)
        row.addWidget(prof, 3)
        cat = Card("Categories")
        inner = QHBoxLayout()
        self.donut = DonutChart(size=160)
        self.legend = Legend()
        inner.addWidget(self.donut)
        inner.addWidget(self.legend, 1)
        cat.lay.addLayout(inner)
        row.addWidget(cat, 2)
        self.body.addLayout(row)

        row2 = QHBoxLayout()
        row2.setSpacing(12)
        apps = Card("Top apps", subtitle="total focused time")
        self.apps = UsageList(max_rows=12)
        apps.add(self.apps)
        wd = Card("Weekday pattern", subtitle="average active time")
        self.weekday = StackedBarChart(min_height=200, unit="hours")
        wd.add(self.weekday)
        row2.addWidget(apps, 1)
        row2.addWidget(wd, 1)
        self.body.addLayout(row2)
        self.body.addStretch()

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

        self.c_total.set(format_duration(s.active), f"{format_duration(s.idle)} idle")
        avg_sub, tone = " ", None
        if ps.daily_average > 60:
            diff = s.daily_average - ps.daily_average
            avg_sub = f"{'↑' if diff >= 0 else '↓'} {abs(100 * diff / ps.daily_average):.0f}% vs previous {self.days} days"
        self.c_avg.set(format_duration(s.daily_average), avg_sub, tone)
        if ps.active > 600:
            d = s.productive_share - ps.productive_share
            self.c_prod.set(f"{s.productive_share:.0f}%", f"{'↑' if d >= 0 else '↓'} {abs(d):.0f} pts vs previous period",
                            "good" if d >= 0 else "bad")
        else:
            self.c_prod.set(f"{s.productive_share:.0f}%", f"{s.distracting_share:.0f}% distracting")
        best = max(totals, key=lambda d: d.productive, default=None)
        if best and best.productive > 0:
            self.c_best.set(best.day.strftime("%a %d %b"), f"{format_duration(best.productive)} productive")
        else:
            self.c_best.set("–", " ")
        apps = an.by_app(first, last)
        if apps:
            self.c_top.set(apps[0].app, f"{format_duration(apps[0].seconds)} · {apps[0].share:.0f}% of time")
        else:
            self.c_top.set("–", " ")

        cat_order = [c.category for c in an.by_category(first, last)]
        bars = []
        for d in totals:
            parts = [(c, d.by_category.get(c, 0.0), an.cat.color(c)) for c in cat_order]
            label = d.day.strftime("%a") if self.days <= 7 else d.day.strftime("%d")
            bars.append(BarDatum(label, parts, d.day.strftime("%A %d %b"), highlight=d.day == last))
        goal = int(self.ctx.settings.get("daily_goal_minutes") or 0) * 60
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
        self.donut.set_data([(c.category, c.seconds, c.color) for c in cats], format_duration(s.active), "total")
        self.legend.set_items([(c.color, c.category, f"{format_duration(c.seconds)} · {c.share:.0f}%") for c in cats[:8]])

        self.apps.set_rows([
            (a.app, a.category, a.seconds, a.color,
             f"{format_duration(a.seconds)}") for a in apps[:12]
        ])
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
