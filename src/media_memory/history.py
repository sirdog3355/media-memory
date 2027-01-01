"""A log of recent changes, so that a value changed by accident can be looked up.

The store compares everything the user can see before and after each command that writes,
so the log covers every kind of change without each of them having to describe itself.
"""

import os
from dataclasses import dataclass
from datetime import datetime, timedelta

from media_memory import dates
from media_memory.errors import MediaMemoryError
from media_memory.position import MediaType

DAYS = 7

# Fields that hold a timestamp. The others hold text that is ready to show.
TIMESTAMPS = ("Date", "Written")


@dataclass(frozen=True)
class Value:
    """What to show for a field, and the key that tells whether it really changed.

    They differ where the text can change by itself: renaming a title, for example,
    changes the list of titles in its groups but not the groups.
    """

    key: object
    shown: str | None


@dataclass(frozen=True)
class Item:
    """A title, note or group as it is at one moment."""

    name: str  # The title, the title a note is about, or the group's name.
    media_id: int | None
    type: MediaType | None
    fields: dict[str, Value]


# Keyed by kind ('title', 'note' or 'group') and id.
Snapshot = dict[tuple[str, int], Item]


@dataclass(frozen=True)
class Change:
    changed_at: str
    action: str  # 'added', 'changed' or 'deleted'
    kind: str
    item_id: int
    media_id: int | None
    name: str
    type: MediaType | None
    fields: dict[str, tuple[str | None, str | None]]  # Before and after.

    @property
    def label(self) -> str:
        if self.kind == "note":
            return f"Note #{self.item_id} on {self.name}"
        if self.kind == "group":
            return f"Group {self.name}"
        return f"{self.name} ({self.type.label})"


def enabled() -> bool:
    """Whether to log changes."""
    choice = os.environ.get("MEDIA_MEMORY_HISTORY") or "on"
    if choice not in ("on", "off"):
        raise MediaMemoryError(f"MEDIA_MEMORY_HISTORY is '{choice}'. Use on or off.")
    return choice == "on"


def oldest_kept(now: str) -> str:
    """The time from which changes are kept."""
    return (datetime.fromisoformat(now) - timedelta(days=DAYS)).isoformat(timespec="seconds")


def text(shown: str | None) -> Value:
    return Value(shown, shown)


def day(timestamp: str | None) -> Value:
    """A timestamp of which the user only sees the day."""
    return Value(timestamp and datetime.fromisoformat(timestamp).astimezone().date(), timestamp)


def compare(before: Snapshot, after: Snapshot, now: str) -> list[Change]:
    """What changed between two snapshots."""
    changes = []
    nothing = Value(None, None)
    for kind, item_id in dict.fromkeys([*before, *after]):
        old, new = before.get((kind, item_id)), after.get((kind, item_id))
        old_fields, new_fields = old.fields if old else {}, new.fields if new else {}
        fields = {}
        for field in dict.fromkeys([*old_fields, *new_fields]):
            was, is_now = old_fields.get(field, nothing), new_fields.get(field, nothing)
            if was.key != is_now.key and (was.shown, is_now.shown) != (None, None):
                fields[field] = (was.shown, is_now.shown)
        if fields:
            item = old or new
            action = "added" if old is None else "deleted" if new is None else "changed"
            changes.append(
                Change(now, action, kind, item_id, item.media_id, item.name, item.type, fields)
            )
    return changes


def describe(change: Change) -> list[str]:
    """The lines to show below a change's heading, such as ``Status: Active -> Done``."""
    lines = []
    for field, values in change.fields.items():
        before, after = (_show(field, value) for value in values)
        if change.action != "changed":
            lines.append(f"{field}: {after if change.action == 'added' else before}")
        elif "\n" in before + after or len(before + after) > 80:
            lines += [f"{field} before: {before}", f"{field} after: {after}"]
        else:
            lines.append(f"{field}: {before} -> {after}")
    return lines


def _show(field: str, value: str | None) -> str:
    if value is None:
        return "none"
    return dates.describe(value) if field in TIMESTAMPS else value
