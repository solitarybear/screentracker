"""Desktop notifications: ``notify-send`` (libnotify) on Linux, a toast through PowerShell on Windows."""

from __future__ import annotations

import base64
import os
import shutil
import subprocess
from collections import deque

from loguru import logger

from screentracker.paths import IS_WINDOWS

# Title and body arrive in environment variables, so no text is ever pasted into the script.
# shortcut: toasts are labelled "Windows PowerShell"; register our own AppUserModelID for a proper name
_TOAST = """
[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
$xml = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent(
    [Windows.UI.Notifications.ToastTemplateType]::ToastText02)
$text = $xml.GetElementsByTagName('text')
$text.Item(0).AppendChild($xml.CreateTextNode($env:ST_TITLE)) | Out-Null
$text.Item(1).AppendChild($xml.CreateTextNode($env:ST_BODY)) | Out-Null
$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\\WindowsPowerShell\\v1.0\\powershell.exe'
[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($app).Show(
    [Windows.UI.Notifications.ToastNotification]::new($xml))
"""
CREATE_NO_WINDOW = 0x08000000


def command(title: str, body: str, urgency: str, cmd: str) -> tuple[list[str], dict | None]:
    """The program to run and its extra environment."""
    if IS_WINDOWS:
        script = base64.b64encode(_TOAST.encode("utf-16-le")).decode()
        return ([cmd, "-NoProfile", "-NonInteractive", "-WindowStyle", "Hidden", "-EncodedCommand", script],
                {**os.environ, "ST_TITLE": title, "ST_BODY": body})
    return [cmd, "-a", "ScreenTracker", "-u", urgency, "-i", "preferences-system-time", title, body], None


class Notifier:
    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self._cmd = shutil.which("powershell" if IS_WINDOWS else "notify-send")
        self.sent: deque[tuple[str, str]] = deque(maxlen=100)  # recent ones, for tests / debugging

    def send(self, title: str, body: str, urgency: str = "normal") -> None:
        self.sent.append((title, body))
        logger.info(f"Notification: {title} - {body}")
        if not self.enabled or not self._cmd:
            return
        args, env = command(title, body, urgency, self._cmd)
        try:
            subprocess.Popen(args, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                             creationflags=CREATE_NO_WINDOW if IS_WINDOWS else 0)
        except OSError as exc:
            logger.warning(f"Notification failed: {exc}")
