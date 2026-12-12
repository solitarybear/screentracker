"""Default settings, categories and categorisation rules."""

from __future__ import annotations

import copy

# type: productive | neutral | distracting
DEFAULT_CATEGORIES: dict[str, dict[str, str]] = {
    "Development": {"type": "productive", "color": "#6C8CFF"},
    "Productivity": {"type": "productive", "color": "#4CC38A"},
    "Learning": {"type": "productive", "color": "#3BBCC9"},
    "Communication": {"type": "neutral", "color": "#B08CF0"},
    "Browsing": {"type": "neutral", "color": "#9FB3C8"},
    "System": {"type": "neutral", "color": "#7A8B99"},
    "Entertainment": {"type": "distracting", "color": "#F07167"},
    "Social Media": {"type": "distracting", "color": "#F28AC0"},
    "Games": {"type": "distracting", "color": "#F4A259"},
    "Uncategorized": {"type": "neutral", "color": "#5E6B76"},
}

# Colours shipped in 1.0.0; settings still using them are moved to the new palette.
LEGACY_COLORS = {
    "#4f8cff": "#6C8CFF", "#22c55e": "#4CC38A", "#14b8a6": "#3BBCC9", "#a855f7": "#B08CF0",
    "#f59e0b": "#9FB3C8", "#64748b": "#7A8B99", "#ef4444": "#F07167", "#ec4899": "#F28AC0",
    "#f97316": "#F4A259", "#94a3b8": "#5E6B76",
}

UNCATEGORIZED = "Uncategorized"
CATEGORY_TYPES = ("productive", "neutral", "distracting")


def _app(pattern: str, category: str) -> dict[str, str]:
    return {"field": "app", "pattern": pattern, "category": category}


def _title(pattern: str, category: str) -> dict[str, str]:
    return {"field": "title", "pattern": pattern, "category": category}


# Rules are matched top to bottom, case-insensitively, as substrings of the
# application name / id. A pattern starting with "re:" is a regular
# expression. Title rules refine apps whose app category is "Browsing"
# (e.g. YouTube in Firefox becomes Entertainment).
DEFAULT_RULES: list[dict[str, str]] = [
    # Development
    *[_app(p, "Development") for p in (
        "code", "vscodium", "jetbrains", "pycharm", "intellij", "webstorm",
        "clion", "android studio", "terminal", "kgx", "ptyxis", "console",
        "konsole", "kitty", "alacritty", "wezterm", "tilix", "terminator",
        "guake", "sublime", "vim", "emacs", "zed", "geany", "kate",
        "texteditor", "text editor", "gedit", "builder", "postman", "insomnia",
        "dbeaver", "docker", "gitkraken", "meld", "claude",
    )],
    # Productivity
    *[_app(p, "Productivity") for p in (
        "libreoffice", "soffice", "onlyoffice", "wps", "evince", "papers",
        "okular", "document viewer", "obsidian", "notion", "logseq", "joplin",
        "xournal", "zotero", "calendar", "gnome-calendar", "todo", "planner",
        "inkscape", "gimp", "krita", "blender", "figma", "drawio", "kdenlive",
        "calculator",
    )],
    # Communication
    *[_app(p, "Communication") for p in (
        "thunderbird", "evolution", "geary", "mailspring", "slack", "telegram",
        "signal", "zoom", "teams", "skype", "element", "whatsapp", "zapzap",
    )],
    *[_app(p, "Social Media") for p in ("discord",)],
    # Entertainment / games
    *[_app(p, "Entertainment") for p in (
        "vlc", "mpv", "totem", "videos", "celluloid", "spotify", "rhythmbox",
        "lollypop", "amberol", "netflix", "stremio", "kodi",
    )],
    *[_app(p, "Games") for p in ("steam", "lutris", "heroic", "minecraft", "retroarch")],
    # Browsers
    *[_app(p, "Browsing") for p in (
        "firefox", "chrom", "brave", "edge", "opera", "vivaldi", "epiphany",
        "web browser", "zen", "librewolf", "floorp",
    )],
    # System
    *[_app(p, "System") for p in (
        "nautilus", "files", "settings", "control-center", "system monitor",
        "gnome-system-monitor", "software", "update", "disks", "tweaks",
        "extension", "gnome-shell", "nemo", "dolphin", "thunar",
    )],
    # Title refinements for browsers
    *[_title(p, "Entertainment") for p in (
        "youtube", "netflix", "prime video", "hotstar", "twitch", "spotify",
        "disney+", "crunchyroll", "jiocinema",
    )],
    *[_title(p, "Social Media") for p in (
        "reddit", "instagram", "facebook", "twitter", "/ x", "on x:", "tiktok",
        "linkedin", "pinterest", "threads",
    )],
    *[_title(p, "Learning") for p in (
        "coursera", "udemy", "edx", "khan academy", "wikipedia", "leetcode",
        "geeksforgeeks", "codeforces", "hackerrank", "nptel", "tutorial", "course",
    )],
    *[_title(p, "Productivity") for p in (
        "google docs", "google sheets", "google slides", "drive", "notion",
        "overleaf", "trello", "calendar",
    )],
    *[_title(p, "Communication") for p in (
        "gmail", "outlook", "mail", "slack", "whatsapp", "teams", "meet",
        "zoom", "telegram", "discord",
    )],
    *[_title(p, "Development") for p in (
        "github", "gitlab", "bitbucket", "stack overflow", "stackoverflow",
        "localhost", "127.0.0.1", "documentation", "docs", "mdn", "readthedocs",
        "pypi", "npm", "claude", "chatgpt", "jira", "vercel",
    )],
]

DEFAULT_SETTINGS: dict = {
    "theme": "system",
    "sample_interval": 1.0,
    "idle_timeout": 300,
    "store_titles": True,
    "media_counts_as_active": True,
    "excluded_apps": [],
    "notifications": True,
    "break_reminder_minutes": 50,
    "break_reset_minutes": 3,
    "daily_goal_minutes": 240,
    "daily_limits": {},
    "retention_days": 0,
    "categories": DEFAULT_CATEGORIES,
    "category_rules": DEFAULT_RULES,
}


def default_settings() -> dict:
    return copy.deepcopy(DEFAULT_SETTINGS)
