"""Timestamps are stored in UTC and shown as local calendar dates."""

import re
from datetime import UTC, date, datetime, time, timedelta

from media_memory.errors import MediaMemoryError

MONTHS = (
    "January February March April May June July August September October November December"
).split()


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def parse(text: str) -> str:
    """Turn a day the user typed into a timestamp."""
    wanted = " ".join(text.lower().split())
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
            f"'{text}' is not a date. Use 2026-12-29, yesterday or '2 days ago'."
        ) from error


def ago(then: date, today: date) -> str:
    """Describe the time between two dates in whole days, months or years."""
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
    count, unit = (months, "month") if months < 12 else (months // 12, "year")
    return f"{count} {unit}{'' if count == 1 else 's'} ago"


def describe(timestamp: str, today: date | None = None, short: bool = False) -> str:
    """Format a stored timestamp, e.g. ``December 28, 2026 (3 days ago)``.

    ``short`` abbreviates the month, as in ``Dec 28, 2026 (3 days ago)``.
    """
    then = datetime.fromisoformat(timestamp).astimezone().date()
    today = today or datetime.now().astimezone().date()
    month = MONTHS[then.month - 1]
    if short:
        month = month[:3]
    return f"{month} {then.day:02d}, {then.year} ({ago(then, today)})"
