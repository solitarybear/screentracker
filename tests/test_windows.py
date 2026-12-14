"""Windows support: the plain logic runs everywhere, the Win32 calls only on Windows (CI)."""

import base64
import os
import sys

import pytest

from screentracker.tracker.windows import app_name

on_windows = pytest.mark.skipif(sys.platform != "win32", reason="needs Windows")


def test_app_name_from_exe_and_description():
    assert app_name(r"C:\Program Files\Google\Chrome\Application\chrome.exe", "Google Chrome", "x") == \
        ("Google Chrome", "chrome")
    assert app_name(r"C:\Windows\notepad.exe", "", "a.txt - Notepad") == ("Notepad", "notepad")
    assert app_name(r"C:\Windows\System32\ApplicationFrameHost.exe", "Application Frame Host", "Calculator") == \
        ("Calculator", "applicationframehost")
    assert app_name("", "", "") == ("Unknown", "unknown")


def test_windows_accent_colour():
    from screentracker.dashboard.theme import abgr_to_hex

    assert abgr_to_hex(0xFFD47800) == "#0078D4"


def test_toast_keeps_text_out_of_the_script(monkeypatch):
    from screentracker.tracker import notifier

    monkeypatch.setattr(notifier, "IS_WINDOWS", True)
    args, env = notifier.command("Break'; rm -rf", "Body", "normal", "powershell")
    script = base64.b64decode(args[args.index("-EncodedCommand") + 1]).decode("utf-16-le")
    assert "Break" not in script and "$env:ST_TITLE" in script
    assert env["ST_TITLE"] == "Break'; rm -rf"


def test_app_command_in_a_bundled_exe(monkeypatch):
    from screentracker import installer

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", r"C:\Apps\ScreenTracker\ScreenTracker.exe")
    assert installer.app_command("daemon") == [r"C:\Apps\ScreenTracker\ScreenTracker.exe", "daemon"]


@on_windows
def test_win32_probe_calls_work():
    from screentracker.tracker.windows import WindowsProbe

    probe = WindowsProbe()
    probe.focused_window()  # a CI runner may have no foreground window; it must not raise
    assert probe.idle_seconds() >= 0
    assert isinstance(probe.is_locked(), bool)
    assert isinstance(probe.open_apps(), list)


@on_windows
def test_only_one_tracker_runs():
    from screentracker.tracker.daemon import AlreadyRunning, acquire_lock

    first = acquire_lock()
    try:
        with pytest.raises(AlreadyRunning):
            acquire_lock()
        from screentracker.installer import tracker_pid

        assert tracker_pid() == os.getpid()  # uninstall can still read who holds the lock
    finally:
        first.close()
