from datetime import datetime

from screentracker.analytics.engine import Analytics
from screentracker.tracker.backends import WindowInfo
from screentracker.tracker.daemon import Tracker

from .conftest import FakeClock, FakeNotifier, FakeProbe

T0 = datetime(2026, 3, 2, 9, 0, 0).timestamp()


def make(db, config, **settings):
    if settings:
        config.update(**settings)
    clock = FakeClock(T0)
    probe = FakeProbe()
    notifier = FakeNotifier()
    tracker = Tracker(db, probe, config, notifier=notifier, clock=clock)
    return tracker, probe, clock, notifier


def run(tracker, clock, seconds, step=1.0):
    for _ in range(int(seconds / step)):
        tracker.tick()
        clock.advance(step)


def rows(db):
    return db.fetch_activity(0, 1e12)


def test_merges_same_window_into_one_row(db, config):
    tracker, probe, clock, _ = make(db, config)
    run(tracker, clock, 100)
    tracker.shutdown()
    r = rows(db)
    assert len(r) == 1
    assert r[0].app == "Code" and r[0].state == "active"
    assert abs(r[0].duration - 100) <= 1.0


def test_window_switch_creates_new_rows(db, config):
    tracker, probe, clock, _ = make(db, config)
    run(tracker, clock, 30)
    probe.window = WindowInfo("Firefox", "firefox", "YouTube")
    run(tracker, clock, 20)
    tracker.shutdown()
    r = rows(db)
    assert [x.app for x in r] == ["Code", "Firefox"]
    assert abs(r[0].duration - 30) <= 1 and abs(r[1].duration - 20) <= 1
    assert r[0].end == r[1].start  # no gap, no overlap


def test_idle_is_cut_back_retroactively(db, config):
    tracker, probe, clock, _ = make(db, config, idle_timeout=60)
    run(tracker, clock, 100)          # 100 s of activity
    for _ in range(120):              # then no input at all for 120 s
        probe.idle += 1
        tracker.tick()
        clock.advance(1)
    probe.idle = 0
    run(tracker, clock, 10)
    tracker.shutdown()
    r = rows(db)
    states = [x.state for x in r]
    assert states == ["active", "idle", "active"]
    assert abs(r[0].duration - 100) <= 2      # idle part removed from active
    assert abs(r[1].duration - 120) <= 2


def test_media_inhibitor_keeps_active(db, config):
    tracker, probe, clock, _ = make(db, config, idle_timeout=60)
    probe.inhibited = True
    for _ in range(300):
        probe.idle += 1
        tracker.tick()
        clock.advance(1)
    probe.inhibited = False      # video ended, still no input
    for _ in range(100):
        probe.idle += 1
        tracker.tick()
        clock.advance(1)
    tracker.shutdown()
    r = rows(db)
    assert r[0].state == "active" and abs(r[0].duration - 300) <= 2
    assert r[1].state == "idle"


def test_lock_and_suspend_are_not_counted(db, config):
    tracker, probe, clock, _ = make(db, config)
    run(tracker, clock, 50)
    probe.locked = True
    run(tracker, clock, 100)
    probe.locked = False
    run(tracker, clock, 50)
    clock.advance(3600)  # suspended for an hour
    run(tracker, clock, 10)
    tracker.shutdown()
    total = sum(x.duration for x in rows(db))
    assert 105 <= total <= 112


def test_excluded_apps_not_recorded(db, config):
    tracker, probe, clock, _ = make(db, config, excluded_apps=["keepass"])
    probe.window = WindowInfo("KeePassXC", "org.keepassxc.KeePassXC", "Passwords.kdbx")
    run(tracker, clock, 30)
    tracker.shutdown()
    assert rows(db) == []


def test_titles_not_stored_when_disabled(db, config):
    tracker, probe, clock, _ = make(db, config, store_titles=False)
    run(tracker, clock, 10)
    tracker.shutdown()
    assert rows(db)[0].title == ""


