"""What "where was I?" means for each type of media.

A position is a dict of field name to value. Numbers are kept as strings so that
chapter 10.5 stays exactly 10.5. A movie's ``time`` is stored as whole seconds.
"""

import re
from enum import StrEnum

from media_memory.errors import MediaMemoryError

Position = dict[str, str]


class MediaType(StrEnum):
    TV = "tv"
    ANIME = "anime"
    MOVIE = "movie"
    MANGA = "manga"
    COMIC = "comic"
    BOOK = "book"

    @property
    def label(self) -> str:
        return "TV" if self is MediaType.TV else self.value.capitalize()


class Status(StrEnum):
    PLANNED = "planned"
    ACTIVE = "active"
    PAUSED = "paused"
    DONE = "done"
    DROPPED = "dropped"


# Fields in display order.
FIELDS: dict[MediaType, tuple[str, ...]] = {
    MediaType.TV: ("season", "episode"),
    MediaType.ANIME: ("season", "episode"),
    MediaType.MOVIE: ("time",),
    MediaType.MANGA: ("volume", "chapter"),
    MediaType.COMIC: ("volume", "issue"),
    MediaType.BOOK: ("chapter", "page"),
}

# The field `mm next` moves forward.
MAIN_FIELD = {
    MediaType.TV: "episode",
    MediaType.ANIME: "episode",
    MediaType.MANGA: "chapter",
    MediaType.COMIC: "issue",
    MediaType.BOOK: "chapter",
}

# Moving to a different value of the key makes the old value of the other field wrong.
RESETS = {"season": "episode", "chapter": "page"}


def parse_number(text: str, field: str) -> str:
    if not re.fullmatch(r"[0-9]+(\.[0-9]+)?", text):
        raise MediaMemoryError(f"{field.capitalize()} must be a number, not '{text}'.")
    whole, _, fraction = text.partition(".")
    whole, fraction = whole.lstrip("0") or "0", fraction.rstrip("0")
    return f"{whole}.{fraction}" if fraction else whole


def parse_time(text: str) -> str:
    """Parse H:MM:SS or H:MM into seconds."""
    match = re.fullmatch(r"([0-9]+):([0-5][0-9])(?::([0-5][0-9]))?", text)
    if not match:
        raise MediaMemoryError(f"Time must look like 1:12 or 1:12:30 (hours first), not '{text}'.")
    hours, minutes, seconds = (int(part or 0) for part in match.groups())
    return str(hours * 3600 + minutes * 60 + seconds)


def format_time(seconds: str) -> str:
    minutes, secs = divmod(int(seconds), 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}"


def _with_defaults(media_type: MediaType, position: Position) -> Position:
    """TV always has a season; anime is often numbered straight through."""
    if media_type is MediaType.TV and "episode" in position:
        return {"season": "1", **position}
    return position


def move_to(media_type: MediaType, current: Position, changes: dict[str, str | None]) -> Position:
    """Apply user-supplied field values to a position."""
    given = {field: text for field, text in changes.items() if text is not None}
    allowed = FIELDS[media_type]
    for field in given:
        if field not in allowed:
            options = " or ".join(f"--{name}" for name in allowed)
            raise MediaMemoryError(f"{media_type.label} entries use {options}, not --{field}.")

    result = dict(current)
    for field, text in given.items():
        value = parse_time(text) if field == "time" else parse_number(text, field)
        if field in RESETS and value != current.get(field):
            result.pop(RESETS[field], None)
        result[field] = value
    # A reset must not discard a value given in the same command, whatever the order.
    for field, text in given.items():
        if field != "time":
            result[field] = parse_number(text, field)
    return _with_defaults(media_type, result)


def advance(
    media_type: MediaType, current: Position, count: int = 1, group: str | None = None
) -> Position:
    """Move forward by count, in the main field or in ``group`` (season or volume)."""
    if media_type is MediaType.MOVIE:
        raise MediaMemoryError(
            "Movies have no next part. Use 'mm at TITLE --time 1:12:30' or 'mm done TITLE'."
        )
    if group and group not in FIELDS[media_type]:
        raise MediaMemoryError(f"{media_type.label} entries have no {group}.")

    field = group or MAIN_FIELD[media_type]
    if not group and field not in current:
        if "volume" in current:
            field = "volume"  # tracked by volume only
        elif "page" in current:
            raise MediaMemoryError(
                "This book is tracked by page only. Use 'mm at TITLE --page NUMBER'."
            )

    start = current.get(field, "0")
    if field == "season" and "season" not in current and "episode" in current:
        start = "1"  # episodes without a season are the first season
    # From chapter 10.5 the next one is 11.
    value = str(int(start.split(".")[0]) + count)

    result = {**current, field: value}
    result.pop(RESETS.get(field, ""), None)
    if field == "season":
        result["episode"] = "1"
    return _with_defaults(media_type, result)


def describe(media_type: MediaType, position: Position, status: Status) -> str:
    if media_type is MediaType.MOVIE:
        if status is Status.DONE:
            return "Watched"
        return f"Stopped at {format_time(position['time'])}" if position else "Not started"
    parts = [f"{f.capitalize()} {position[f]}" for f in FIELDS[media_type] if f in position]
    return ", ".join(parts) or ("Finished" if status is Status.DONE else "Not started")
