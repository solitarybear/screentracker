"""Rule based categorisation of apps and (browser) window titles."""

from __future__ import annotations

import re
from functools import lru_cache

from screentracker.config.defaults import UNCATEGORIZED


class _Rule:
    __slots__ = ("field", "category", "_needle", "_regex")

    def __init__(self, field: str, pattern: str, category: str):
        self.field = field
        self.category = category
        self._needle = None
        self._regex = None
        if pattern.startswith("re:"):
            try:
                self._regex = re.compile(pattern[3:], re.IGNORECASE)
            except re.error:
                self._needle = pattern[3:].lower()
        else:
            self._needle = pattern.lower()

    def matches(self, text: str) -> bool:
        if self._regex is not None:
            return bool(self._regex.search(text))
        return self._needle in text.lower()


class Categorizer:
    BROWSING = "Browsing"

    def __init__(self, settings: dict):
        self.categories: dict[str, dict] = settings.get("categories", {})
        rules = settings.get("category_rules", [])
        self.app_rules = [_Rule("app", r["pattern"], r["category"]) for r in rules if r["field"] == "app"]
        self.title_rules = [
            _Rule("title", r["pattern"], r["category"]) for r in rules if r["field"] == "title"
        ]
        self._cache_app = lru_cache(maxsize=4096)(self._app_category)
        self._cache_full = lru_cache(maxsize=16384)(self._categorize)

    def _app_category(self, app: str, app_id: str) -> str:
        for rule in self.app_rules:
            if rule.matches(app) or (app_id and rule.matches(app_id)):
                return rule.category if rule.category in self.categories else UNCATEGORIZED
        return UNCATEGORIZED

    def _categorize(self, app: str, app_id: str, title: str) -> str:
        base = self._cache_app(app, app_id)
        if title and base == self.BROWSING:
            for rule in self.title_rules:
                if rule.matches(title):
                    return rule.category if rule.category in self.categories else base
        return base

    def app_category(self, app: str, app_id: str = "") -> str:
        return self._cache_app(app, app_id)

    def categorize(self, app: str, app_id: str = "", title: str = "") -> str:
        return self._cache_full(app, app_id, title)

    def category_type(self, category: str) -> str:
        return self.categories.get(category, {}).get("type", "neutral")

    def color(self, category: str) -> str:
        return self.categories.get(category, {}).get("color", "#94a3b8")

    def names(self) -> list[str]:
        return list(self.categories)
