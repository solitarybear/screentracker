"""Filesystem locations.

All user data lives in ``~/.local/share/ScreenTracker`` (Windows: ``%LOCALAPPDATA%/ScreenTracker``) unless the
``SCREENTRACKER_HOME`` environment variable points somewhere else (handy for
tests and for running a second, throw-away instance).
"""

import os
import sys
from pathlib import Path

from .constants import DATABASE_NAME

IS_WINDOWS = sys.platform == "win32"


def data_root() -> Path:
    override = os.environ.get("SCREENTRACKER_HOME")
    if override:
        return Path(override).expanduser()
    if IS_WINDOWS:
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "ScreenTracker"
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg) if xdg else Path.home() / ".local" / "share"
    return base / "ScreenTracker"


def config_path() -> Path:
    return data_root() / "config"


def config_file() -> Path:
    return config_path() / "settings.json"


def database_path() -> Path:
    return data_root() / "database"


def database_file() -> Path:
    return database_path() / DATABASE_NAME


def log_path() -> Path:
    return data_root() / "logs"


def export_path() -> Path:
    return data_root() / "exports"


def lock_file() -> Path:
    return data_root() / "tracker.lock"


def ensure_directories() -> None:
    for directory in (data_root(), config_path(), database_path(), log_path(), export_path()):
        directory.mkdir(parents=True, exist_ok=True)


PROJECT_SOURCE_ROOT = Path(__file__).resolve().parent.parent
RESOURCES_DIR = Path(__file__).resolve().parent / "resources"