def test_data_is_flushed_while_running(db, config):
    tracker, probe, clock, _ = make(db, config)
    run(tracker, clock, 40)
    r = rows(db)  # no shutdown yet
    assert len(r) == 1 and r[0].duration >= 20


def test_break_reminder(db, config):
    tracker, probe, clock, notifier = make(db, config, break_reminder_minutes=1)
    run(tracker, clock, 65)
    assert any("break" in t.lower() for t, _ in notifier.sent)


def test_daily_limit_notification(db, config):
    tracker, probe, clock, notifier = make(db, config, daily_limits={"Development": 1},
                                           break_reminder_minutes=0)
    run(tracker, clock, 50)
    tracker._check_goals(clock.now)
    assert any("80%" in t for t, _ in notifier.sent)
    run(tracker, clock, 80)
    titles = [t for t, _ in notifier.sent]
    assert any("limit reached" in t.lower() for t in titles)
    assert len(titles) == 2  # each notification only once per day


def test_runtime_recorded(db, config):
    tracker, probe, clock, _ = make(db, config)
    run(tracker, clock, 125)
    rt = db.runtime("2026-03-02", "2026-03-02")
    assert rt["Firefox"] >= 60 and rt["Code"] >= 60


def test_analytics_on_tracked_data(db, config):
    tracker, probe, clock, _ = make(db, config)
    run(tracker, clock, 600)
    probe.window = WindowInfo("Firefox", "firefox", "Funny - YouTube")
    run(tracker, clock, 300)
    tracker.shutdown()
    a = Analytics(db, config.load())
    day = datetime.fromtimestamp(T0).date()
    s = a.summary(day)
    assert abs(s.active - 900) <= 3
    assert abs(s.productive_share - 66.7) < 1
    assert s.switches == 1
    cats = {c.category: c.seconds for c in a.by_category(day)}
    assert set(cats) == {"Development", "Entertainment"}
    hourly = a.hourly(day)
    assert sum(hourly[9].values()) > 890


def test_pretty_app_names():
    from screentracker.tracker.backends import _pretty_app_name

    assert _pretty_app_name("Firefox", "firefox_firefox.desktop", "firefox") == "Firefox"
    assert _pretty_app_name("", "org.gnome.Nautilus.desktop", "") == "Nautilus"
    assert _pretty_app_name("", "", "gnome-terminal-server") == "Gnome Terminal Server"
    assert _pretty_app_name("", "", "") == "Unknown"


def test_focus_block_nudges_and_recaps(db, config):
    tracker, probe, clock, notifier = make(db, config, break_reminder_minutes=0)
    db.set_meta("focus_start", str(clock.now))
    db.set_meta("focus_end", str(clock.now + 300))
    run(tracker, clock, 60)  # productive work: no nudge
    assert not any("Focus block:" in t for t, _ in notifier.sent)
    probe.window = WindowInfo("Firefox", "firefox", "Cats - YouTube")
    run(tracker, clock, 130)  # distracted: nudged, then again after FOCUS_NUDGE_EVERY
    assert sum("Focus block:" in t for t, _ in notifier.sent) == 2
    run(tracker, clock, 120)  # block ends
    recap = [b for t, b in notifier.sent if t == "Focus block finished"]
    assert len(recap) == 1 and "20%" in recap[0]  # 60 s of 300 s productive
    assert db.get_meta("focus_end") == ""


def test_daily_recap_once(db, config):
    yesterday = T0 - 86400
    db.insert_many([(yesterday, yesterday + 3600, "Code", "code", "x.py", "active")])
    tracker, probe, clock, notifier = make(db, config, break_reminder_minutes=0, daily_goal_minutes=0)
    run(tracker, clock, 5)
    tracker2 = Tracker(db, probe, config, notifier=notifier, clock=clock)
    run(tracker2, clock, 5)  # a restart must not repeat it
    recaps = [b for t, b in notifier.sent if t == "Yesterday on screen"]
    assert recaps == ["1h 0m active, 100% productive. Most time in Code."]
