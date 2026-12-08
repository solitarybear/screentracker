"""
Project exceptions.
"""


class ScreenTrackerError(Exception):
    """Base exception."""


class DatabaseError(ScreenTrackerError):
    """Database related errors."""


class TrackerError(ScreenTrackerError):
    """Tracker errors."""


class ConfigurationError(ScreenTrackerError):
    """Configuration errors."""