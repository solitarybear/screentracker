"""Local system health: failed services, crashes, errors since startup, ScreenTracker's own log.

Everything is read from this computer (systemd journal, /var/crash, log files). Nothing is sent anywhere.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import time
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

from screentracker.paths import IS_WINDOWS, log_path

CRASH_DIR = Path("/var/crash")
_LOG_LINE = re.compile(r"^(\S+ \S+) \| (WARNING|ERROR|CRITICAL)\s*\| [^-]+- (.*)$")


@dataclass
class ErrorSource:
    name: str
    count: int
    last_message: str
    last_time: float


@dataclass
class Health:
    boot_time: float | None = None
    failed_units: list[str] = field(default_factory=list)
    crashes: list[tuple[str, float]] = field(default_factory=list)  # (program, when)
    error_sources: list[ErrorSource] = field(default_factory=list)
    error_total: int = 0
    journal_readable: bool = True
    app_log: list[tuple[str, str, str]] = field(default_factory=list)  # (time, level, message)


def _run(cmd: list[str], timeout: float = 6.0) -> str:
    if not shutil.which(cmd[0]):
        return ""
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def boot_time() -> float | None:
    if IS_WINDOWS:
        import ctypes

        ctypes.windll.kernel32.GetTickCount64.restype = ctypes.c_ulonglong
        return time.time() - ctypes.windll.kernel32.GetTickCount64() / 1000.0
    try:
        for line in Path("/proc/stat").read_text().splitlines():
            if line.startswith("btime "):
                return float(line.split()[1])
    except OSError:
        pass
    return None


def failed_units() -> list[str]:
    units = []
    for scope in ([], ["--user"]):
        out = _run(["systemctl", *scope, "--failed", "--no-legend", "--plain", "--no-pager"])
        units += [line.split()[0] for line in out.splitlines() if line.strip()]
    return units


def recent_crashes(days: int = 7) -> list[tuple[str, float]]:
    """Apport crash reports (Ubuntu writes /var/crash/<path>.<uid>.crash)."""
    cutoff = time.time() - days * 86400
    out = []
    try:
        files = list(CRASH_DIR.glob("*.crash"))
    except OSError:
        files = []
    for f in files:
        try:
            mtime = f.stat().st_mtime
        except OSError:
            continue
        if mtime >= cutoff:
            program = f.name.rsplit(".", 2)[0].replace("_", "/")
            out.append((program, mtime))
    return sorted(out, key=lambda x: -x[1])


def parse_journal(lines: str) -> tuple[list[ErrorSource], int]:
    counts: Counter[str] = Counter()
    last: dict[str, tuple[str, float]] = {}
    for line in lines.splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        name = e.get("SYSLOG_IDENTIFIER") or e.get("_COMM") or e.get("_SYSTEMD_UNIT") or "unknown"
        msg = e.get("MESSAGE", "")
        if isinstance(msg, list):  # binary messages arrive as byte arrays
            msg = bytes(b for b in msg if isinstance(b, int) and 0 <= b < 256).decode("utf-8", "replace")
        ts = int(e.get("__REALTIME_TIMESTAMP", 0) or 0) / 1e6
        counts[name] += 1
        last[name] = ((str(msg).strip().splitlines() or [""])[0][:200], ts)
    sources = [ErrorSource(n, c, last[n][0], last[n][1]) for n, c in counts.most_common()]
    return sources, sum(counts.values())


def journal_errors(limit: int = 3000) -> tuple[list[ErrorSource], int, bool]:
    out = _run(["journalctl", "-b", "-p", "err", "-o", "json", "-n", str(limit), "--no-pager", "-q"])
    sources, total = parse_journal(out)
    readable = bool(out) or bool(_run(["journalctl", "-b", "-n", "1", "--no-pager", "-q"]))
    return sources, total, readable


def app_log_problems(limit: int = 12) -> list[tuple[str, str, str]]:
    rows = []
    for name in ("tracker.log", "dashboard.log", "application.log"):
        f = log_path() / name
        try:
            lines = f.read_text(encoding="utf-8", errors="replace").splitlines()[-4000:]
        except OSError:
            continue
        for line in lines:
            m = _LOG_LINE.match(line)
            if m:
                rows.append((m.group(1)[:16], m.group(2), m.group(3)[:200]))
    rows.sort(key=lambda r: r[0], reverse=True)
    return rows[:limit]


def collect() -> Health:
    if IS_WINDOWS:  # services, crash reports and the journal are Linux things
        return Health(boot_time=boot_time(), journal_readable=False, app_log=app_log_problems())
    sources, total, readable = journal_errors()
    return Health(boot_time=boot_time(), failed_units=failed_units(), crashes=recent_crashes(),
                  error_sources=sources, error_total=total, journal_readable=readable,
                  app_log=app_log_problems())
