"""Desktop notifications via ``notify-send`` (libnotify)."""

from __future__ import annotations

import shutil
import subprocess
from collections import deque

from loguru import logger


class Notifier:
    def __init__(self, enabled: bool = True):
        self.enabled = enabled
        self._cmd = shutil.which("notify-send")
        self.sent: deque[tuple[str, str]] = deque(maxlen=100)  # recent ones, for tests / debugging

    def send(self, title: str, body: str, urgency: str = "normal") -> None:
        self.sent.append((title, body))
        logger.info(f"Notification: {title} - {body}")
        if not self.enabled or not self._cmd:
            return
        try:
            subprocess.Popen(
                [self._cmd, "-a", "ScreenTracker", "-u", urgency, "-i", "preferences-system-time",
                 title, body],
                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )
        except OSError as exc:
            logger.warning(f"notify-send failed: {exc}")
