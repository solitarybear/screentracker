"""Day view: a summary, focus blocks, insights, the hour-by-hour chart, categories, apps and windows."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from PyQt6.QtCore import QDate
from PyQt6.QtWidgets import QLabel, QProgressBar, QPushButton, QVBoxLayout, QWidget

from screentracker.common.timeutil import format_clock, format_duration

from .. import theme
from ..adw import ActionRow, DatePicker, PrefGroup, app_icon, symbolic, usage_row
from ..widgets import BarDatum, CategoryBar, StackedBarChart
from .base import Page


def _icon_button(icon: str, tip: str) -> QPushButton:
    b = QPushButton()
    b.setObjectName("Flat")
    b.setIcon(symbolic(icon))
    if b.icon().isNull():  # no icon theme (Windows): plain arrows
        b.setText({"go-previous": "‹", "go-next": "›"}.get(icon, "•"))
    b.setToolTip(tip)
    b.setAccessibleName(tip)
    b.setFixedSize(36, 34)
    return b


class OverviewPage(Page):
    title = "Today"

    def __init__(self, ctx, parent=None):
        super().__init__(ctx, parent)
        self.day = date.today()
        self.follow_today = True  # stay on "today" across midnight unless the user picked a day

        self.prev_btn = _icon_button("go-previous", "Previous day (Alt+Left)")
        self.next_btn = _icon_button("go-next", "Next day (Alt+Right)")
        self.header_start.addWidget(self.prev_btn)
        self.header_start.addWidget(self.next_btn)
        self.date_edit = DatePicker(has_data=ctx.db.active_days)
        self.date_edit.setAccessibleName("Day shown")
        self.today_btn = QPushButton("Back to today")
        self.header.addWidget(self.today_btn)
        self.header.addWidget(self.date_edit)
        self.prev_btn.clicked.connect(lambda: self.set_day(self.day - timedelta(days=1)))
        self.next_btn.clicked.connect(lambda: self.set_day(self.day + timedelta(days=1)))
        self.today_btn.clicked.connect(lambda: self.set_day(date.today()))
        self.date_edit.dateChanged.connect(lambda qd: self.set_day(qd.toPyDate()))

        # summary: the headline number, how it splits, then the details as rows
        self.summary = PrefGroup()
        head = QWidget()
        hl = QVBoxLayout(head)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(2)
        self.big = QLabel("–")
        self.big.setObjectName("Big")
        self.lede = QLabel("")
        self.lede.setObjectName("BigCaption")
        self.lede.setWordWrap(True)
        hl.addWidget(self.big)
        hl.addWidget(self.lede)
        hl.addSpacing(14)
        self.split = CategoryBar()
        hl.addWidget(self.split)
        self.summary.add_content(head, (20, 18, 20, 10))
        self.goal_bar = QProgressBar()
        self.goal_bar.setRange(0, 1000)
        self.goal_bar.setTextVisible(False)
        self.goal_bar.setFixedWidth(160)
        self.r_goal = self.summary.add(ActionRow("Focus goal", icon=symbolic("starred"), suffix=self.goal_bar))
        self.r_screen = self.summary.add(ActionRow("Screen on", icon=symbolic("computer")))
        self.r_focus = self.summary.add(ActionRow("Longest stretch on one thing", icon=symbolic("timer")))
        self.r_switch = self.summary.add(ActionRow("App switches", icon=symbolic("view-grid")))
        self.r_span = self.summary.add(ActionRow("First to last use", icon=symbolic("document-open-recent")))
        self.body.addWidget(self.summary)

        # focus block
        self.focus_group = PrefGroup("Focus block")
        self.focus_btns = []
        btns = []
        for mins in (25, 50, 90):
            b = QPushButton(f"{mins} min")
            b.setToolTip(f"Start a {mins}-minute focus block")
            b.clicked.connect(lambda _=False, m=mins: self._start_focus(m))
            self.focus_btns.append(b)
            btns.append(b)
        self.focus_stop = QPushButton("End focus block")
        self.focus_stop.setObjectName("Destructive")
        self.focus_stop.clicked.connect(self._stop_focus)
        btns.append(self.focus_stop)
        self.focus_row = self.focus_group.add(ActionRow(icon=symbolic("alarm"), suffix=btns))
        self.body.addWidget(self.focus_group)

        self.insights = PrefGroup("What stands out", "Worked out from your last two weeks")
        self.body.addWidget(self.insights)

        self.hourly_group = PrefGroup("Hour by hour", "Minutes you were active in each hour, coloured by category. "
                                      "Point at a bar for details.")
        self.hourly = self.hourly_group.add_content(StackedBarChart(min_height=220, unit="minutes"))
        self.body.addWidget(self.hourly_group)

        self.cat_group = PrefGroup("Categories", "Active time in each category")
        self.cats = self.cat_group.add_content(CategoryBar())
        self.body.addWidget(self.cat_group)

        self.apps = PrefGroup("Apps", "Time each app was in front of you")
        self.body.addWidget(self.apps)
        self.titles = PrefGroup("Windows and websites", "The documents, pages and projects behind that time")
        self.body.addWidget(self.titles)
        self.body.addStretch()
        self._sync_date_edit()

    # ------------------------------------------------------------ focus
    def _start_focus(self, minutes: int):
        self.ctx.db.start_focus(minutes)
        self._refresh_focus()

    def _stop_focus(self):
        self.ctx.db.stop_focus()
        self._refresh_focus()

    def _refresh_focus(self):
        left = self.ctx.db.focus_remaining()
        self.focus_group.setVisible(self.day == date.today())
        if left:
            ends = format_clock(datetime.now().timestamp() + left)
            self.focus_row.set(f"Focus block running: {format_duration(left)} left",
                               f"Ends at {ends}. You'll get a nudge if you open a distracting app.")
        else:
            self.focus_row.set("Start a focus block",
                               "Work on one thing. You get a nudge if you open a distracting app, "
                               "and a summary when the block ends.")
        for b in self.focus_btns:
            b.setVisible(not left)
        self.focus_stop.setVisible(bool(left))

    # -------------------------------------------------------------- day
    def set_day(self, day: date):
        day = min(day, date.today())
        self.follow_today = day == date.today()
        if day == self.day:
            return
        self.day = day
        self._sync_date_edit()
        self.refresh()

    def _sync_date_edit(self):
        self.date_edit.blockSignals(True)
        self.date_edit.restyle()
        self.date_edit.setDate(QDate(self.day.year, self.day.month, self.day.day))
        self.date_edit.blockSignals(False)
        self.next_btn.setEnabled(self.day < date.today())
        self.today_btn.setVisible(self.day != date.today())

    def is_live(self) -> bool:
        return self.follow_today or self.day == date.today()

    def refresh(self):
        if self.follow_today and self.day != date.today():  # the window stayed open past midnight
            self.day = date.today()
            self._sync_date_edit()
        t = theme.current()
        an = self.ctx.analytics
        day, today = self.day, date.today()
        is_today = day == today
        self.h1.setText("Today" if is_today else "Yesterday" if day == today - timedelta(days=1)
                        else f"{day:%A} {day.day} {day:%B}")
        s = an.summary(day)
        prev = an.summary(day - timedelta(days=1))

        self.big.setText(format_duration(s.active) if s.active >= 60 else "Nothing yet")
        if s.active < 60:
            self.lede.setText("Time shows up here as soon as you use an app." if is_today
                              else "Nothing was tracked on this day.")
        else:
            top = an.by_app(day, limit=1)
            diff = s.active - prev.active
            cmp = (f", {format_duration(abs(diff))} {'more' if diff >= 0 else 'less'} than the day before"
                   if prev.active > 60 and abs(diff) >= 60 else "")
            self.lede.setText(f"active at the screen{cmp}." + (f" Most of it in {top[0].app}." if top else ""))
        neutral = max(0.0, s.active - s.productive - s.distracting)
        self.split.set_data([(n, v, c) for n, v, c in (("Productive", s.productive, t.good),
                                                       ("Neutral", neutral, t.faint),
                                                       ("Distracting", s.distracting, t.bad)) if v > 0])
        self.split.setVisible(s.active >= 60)

        goal = int(self.ctx.settings.get("daily_goal_minutes") or 0) * 60
        self.r_goal.setVisible(bool(goal))
        if goal:
            left = goal - s.productive
            self.goal_bar.setValue(int(min(1.0, s.productive / goal) * 1000))
            self.goal_bar.setStyleSheet(f"QProgressBar::chunk {{ background: {t.good}; }}" if left <= 0 else "")
            self.r_goal.set(subtitle=f"{format_duration(s.productive)} of {format_duration(goal)} productive work",
                            value="Reached" if left <= 0 else f"{format_duration(left)} to go",
                            tone="good" if left <= 0 else None)
        self.r_screen.set(subtitle=f"Includes {format_duration(s.idle)} idle (away, or reading without input)",
                          value=format_duration(s.screen_on), strong=True)
        self.r_focus.set(subtitle=(f"In {s.longest_focus_category}, without switching to something else"
                                   if s.longest_focus_category else "No stretch long enough yet"),
                         value=format_duration(s.longest_focus) if s.longest_focus else "–", strong=True)
        per_hour = s.switches / (s.active / 3600) if s.active >= 600 else 0
        self.r_switch.set(subtitle=(f"About {per_hour:.0f} an hour. Under 15 an hour is calm, over 25 is scattered."
                                    if per_hour else "How often you moved between apps"),
                          value=str(s.switches), strong=True,
                          tone="bad" if per_hour >= 25 else None)
        self.r_span.set(subtitle=f"{s.sessions} separate session{'s' if s.sessions != 1 else ''} at the computer",
                        value=f"{format_clock(s.first_ts)}–{format_clock(s.last_ts)}" if s.first_ts else "–",
                        strong=True)

        self._refresh_focus()

        self.insights.clear()
        notes = an.insights(day)
        for note in notes:
            self.insights.add(ActionRow(note, icon=symbolic("emoji-objects")))
        self.insights.setVisible(bool(notes))

        hourly = an.hourly(day)
        cur_hour = datetime.now().hour if is_today else None
        bars = []
        for h, parts in enumerate(hourly):
            items = sorted(((c, v, an.cat.color(c)) for c, v in parts.items() if c != "_idle"), key=lambda x: -x[1])
            bars.append(BarDatum(f"{h:02d}", items, f"{h:02d}:00 to {h + 1:02d}:00", highlight=h == cur_hour))
        self.hourly.set_data(bars, label_every=3)
        self.hourly_group.setVisible(s.active >= 60)

        cats = an.by_category(day)
        self.cats.set_data([(c.category, c.seconds, c.color) for c in cats])
        self.cat_group.setVisible(bool(cats))

        self.apps.clear()
        apps = an.by_app(day, limit=8)
        top = apps[0].seconds if apps else 1
        for a in apps:
            sub = a.category + (f" · open {format_duration(a.runtime)}" if a.runtime > a.seconds + 300 else "")
            self.apps.add(usage_row(a.app, sub, a.seconds, a.seconds / top, a.color, app_icon(a.app)))
        self.apps.setVisible(bool(apps))

        self.titles.clear()
        titles = an.by_title(day, limit=8)
        top = titles[0][2] if titles else 1
        for title, app, secs, cat in titles:
            self.titles.add(usage_row(title, app, secs, secs / top, an.cat.color(cat), app_icon(app)))
        if not titles and self.ctx.settings["store_titles"] is False and apps:
            self.titles.add(ActionRow("Window titles are turned off", "Turn them on in Settings, under Privacy"))
        self.titles.setVisible(bool(titles) or not self.ctx.settings["store_titles"])
