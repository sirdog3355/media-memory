"""Optional facts about the work itself, such as who made it.

Metadata is a dict of field name to value that holds only the fields that are set. A
release date is stored as precisely as it is known: 1965, 1965-08 or 1965-08-01.
"""

import re
from datetime import date

from media_memory.dates import MONTHS
from media_memory.errors import MediaMemoryError
from media_memory.position import MediaType

Metadata = dict[str, str]

# Fields in display order.
FIELDS = ("creator", "released", "foreign_title", "isbn")

ISBN_TYPES = (MediaType.MANGA, MediaType.COMIC, MediaType.BOOK)


def change(media_type: MediaType, current: Metadata, changes: dict[str, str | None]) -> Metadata:
    """Apply changes, where None leaves a field alone and blank text clears it."""
    result = dict(current)
    for field, text in changes.items():
        if text is None:
            continue
        value = " ".join(text.split())
        if not value:
            result.pop(field, None)
            continue
        if field == "released":
            value = parse_released(value)
        elif field == "isbn":
            if media_type not in ISBN_TYPES:
                raise MediaMemoryError("Only books, manga and comics have an ISBN.")
            value = parse_isbn(value)
        result[field] = value
    return result


def parse_released(text: str) -> str:
    match = re.fullmatch(r"([0-9]{4})(?:-([0-9]{1,2})(?:-([0-9]{1,2}))?)?", text)
    try:
        if not match:
            raise ValueError
        year, month, day = match.groups()
        full = date(int(year), int(month or 1), int(day or 1)).isoformat()
    except ValueError as error:
        raise MediaMemoryError(
            f"'{text}' is not a release date. Use 1965-08-01, 1965-08 or 1965."
        ) from error
    return full if day else full[:7] if month else full[:4]


def parse_isbn(text: str) -> str:
    """Check an ISBN's length and check digit, and drop its hyphens and spaces."""
    isbn = re.sub(r"[\s-]", "", text).upper()
    if re.fullmatch(r"[0-9]{9}[0-9X]", isbn):
        digits = [10 if char == "X" else int(char) for char in isbn]
        valid = sum(digit * (10 - place) for place, digit in enumerate(digits)) % 11 == 0
    elif re.fullmatch(r"97[89][0-9]{10}", isbn):
        valid = (
            sum(int(char) * (3 if place % 2 else 1) for place, char in enumerate(isbn)) % 10 == 0
        )
    else:
        valid = False
    if not valid:
        raise MediaMemoryError(f"'{text}' is not a valid ISBN. Check it for a typo.")
    return isbn


def describe(metadata: Metadata) -> list[str]:
    """The lines to show, leaving out what is not set.

    For example ``By Frank Herbert · Released 1965 · Дюна``, then the ISBN.
    """
    parts = []
    if creator := metadata.get("creator"):
        parts.append(f"By {creator}")
    if released := metadata.get("released"):
        parts.append(f"Released {_describe_released(released)}")
    if foreign_title := metadata.get("foreign_title"):
        parts.append(foreign_title)
    lines = [" · ".join(parts)] if parts else []
    if isbn := metadata.get("isbn"):
        lines.append(f"ISBN {isbn}")
    return lines


def _describe_released(released: str) -> str:
    year, *rest = released.split("-")
    if not rest:
        return year
    month = MONTHS[int(rest[0]) - 1]
    return f"{month} {rest[1]}, {year}" if len(rest) == 2 else f"{month} {year}"
