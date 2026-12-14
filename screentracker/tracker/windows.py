"""Reading desktop state on Windows through the Win32 API (ctypes; no extra packages).

The focused window comes from GetForegroundWindow, its app from the process's .exe and that
file's description ("Google Chrome" rather than "chrome"), idle time from GetLastInputInfo and
the lock screen from OpenInputDesktop (it fails while the secure desktop is up).
"""

from __future__ import annotations

import ntpath
import struct
from functools import lru_cache

from .backends import WindowInfo

PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
DESKTOP_SWITCHDESKTOP = 0x0100
GW_OWNER = 4
DWMWA_CLOAKED = 14


def app_name(exe: str, description: str, title: str) -> tuple[str, str]:
    """``(app, app_id)`` for a window: the file description, else the .exe name."""
    stem = ntpath.splitext(ntpath.basename(exe))[0]
    if stem.lower() == "applicationframehost":  # Store apps all run inside this host
        # shortcut: names a Store app by its window title; use the hosted child process if titles vary
        return (title.split(" - ")[-1].strip() or "Windows app"), "applicationframehost"
    if not stem:
        return "Unknown", "unknown"
    desc = description.strip()
    return (desc if desc and len(desc) <= 60 else stem[:1].upper() + stem[1:]), stem.lower()


class WindowsProbe:
    name = "windows"
    detail = "windows"

    def __init__(self) -> None:
        import ctypes
        from ctypes import wintypes

        self._c, self._w = ctypes, wintypes
        self.user32 = ctypes.WinDLL("user32", use_last_error=True)
        self.kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.version = ctypes.WinDLL("version")
        self.dwmapi = ctypes.WinDLL("dwmapi")
        u, k = self.user32, self.kernel32
        # 64-bit handles must not be squeezed through ctypes' default int
        u.GetForegroundWindow.restype = wintypes.HWND
        u.GetWindowTextLengthW.argtypes = [wintypes.HWND]
        u.GetWindowTextW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
        u.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
        u.IsWindowVisible.argtypes = [wintypes.HWND]
        u.GetWindow.argtypes = [wintypes.HWND, wintypes.UINT]
        u.GetWindow.restype = wintypes.HWND
        u.OpenInputDesktop.restype = wintypes.HANDLE
        u.CloseDesktop.argtypes = [wintypes.HANDLE]
        k.OpenProcess.restype = wintypes.HANDLE
        k.CloseHandle.argtypes = [wintypes.HANDLE]
        k.QueryFullProcessImageNameW.argtypes = [wintypes.HANDLE, wintypes.DWORD, wintypes.LPWSTR,
                                                 ctypes.POINTER(wintypes.DWORD)]
        k.GetTickCount.restype = wintypes.DWORD
        self.dwmapi.DwmGetWindowAttribute.argtypes = [wintypes.HWND, wintypes.DWORD,
                                                      ctypes.POINTER(wintypes.DWORD), wintypes.DWORD]

        class LastInput(ctypes.Structure):
            _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]

        self._LastInput = LastInput
        self._describe = lru_cache(maxsize=256)(self._file_description)

    # ------------------------------------------------------------- helpers
    def _title(self, hwnd) -> str:
        n = self.user32.GetWindowTextLengthW(hwnd)
        buf = self._c.create_unicode_buffer(n + 1)
        self.user32.GetWindowTextW(hwnd, buf, n + 1)
        return buf.value

    def _pid(self, hwnd) -> int:
        pid = self._w.DWORD()
        self.user32.GetWindowThreadProcessId(hwnd, self._c.byref(pid))
        return pid.value

    def _exe(self, pid: int) -> str:
        h = self.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not h:
            return ""
        try:
            buf = self._c.create_unicode_buffer(32768)
            size = self._w.DWORD(len(buf))
            return buf.value if self.kernel32.QueryFullProcessImageNameW(h, 0, buf, self._c.byref(size)) else ""
        finally:
            self.kernel32.CloseHandle(h)

    def _file_description(self, exe: str) -> str:
        c, v = self._c, self.version
        size = v.GetFileVersionInfoSizeW(exe, None)
        if not size:
            return ""
        data = c.create_string_buffer(size)
        if not v.GetFileVersionInfoW(exe, 0, size, data):
            return ""
        ptr, n = c.c_void_p(), self._w.UINT()
        if not v.VerQueryValueW(data, "\\VarFileInfo\\Translation", c.byref(ptr), c.byref(n)) or n.value < 4:
            return ""
        lang, codepage = struct.unpack("<HH", c.string_at(ptr.value, 4))
        key = f"\\StringFileInfo\\{lang:04x}{codepage:04x}\\FileDescription"
        if not v.VerQueryValueW(data, key, c.byref(ptr), c.byref(n)) or not n.value:
            return ""
        return c.wstring_at(ptr.value, n.value).rstrip("\0")

    def _window(self, hwnd) -> WindowInfo:
        title, pid = self._title(hwnd), self._pid(hwnd)
        exe = self._exe(pid)
        app, app_id = app_name(exe, self._describe(exe) if exe else "", title)
        return WindowInfo(app, app_id, title, pid)

    # --------------------------------------------------------------- probe
    def focused_window(self) -> WindowInfo | None:
        hwnd = self.user32.GetForegroundWindow()
        return self._window(hwnd) if hwnd else None

    def open_apps(self) -> list[str]:
        c, w = self._c, self._w
        apps: set[str] = set()

        def visit(hwnd, _lparam):
            cloaked = w.DWORD()
            self.dwmapi.DwmGetWindowAttribute(hwnd, DWMWA_CLOAKED, c.byref(cloaked), c.sizeof(cloaked))
            if (self.user32.IsWindowVisible(hwnd) and self.user32.GetWindowTextLengthW(hwnd)
                    and not self.user32.GetWindow(hwnd, GW_OWNER) and not cloaked.value):
                apps.add(self._window(hwnd).app)
            return True

        self.user32.EnumWindows(c.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)(visit), 0)
        return sorted(apps)

    def idle_seconds(self) -> float:
        info = self._LastInput(self._c.sizeof(self._LastInput), 0)
        if not self.user32.GetLastInputInfo(self._c.byref(info)):
            return 0.0
        return ((self.kernel32.GetTickCount() - info.dwTime) & 0xFFFFFFFF) / 1000.0  # ticks wrap at 49 days

    def is_locked(self) -> bool:
        desk = self.user32.OpenInputDesktop(0, False, DESKTOP_SWITCHDESKTOP)
        if not desk:
            return True
        self.user32.CloseDesktop(desk)
        return False
