"""Timestamps are stored in UTC and shown as local calendar dates."""

import os
import re
from calendar import monthrange
from datetime import UTC, date, datetime, time, timedelta

from media_memory.errors import MediaMemoryError

MONTHS = (
    "January February March April May June July August September October November December"
).split()


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def parse(text: str | None) -> str | None:
    """Turn a day the user typed into a timestamp, or None if they typed 'none'.

    Without any text it is the current time.
    """
    if text is None:
        return now()
    wanted = " ".join(text.lower().split())
    if wanted == "none":
        return None
    today = datetime.now().astimezone().date()
    days_ago = re.fullmatch(r"([0-9]+) days? ago", wanted)
    try:
        if wanted == "today":
            day = today
        elif wanted == "yesterday":
            day = today - timedelta(days=1)
        elif days_ago:
            day = today - timedelta(days=int(days_ago[1]))
        else:
            day = datetime.strptime(wanted, "%Y-%m-%d").date()
        if day > today:
            raise MediaMemoryError(f"{day} is in the future.")
        if day == today:
            return now()
        # Noon keeps the same calendar date if the time zone later shifts by a few hours.
        return datetime.combine(day, time(12)).astimezone(UTC).isoformat(timespec="seconds")
    except (ValueError, OverflowError) as error:
        raise MediaMemoryError(
            f"'{text}' is not a date. Use 2026-12-29, yesterday, '2 days ago' or none."
        ) from error


def precise() -> bool:
    """Whether the user asked for exact years, months and days in relative dates."""
    style = os.environ.get("MEDIA_MEMORY_DATES") or "short"
    if style not in ("short", "precise"):
        raise MediaMemoryError(f"MEDIA_MEMORY_DATES is '{style}'. Use short or precise.")
    return style == "precise"


def finishing_sets_today() -> bool:
    """Whether the user wants titles they finish or drop to get today's date."""
    choice = os.environ.get("MEDIA_MEMORY_FINISH_DATE") or "keep"
    if choice not in ("keep", "today"):
        raise MediaMemoryError(f"MEDIA_MEMORY_FINISH_DATE is '{choice}'. Use keep or today.")
    return choice == "today"


def ago(then: date, today: date, exact: bool = False) -> str:
    """Describe the time between two dates.

    Uses the largest whole unit, or every non-zero year, month and day if exact.
    """
    days = (today - then).days
    if days <= 0:
        return "today"
    if days == 1:
        return "yesterday"
    months = (today.year - then.year) * 12 + today.month - then.month
    if today.day < then.day:
        months -= 1
    if months < 1:
        return f"{days} days ago"
    if exact:
        # Count the leftover days from the last whole month, which may be a shorter one.
        year, month = divmod(then.year * 12 + then.month - 1 + months, 12)
        day = min(then.day, monthrange(year, month + 1)[1])
        left = (today - date(year, month + 1, day)).days
        parts = [(months // 12, "year"), (months % 12, "month"), (left, "day")]
    else:
        parts = [(months, "month") if months < 12 else (months // 12, "year")]
    shown = [f"{count} {unit}{'' if count == 1 else 's'}" for count, unit in parts if count]
    return f"{', '.join(shown)} ago"


def describe(timestamp: str | None, today: date | None = None, short: bool = False) -> str:
    """Format a stored timestamp, e.g. ``December 28, 2026 (3 days ago)``.

    ``short`` abbreviates the month, as in ``Dec 28, 2026 (3 days ago)``.
    """
    if timestamp is None:
        return "No date"
    then = datetime.fromisoformat(timestamp).astimezone().date()
    today = today or datetime.now().astimezone().date()
    month = MONTHS[then.month - 1]
    if short:
        month = month[:3]
    return f"{month} {then.day:02d}, {then.year} ({ago(then, today, precise())})"


def clock(timestamp: str) -> str:
    """The local time of day of a stored timestamp, e.g. ``14:32``."""
    return f"{datetime.fromisoformat(timestamp).astimezone():%H:%M}"
