"""Date/time helpers. All timestamps are Unix epoch seconds (float)."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta


def day_bounds(day: date) -> tuple[float, float]:
    """Start and end of a local calendar day as epoch seconds (DST-safe)."""
    start = datetime.combine(day, time.min).astimezone()
    end = datetime.combine(day + timedelta(days=1), time.min).astimezone()
    return start.timestamp(), end.timestamp()


def range_bounds(first: date, last: date) -> tuple[float, float]:
    """Bounds covering every day from ``first`` to ``last`` inclusive."""
    return day_bounds(first)[0], day_bounds(last)[1]


def days_between(first: date, last: date) -> list[date]:
    return [first + timedelta(days=i) for i in range((last - first).days + 1)]


def to_local(ts: float) -> datetime:
    return datetime.fromtimestamp(ts)


def day_of(ts: float) -> date:
    return datetime.fromtimestamp(ts).date()


def overlap(a_start: float, a_end: float, b_start: float, b_end: float) -> float:
    return max(0.0, min(a_end, b_end) - max(a_start, b_start))


def format_duration(seconds: float, short: bool = False) -> str:
    """``3725`` -> ``1h 2m`` (or ``1:02`` when short)."""
    seconds = int(round(max(0.0, seconds)))
    hours, rem = divmod(seconds, 3600)
    minutes, secs = divmod(rem, 60)
    if short:
        return f"{hours}:{minutes:02d}"
    if hours:
        return f"{hours}h {minutes}m"
    if minutes:
        return f"{minutes}m"
    return f"{secs}s"


def format_clock(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%H:%M")


def parse_day(text: str) -> date:
    """Accepts ``today``, ``yesterday``, ``-N`` (days ago) or ``YYYY-MM-DD``."""
    text = text.strip().lower()
    today = date.today()
    if text in ("", "today"):
        return today
    if text == "yesterday":
        return today - timedelta(days=1)
    if text.startswith("-") and text[1:].isdigit():
        return today - timedelta(days=int(text[1:]))
    return date.fromisoformat(text)
