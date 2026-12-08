from datetime import date, datetime

from screentracker.analytics.engine import Analytics, tracker_status
from screentracker.config.defaults import default_settings


def ts(h, m=0, d=2):
    return datetime(2026, 3, d, h, m).timestamp()


def seed(db):
    db.insert_many([
        (ts(9), ts(10), "Code", "code", "a.py", "active"),
        (ts(10), ts(10, 30), "Firefox", "firefox", "YouTube", "active"),
        (ts(10, 30), ts(11), "Firefox", "firefox", "", "idle"),
        (ts(11), ts(11, 45), "Terminal", "org.gnome.Terminal", "bash", "active"),
        (ts(23, 30), ts(0, 30, d=3), "Code", "code", "late.py", "active"),  # crosses midnight
    ])


def test_summary(db):
    seed(db)
    a = Analytics(db, default_settings())
    s = a.summary(date(2026, 3, 2))
    assert s.active == 3600 + 1800 + 2700 + 1800
    assert s.idle == 1800
    assert s.productive == 3600 + 2700 + 1800
    assert s.distracting == 1800
    assert s.longest_focus == 3600
    assert s.sessions == 3  # 9:00, back from idle at 11:00, late night


def test_midnight_split(db):
    seed(db)
    a = Analytics(db, default_settings())
    totals = a.daily_totals(date(2026, 3, 2), date(2026, 3, 3))
    assert totals[0].active == 3600 + 1800 + 2700 + 1800
    assert totals[1].active == 1800


def test_hourly_and_timeline(db):
    seed(db)
    a = Analytics(db, default_settings())
    h = a.hourly(date(2026, 3, 2))
    assert h[9] == {"Development": 3600}
    assert h[10] == {"Entertainment": 1800, "_idle": 1800}
    blocks = a.timeline(date(2026, 3, 2))
    assert [b.app for b in blocks] == ["Code", "Firefox", "Firefox", "Terminal", "Code"]


def test_by_app_and_titles(db):
    seed(db)
    a = Analytics(db, default_settings())
    apps = a.by_app(date(2026, 3, 2))
    assert apps[0].app == "Code" and apps[0].seconds == 5400
    titles = a.by_title(date(2026, 3, 2), app="Firefox")
    assert titles[0][0] == "YouTube"


def test_delete_range_trims_edges(db):
    seed(db)
    db.delete_range(ts(9, 30), ts(10, 15))
    r = db.fetch_activity(0, 1e12)
    assert r[0].end == ts(9, 30)
    assert r[1].start == ts(10, 15)


def test_tracker_status(db):
    assert tracker_status(db)["running"] is False
    db.heartbeat("fake", "active")
    st = tracker_status(db)
    assert st["running"] and st["backend"] == "fake"


def test_exports_all_formats(db, tmp_path):
    from screentracker.export.exporters import FORMATS, export_report

    seed(db)
    a = Analytics(db, default_settings())
    for fmt in FORMATS:
        out = export_report(a, date(2026, 3, 2), date(2026, 3, 3), fmt, tmp_path / f"r.{fmt}")
        assert out.exists() and out.stat().st_size > 100, fmt
    import json
    data = json.loads((tmp_path / "r.json").read_text())
    assert data["summary"]["active_seconds"] == 3600 + 1800 + 2700 + 1800 + 1800
    assert len(data["sessions"]) == 5
