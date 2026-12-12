import json
import os
import time

from screentracker import health


def test_parse_journal_groups_by_program():
    lines = "\n".join(json.dumps(e) for e in [
        {"SYSLOG_IDENTIFIER": "bluetoothd", "MESSAGE": "first", "__REALTIME_TIMESTAMP": "1000000"},
        {"SYSLOG_IDENTIFIER": "bluetoothd", "MESSAGE": "second\nmore", "__REALTIME_TIMESTAMP": "2000000"},
        {"_COMM": "kernel", "MESSAGE": [104, 105], "__REALTIME_TIMESTAMP": "3000000"},
    ]) + "\nnot json\n"
    sources, total = health.parse_journal(lines)
    assert total == 3
    assert [(s.name, s.count, s.last_message, s.last_time) for s in sources] == [
        ("bluetoothd", 2, "second", 2.0), ("kernel", 1, "hi", 3.0)]


def test_parse_journal_blank_message():
    sources, total = health.parse_journal(json.dumps({"_COMM": "x", "MESSAGE": "  \n "}))
    assert (total, sources[0].last_message) == (1, "")


def test_recent_crashes(tmp_path, monkeypatch):
    monkeypatch.setattr(health, "CRASH_DIR", tmp_path)
    (tmp_path / "_usr_bin_nautilus.1000.crash").write_text("x")
    old = tmp_path / "_usr_bin_old.1000.crash"
    old.write_text("x")
    os.utime(old, (time.time() - 30 * 86400,) * 2)
    assert [p for p, _ in health.recent_crashes()] == ["/usr/bin/nautilus"]


def test_app_log_problems(tmp_path, monkeypatch):
    monkeypatch.setattr(health, "log_path", lambda: tmp_path)
    (tmp_path / "tracker.log").write_text(
        "2026-12-12 10:00:00.123 | INFO     | screentracker.tracker.daemon:run:93 - Tracker started\n"
        "2026-12-12 10:05:00.456 | ERROR    | screentracker.tracker.daemon:tick:120 - Probe failed\n")
    assert health.app_log_problems() == [("2026-12-12 10:05", "ERROR", "Probe failed")]
