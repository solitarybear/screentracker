"""ScreenTracker promises that nothing leaves the computer. Keep it that way."""

import re
from pathlib import Path

from screentracker.installer import service_unit

SRC = Path(__file__).resolve().parent.parent / "screentracker"
NETWORK = re.compile(
    r"^\s*(import|from)\s+(socket|ssl|urllib|http|requests|httpx|aiohttp|ftplib|smtplib|websocket)\b"
    r"|QtNetwork|QNetworkAccessManager|QWebEngine",
    re.M,
)


def test_no_network_code_in_source():
    hits = [f"{p.relative_to(SRC)}: {m.group(0).strip()}" for p in SRC.rglob("*.py")
            for m in NETWORK.finditer(p.read_text(encoding="utf-8"))]
    assert hits == []


def test_service_is_locked_to_local_sockets():
    unit = service_unit()
    assert "RestrictAddressFamilies=AF_UNIX" in unit
    assert "NoNewPrivileges=yes" in unit
