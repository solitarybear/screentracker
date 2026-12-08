"""Shared state for all dashboard pages."""

from __future__ import annotations

from PyQt6.QtCore import QObject, pyqtSignal

from screentracker.analytics import Analytics
from screentracker.config.manager import ConfigManager
from screentracker.database import Database


class Context(QObject):
    settings_changed = pyqtSignal()
    data_changed = pyqtSignal()

    def __init__(self):
        super().__init__()
        self.config = ConfigManager()
        self.settings = self.config.load()
        self.db = Database()
        self.analytics = Analytics(self.db, self.settings)

    def save_settings(self, **changes) -> None:
        self.settings = self.config.update(**changes)
        self.analytics = Analytics(self.db, self.settings)
        self.settings_changed.emit()

    def reload_settings(self) -> None:
        self.settings = self.config.load()
        self.analytics = Analytics(self.db, self.settings)
        self.settings_changed.emit()

    def category_names(self) -> list[str]:
        return list(self.settings["categories"])

    def color(self, category: str) -> str:
        return self.analytics.cat.color(category)
