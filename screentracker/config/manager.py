"""Loading and saving ``settings.json``."""

from __future__ import annotations

import copy
import json
import os
import tempfile
from pathlib import Path
from typing import Any

from loguru import logger

from screentracker.exceptions import ConfigurationError
from screentracker.paths import config_file, ensure_directories

from .defaults import CATEGORY_TYPES, LEGACY_COLORS, DEFAULT_SETTINGS, UNCATEGORIZED, default_settings

_LEGACY_KEYS = {"track_interval": "sample_interval"}


def _validate(cfg: dict) -> dict:
    """Coerce values into sane ranges; never raises for user typos."""
    def num(key, lo, hi, cast=float):
        try:
            cfg[key] = cast(min(hi, max(lo, cast(cfg[key]))))
        except (TypeError, ValueError):
            cfg[key] = DEFAULT_SETTINGS[key]

    num("sample_interval", 0.5, 10.0)
    num("idle_timeout", 30, 3600, int)
    num("break_reminder_minutes", 0, 600, int)
    num("break_reset_minutes", 1, 60, int)
    num("daily_goal_minutes", 0, 1440, int)
    num("retention_days", 0, 36500, int)
    for key in ("store_titles", "notifications", "media_counts_as_active"):
        cfg[key] = bool(cfg.get(key, DEFAULT_SETTINGS[key]))
    if not isinstance(cfg.get("excluded_apps"), list):
        cfg["excluded_apps"] = []
    cfg["excluded_apps"] = [str(a) for a in cfg["excluded_apps"] if str(a).strip()]
    limits = cfg.get("daily_limits")
    clean_limits: dict[str, int] = {}
    if isinstance(limits, dict):
        for name, minutes in limits.items():
            try:
                if int(minutes) > 0:
                    clean_limits[str(name)] = int(minutes)
            except (TypeError, ValueError):
                continue
    cfg["daily_limits"] = clean_limits
    if not isinstance(cfg.get("categories"), dict) or not cfg["categories"]:
        cfg["categories"] = copy.deepcopy(DEFAULT_SETTINGS["categories"])
    cfg["categories"].setdefault(UNCATEGORIZED, {"type": "neutral", "color": "#5E6B76"})
    for meta in cfg["categories"].values():
        if meta.get("type") not in CATEGORY_TYPES:
            meta["type"] = "neutral"
        meta.setdefault("color", "#5E6B76")
        meta["color"] = LEGACY_COLORS.get(str(meta["color"]).lower(), meta["color"])
    rules = cfg.get("category_rules")
    if not isinstance(rules, list):
        rules = copy.deepcopy(DEFAULT_SETTINGS["category_rules"])
    cfg["category_rules"] = [
        r for r in rules
        if isinstance(r, dict) and r.get("pattern") and r.get("field") in ("app", "title")
        and r.get("category")
    ]
    return cfg


class ConfigManager:
    """Reads/writes settings, filling in defaults for missing keys."""

    def __init__(self, path: Path | None = None):
        ensure_directories()
        self.path = path or config_file()
        if not self.path.exists():
            self.save(default_settings())

    def mtime(self) -> float:
        try:
            return self.path.stat().st_mtime
        except OSError:
            return 0.0

    def load(self) -> dict[str, Any]:
        cfg = default_settings()
        try:
            with open(self.path, encoding="utf-8") as f:
                stored = json.load(f)
            if not isinstance(stored, dict):
                raise ValueError("settings root must be an object")
        except (OSError, ValueError) as exc:
            logger.warning(f"Could not read settings ({exc}); using defaults")
            return _validate(cfg)
        for old, new in _LEGACY_KEYS.items():
            if old in stored and new not in stored:
                stored[new] = stored.pop(old)
        cfg.update({k: v for k, v in stored.items() if k in cfg or k == "version"})
        return _validate(cfg)

    def save(self, config: dict[str, Any]) -> None:
        """Atomic write so the tracker never reads a half-written file."""
        config = _validate(copy.deepcopy(config))
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            fd, tmp = tempfile.mkstemp(dir=self.path.parent, prefix=".settings-", suffix=".json")
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(config, f, indent=2, ensure_ascii=False)
            os.replace(tmp, self.path)
        except OSError as exc:
            raise ConfigurationError(f"Could not save settings: {exc}") from exc

    def update(self, **changes: Any) -> dict[str, Any]:
        cfg = self.load()
        cfg.update(changes)
        self.save(cfg)
        return cfg

    def reset(self) -> dict[str, Any]:
        cfg = default_settings()
        self.save(cfg)
        return cfg
