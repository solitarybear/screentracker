"""Reading desktop state: focused window, idle time, screen lock.

GNOME on Wayland does not let ordinary programs see other windows, so the
primary source is the bundled GNOME Shell extension (D-Bus). On X11 (or for
XWayland windows) ``xprop`` is used as a fallback. Idle time and lock state
come from Mutter / GNOME ScreenSaver over D-Bus, with X11 fallbacks.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from loguru import logger

from screentracker.constants import (
    EXTENSION_BUS_NAME,
    EXTENSION_INTERFACE,
    EXTENSION_OBJECT_PATH,
)


@dataclass(frozen=True)
class WindowInfo:
    app: str
    app_id: str = ""
    title: str = ""
    pid: int | None = None

    @property
    def key(self) -> tuple[str, str]:
        return (self.app, self.title)


NO_WINDOW = WindowInfo("Desktop", "desktop", "")


class DesktopProbe(Protocol):
    name: str

    def focused_window(self) -> WindowInfo | None: ...
    def open_apps(self) -> list[str]: ...
    def idle_seconds(self) -> float: ...
    def is_locked(self) -> bool: ...


# --------------------------------------------------------------------- utils
_DESKTOP_SUFFIX = re.compile(r"\.desktop$")


def _pretty_app_name(app: str, app_id: str, wm_class: str) -> str:
    if app:
        return app.strip()
    raw = _DESKTOP_SUFFIX.sub("", app_id or wm_class or "").strip()
    if not raw:
        return "Unknown"
    # org.gnome.Nautilus -> Nautilus, firefox_firefox -> Firefox
    raw = raw.split(".")[-1] if "." in raw else raw
    raw = raw.split("_")[0]
    return raw.replace("-", " ").title() if raw.islower() else raw


def _proc_name(pid: int | None) -> str:
    if not pid:
        return ""
    try:
        return Path(f"/proc/{pid}/comm").read_text().strip()
    except OSError:
        return ""


def _run(cmd: list[str], timeout: float = 1.0) -> str | None:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return res.stdout if res.returncode == 0 else None


# ---------------------------------------------------------------- D-Bus (Qt)
class _QtBus:
    """Thin synchronous wrapper over QtDBus (already a dependency via PyQt6)."""

    def __init__(self) -> None:
        from PyQt6.QtCore import QCoreApplication
        from PyQt6.QtDBus import QDBusConnection, QDBusInterface, QDBusMessage

        if QCoreApplication.instance() is None:
            self._app = QCoreApplication([])  # needed by QtDBus
        self._Interface = QDBusInterface
        self._Reply = QDBusMessage.MessageType.ReplyMessage
        self.bus = QDBusConnection.sessionBus()
        self.connected = self.bus.isConnected()
        self._ifaces: dict[tuple[str, str, str], object] = {}

    def call(self, service: str, path: str, interface: str, method: str, *args):
        key = (service, path, interface)
        iface = self._ifaces.get(key)
        if iface is None:
            iface = self._Interface(service, path, interface, self.bus)
            iface.setTimeout(800)
            self._ifaces[key] = iface
        msg = iface.call(method, *args)
        if msg.type() != self._Reply:
            return None
        args = msg.arguments()
        return args[0] if args else None


# ------------------------------------------------------------------- probes
class GnomeProbe:
    """GNOME Shell (Wayland or X11) via D-Bus, with xprop as window fallback."""

    name = "gnome"

    def __init__(self) -> None:
        self.bus = _QtBus()
        self.x11 = X11Probe() if X11Probe.available() else None
        self.extension_ok = False

    def extension_available(self) -> bool:
        res = self.bus.call(
            EXTENSION_BUS_NAME, EXTENSION_OBJECT_PATH, EXTENSION_INTERFACE, "GetFocused"
        )
        self.extension_ok = res is not None
        return self.extension_ok

    def focused_window(self) -> WindowInfo | None:
        raw = self.bus.call(
            EXTENSION_BUS_NAME, EXTENSION_OBJECT_PATH, EXTENSION_INTERFACE, "GetFocused"
        )
        if raw is not None:
            self.extension_ok = True
            try:
                data = json.loads(raw) if raw else {}
            except ValueError:
                data = {}
            if not data:
                return NO_WINDOW
            raw_id = data.get("app_id") or ""
            if raw_id.startswith("window:"):  # no .desktop file: Shell invents an unstable id
                raw_id = ""
            app_id = raw_id or data.get("wm_class") or ""
            app = _pretty_app_name(data.get("app", ""), raw_id, data.get("wm_class", ""))
            return WindowInfo(app, _DESKTOP_SUFFIX.sub("", app_id), data.get("title", ""), data.get("pid"))
        self.extension_ok = False
        if self.x11:
            return self.x11.focused_window()
        return None

    def open_apps(self) -> list[str]:
        raw = self.bus.call(
            EXTENSION_BUS_NAME, EXTENSION_OBJECT_PATH, EXTENSION_INTERFACE, "ListWindows"
        )
        if raw is not None:
            try:
                wins = json.loads(raw) or []
            except ValueError:
                wins = []
            return sorted({
                _pretty_app_name(w.get("app", ""), w.get("app_id", ""), w.get("wm_class", ""))
                for w in wins if w
            })
        return self.x11.open_apps() if self.x11 else []

    def idle_seconds(self) -> float:
        ms = self.bus.call(
            "org.gnome.Mutter.IdleMonitor",
            "/org/gnome/Mutter/IdleMonitor/Core",
            "org.gnome.Mutter.IdleMonitor",
            "GetIdletime",
        )
        if ms is not None:
            return float(ms) / 1000.0
        return self.x11.idle_seconds() if self.x11 else 0.0

    def idle_inhibited(self) -> bool:
        """True while an app (e.g. a playing video) asks GNOME not to go idle."""
        flags = self.bus.call(
            "org.gnome.SessionManager", "/org/gnome/SessionManager",
            "org.freedesktop.DBus.Properties", "Get",
            "org.gnome.SessionManager", "InhibitedActions",
        )
        try:
            return bool(int(flags) & 8)
        except (TypeError, ValueError):
            return False

    def is_locked(self) -> bool:
        res = self.bus.call(
            "org.gnome.ScreenSaver", "/org/gnome/ScreenSaver", "org.gnome.ScreenSaver", "GetActive"
        )
        return bool(res)

    @property
    def detail(self) -> str:
        if self.extension_ok:
            return "gnome-extension"
        return "gnome-xwayland-only" if self.x11 else "gnome-no-window-info"


class X11Probe:
    """Plain X11 desktops (and XWayland windows) via xprop / xprintidle."""

    name = "x11"
    _ID = re.compile(r"window id # (0x[0-9a-fA-F]+)")

    @staticmethod
    def available() -> bool:
        return bool(os.environ.get("DISPLAY")) and shutil.which("xprop") is not None

    def focused_window(self) -> WindowInfo | None:
        out = _run(["xprop", "-root", "_NET_ACTIVE_WINDOW"])
        m = self._ID.search(out or "")
        if not m or int(m.group(1), 16) == 0:
            return None
        wid = m.group(1)
        out = _run(["xprop", "-id", wid, "WM_CLASS", "_NET_WM_NAME", "_NET_WM_PID"]) or ""
        wm_class = title = ""
        pid = None
        for line in out.splitlines():
            if line.startswith("WM_CLASS"):
                parts = re.findall(r'"((?:[^"\\]|\\.)*)"', line)
                wm_class = parts[-1] if parts else ""
            elif line.startswith("_NET_WM_NAME"):
                m2 = re.search(r'=\s*"(.*)"\s*$', line)
                title = m2.group(1).encode().decode("unicode_escape", "ignore") if m2 else ""
                try:
                    title = title.encode("latin-1").decode("utf-8")
                except (UnicodeEncodeError, UnicodeDecodeError):
                    pass
            elif line.startswith("_NET_WM_PID"):
                try:
                    pid = int(line.split("=")[1].strip())
                except (IndexError, ValueError):
                    pid = None
        app = _pretty_app_name("", "", wm_class or _proc_name(pid))
        return WindowInfo(app, wm_class, title, pid)

    def open_apps(self) -> list[str]:
        out = _run(["wmctrl", "-lx"]) if shutil.which("wmctrl") else None
        if not out:
            return []
        apps = set()
        for line in out.splitlines():
            parts = line.split(None, 3)
            if len(parts) >= 3:
                apps.add(_pretty_app_name("", "", parts[2].split(".")[-1]))
        return sorted(apps)

    def idle_seconds(self) -> float:
        if shutil.which("xprintidle"):
            out = _run(["xprintidle"])
            if out and out.strip().isdigit():
                return int(out.strip()) / 1000.0
        return 0.0

    def is_locked(self) -> bool:
        return False

    @property
    def detail(self) -> str:
        return "x11"


def create_probe() -> DesktopProbe:
    if sys.platform == "win32":
        from .windows import WindowsProbe

        return WindowsProbe()
    desktop = os.environ.get("XDG_CURRENT_DESKTOP", "").lower()
    if "gnome" in desktop or "unity" in desktop or os.environ.get("GNOME_SETUP_DISPLAY"):
        try:
            probe = GnomeProbe()
            if probe.bus.connected:
                if not probe.extension_available():
                    logger.warning(
                        "GNOME extension not active - only XWayland windows can be identified. "
                        "Run `screentracker setup` and log out/in."
                    )
                return probe
        except Exception as exc:  # pragma: no cover - depends on desktop
            logger.warning(f"GNOME D-Bus probe unavailable: {exc}")
    if X11Probe.available():
        return X11Probe()
    raise RuntimeError(
        "No supported desktop found. ScreenTracker needs Windows, GNOME (Wayland/X11) or an X11 session."
    )
