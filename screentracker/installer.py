"""Per-user installation: GNOME extension, systemd user service, app launcher.
On Windows: start at sign-in (the per-user Run key) and a Start menu shortcut.

Nothing here needs root or admin rights; everything is per user.
"""

from __future__ import annotations

import ast
import os
import shutil
import subprocess
import sys
from pathlib import Path

from screentracker.constants import EXTENSION_UUID
from screentracker.paths import IS_WINDOWS, PROJECT_SOURCE_ROOT, RESOURCES_DIR, lock_file

HOME = Path.home()
EXT_SRC = RESOURCES_DIR / "gnome-extension" / EXTENSION_UUID
EXT_DST = HOME / ".local/share/gnome-shell/extensions" / EXTENSION_UUID
SERVICE_NAME = "screentracker.service"
SERVICE_FILE = HOME / ".config/systemd/user" / SERVICE_NAME
DESKTOP_FILE = HOME / ".local/share/applications/screentracker.desktop"
ICON_FILE = HOME / ".local/share/icons/hicolor/scalable/apps/screentracker.svg"


def _run(cmd: list[str]) -> tuple[bool, str]:
    try:
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=20)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return False, str(exc)
    return res.returncode == 0, (res.stdout + res.stderr).strip()


def _python() -> str:
    return sys.executable


def app_command(*args: str) -> list[str]:
    """How to start ScreenTracker with ``args``: the bundled .exe, or Python (pythonw on Windows: no console)."""
    if getattr(sys, "frozen", False):  # a PyInstaller build
        return [sys.executable, *args]
    exe = Path(sys.executable)
    if IS_WINDOWS and exe.with_name("pythonw.exe").exists():
        exe = exe.with_name("pythonw.exe")
    return [str(exe), "-m", "screentracker", *args]


# ------------------------------------------------------------------- Windows
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "ScreenTracker"
DETACHED = 0x00000008 | 0x00000200 | 0x08000000  # DETACHED_PROCESS, NEW_PROCESS_GROUP, NO_WINDOW


def _start_menu_shortcut() -> Path:
    return Path(os.environ.get("APPDATA", HOME)) / "Microsoft/Windows/Start Menu/Programs/ScreenTracker.lnk"


def _install_windows(start: bool = True) -> list[str]:
    import winreg

    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
        winreg.SetValueEx(key, RUN_VALUE, 0, winreg.REG_SZ, subprocess.list2cmdline(app_command("daemon")))
    msgs = ["Tracker set to start when you sign in to Windows"]
    target, *args = app_command("dashboard")
    script = ("$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:ST_LNK); $s.TargetPath = $env:ST_EXE; "
              "$s.Arguments = $env:ST_ARGS; $s.Description = 'See where your screen time goes'; $s.Save()")
    lnk = _start_menu_shortcut()
    lnk.parent.mkdir(parents=True, exist_ok=True)
    try:
        res = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
                             env={**os.environ, "ST_LNK": str(lnk), "ST_EXE": target,
                                  "ST_ARGS": subprocess.list2cmdline(args)},
                             capture_output=True, timeout=20, creationflags=0x08000000)
        msgs.append("ScreenTracker added to the Start menu" if res.returncode == 0
                    else "Could not add the Start menu shortcut")
    except (OSError, subprocess.TimeoutExpired) as exc:
        msgs.append(f"Could not add the Start menu shortcut: {exc}")
    if start and not tracker_alive():
        start_tracker()
        msgs.append("Tracker started")
    return msgs


def _uninstall_windows() -> None:
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as key:
            winreg.DeleteValue(key, RUN_VALUE)
    except OSError:
        pass
    _start_menu_shortcut().unlink(missing_ok=True)
    pid = tracker_pid()
    if pid:
        try:
            os.kill(pid, 15)  # on Windows this ends the process
        except OSError:
            pass


def tracker_pid() -> int | None:
    try:
        return int(lock_file().read_text().strip() or 0) or None
    except (OSError, ValueError):
        return None


def tracker_alive() -> bool:
    from screentracker.analytics.engine import tracker_status
    from screentracker.database import Database

    with Database() as db:
        return tracker_status(db)["running"]


def start_tracker() -> None:
    """Start the background tracker now (the service on Linux when installed)."""
    if not IS_WINDOWS and SERVICE_FILE.exists():
        subprocess.run(["systemctl", "--user", "start", SERVICE_NAME], check=False)
        return
    kwargs = {"creationflags": DETACHED} if IS_WINDOWS else {"start_new_session": True}
    subprocess.Popen(app_command("daemon"), cwd=str(PROJECT_SOURCE_ROOT), stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True, **kwargs)


def autostart_enabled() -> bool:
    if not IS_WINDOWS:
        return SERVICE_FILE.exists()
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as key:
            return bool(winreg.QueryValueEx(key, RUN_VALUE)[0])
    except OSError:
        return False


# ----------------------------------------------------------- GNOME extension
def is_gnome() -> bool:
    return "gnome" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower()


def install_extension() -> str:
    if EXT_DST.exists():
        shutil.rmtree(EXT_DST)
    shutil.copytree(EXT_SRC, EXT_DST)
    ok, out = _run(["gsettings", "get", "org.gnome.shell", "enabled-extensions"])
    if not ok:
        return f"Extension copied to {EXT_DST}, but could not enable it: {out}"
    try:
        enabled = ast.literal_eval(out.replace("@as ", "")) if out else []
    except (ValueError, SyntaxError):
        enabled = []
    if EXTENSION_UUID not in enabled:
        enabled.append(EXTENSION_UUID)
        _run(["gsettings", "set", "org.gnome.shell", "enabled-extensions", str(enabled)])
    _run(["gsettings", "set", "org.gnome.shell", "disable-user-extensions", "false"])
    _run(["gnome-extensions", "enable", EXTENSION_UUID])  # works right away on X11
    return f"GNOME extension installed to {EXT_DST} and enabled"


def uninstall_extension() -> None:
    ok, out = _run(["gsettings", "get", "org.gnome.shell", "enabled-extensions"])
    if ok:
        try:
            enabled = ast.literal_eval(out.replace("@as ", ""))
            if EXTENSION_UUID in enabled:
                enabled.remove(EXTENSION_UUID)
                _run(["gsettings", "set", "org.gnome.shell", "enabled-extensions", str(enabled)])
        except (ValueError, SyntaxError):
            pass
    if EXT_DST.exists():
        shutil.rmtree(EXT_DST)


# ------------------------------------------------------------ systemd service
def service_unit() -> str:
    return f"""[Unit]
Description=ScreenTracker - offline screen time tracker
Documentation=file://{PROJECT_SOURCE_ROOT}/README.md
PartOf=graphical-session.target
After=graphical-session.target

[Service]
Type=simple
WorkingDirectory={PROJECT_SOURCE_ROOT}
ExecStart={_python()} -m screentracker daemon
Restart=on-failure
RestartSec=10
Environment=PYTHONUNBUFFERED=1
Nice=10
# Offline by design: the kernel refuses any network socket (only local D-Bus/unix sockets work).
RestrictAddressFamilies=AF_UNIX
NoNewPrivileges=yes

[Install]
WantedBy=graphical-session.target
"""


def install_service(start: bool = True) -> str:
    SERVICE_FILE.parent.mkdir(parents=True, exist_ok=True)
    SERVICE_FILE.write_text(service_unit())
    _run(["systemctl", "--user", "daemon-reload"])
    ok, out = _run(["systemctl", "--user", "enable", SERVICE_NAME])
    if not ok:
        return f"Service file written to {SERVICE_FILE} but enabling failed: {out}"
    if start:
        ok, out = _run(["systemctl", "--user", "restart", SERVICE_NAME])
        if not ok:
            return f"Service enabled but failed to start: {out}"
        return "Tracker service enabled and started (starts automatically at login)"
    return "Tracker service enabled (starts at next login)"


def uninstall_service() -> None:
    _run(["systemctl", "--user", "disable", "--now", SERVICE_NAME])
    if SERVICE_FILE.exists():
        SERVICE_FILE.unlink()
    _run(["systemctl", "--user", "daemon-reload"])


def service_offline() -> bool:
    """True when the installed service is locked to local sockets only."""
    try:
        return "RestrictAddressFamilies=AF_UNIX" in SERVICE_FILE.read_text()
    except OSError:
        return False


def service_active() -> bool:
    ok, out = _run(["systemctl", "--user", "is-active", SERVICE_NAME])
    return ok and out.strip() == "active"


# ----------------------------------------------------------- desktop launcher
def install_launcher() -> str:
    icon_src = RESOURCES_DIR / "icons" / "screentracker.svg"
    icon = str(icon_src)  # absolute path works everywhere
    try:  # prefer the icon theme so the name "screentracker" resolves
        ICON_FILE.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(icon_src, ICON_FILE)
        icon = "screentracker"
    except OSError:
        pass  # e.g. a root-owned ~/.local/share/icons
    DESKTOP_FILE.parent.mkdir(parents=True, exist_ok=True)
    DESKTOP_FILE.write_text(f"""[Desktop Entry]
Type=Application
Name=ScreenTracker
GenericName=Screen Time
Comment=See where your screen time goes
Exec={_python()} -m screentracker dashboard
Path={PROJECT_SOURCE_ROOT}
Icon={icon}
Terminal=false
Categories=System;Monitor;
Keywords=screen;time;usage;productivity;tracker;
StartupWMClass=screentracker
""")
    _run(["update-desktop-database", str(DESKTOP_FILE.parent)])
    return f"App launcher installed ({DESKTOP_FILE.name}) - find 'ScreenTracker' in your app grid"


def uninstall_launcher() -> None:
    for f in (DESKTOP_FILE, ICON_FILE):
        try:
            f.unlink(missing_ok=True)
        except OSError:
            pass


# ---------------------------------------------------------------- top level
def setup(start_service: bool = True, extension: bool = True) -> list[str]:
    if IS_WINDOWS:
        return _install_windows(start_service)
    msgs = []
    if extension and is_gnome():
        msgs.append(install_extension())
        if os.environ.get("XDG_SESSION_TYPE") == "wayland":
            msgs.append("ACTION NEEDED: log out and back in once so GNOME loads the extension "
                        "(until then only XWayland apps can be identified).")
    msgs.append(install_service(start_service))
    msgs.append(install_launcher())
    return msgs


def uninstall() -> list[str]:
    if IS_WINDOWS:
        _uninstall_windows()
        return ["Start at sign-in and the Start menu shortcut removed, tracker stopped. Your data was kept."]
    uninstall_service()
    uninstall_launcher()
    uninstall_extension()
    return ["Service, launcher and extension removed. Your data was kept."]
