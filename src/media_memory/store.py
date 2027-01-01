"""SQLite storage.

Every progress or status change is a row in ``events`` holding the full state after
the change. An entry's current state is its newest event, so undo removes that event.
Changing a date adds an event too. Event dates can be in the past, or NULL if the user
gave no date, so "newest" always means the highest id.

The members of a group either all have a ``number``, which puts them in order, or none do.
Deleting an entry can leave gaps in the numbers, so only their order means anything.

``changes`` logs what each command changed, for a few days. It has no references to other
tables, so that it still covers what was deleted.

``settings`` only has the settings that the user changed.

Rows have random ``uid``s and removals leave a row in ``tombstones``. Nothing reads
these yet; they exist so that syncing between machines can be added later.

To change the schema, edit ``SCHEMA`` for new databases and append a step to ``UPGRADES``
for existing ones. Both must lead to the same tables.
"""

import itertools
import json
import os
import shutil
import sqlite3
import unicodedata
import uuid
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar

from media_memory import dates, history, settings
from media_memory.errors import MediaMemoryError
from media_memory.history import Change, Item, Snapshot, Value
from media_memory.metadata import Metadata
from media_memory.position import MediaType, Position, Status, describe
from media_memory.settings import Setting

# The SQL statements of each step, in order. The first step goes from version 1 to 2, the
# next from 2 to 3, and so on. Never change a released step: some databases already had it.
UPGRADES: tuple[tuple[str, ...], ...] = (
    (
        """
        CREATE TABLE entry_groups (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            uid TEXT NOT NULL UNIQUE,
            name TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """,
        """
        CREATE TABLE group_members (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            uid TEXT NOT NULL UNIQUE,
            group_id INTEGER NOT NULL REFERENCES entry_groups(id) ON DELETE CASCADE,
            media_id INTEGER NOT NULL REFERENCES media(id) ON DELETE CASCADE,
            number INTEGER,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            UNIQUE (group_id, media_id)
        )
        """,
        "CREATE INDEX group_members_media ON group_members(media_id)",
    ),
    ("ALTER TABLE media ADD COLUMN metadata TEXT NOT NULL DEFAULT '{}'",),
    # Allows events without a date. SQLite can only do that by replacing the table.
    (
        """
        CREATE TABLE new_events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            uid TEXT NOT NULL UNIQUE,
            media_id INTEGER NOT NULL REFERENCES media(id) ON DELETE CASCADE,
            status TEXT NOT NULL,
            position TEXT NOT NULL,
            created_at TEXT
        )
        """,
        "INSERT INTO new_events (id, uid, media_id, status, position, created_at)"
        " SELECT id, uid, media_id, status, position, created_at FROM events",
        "DROP TABLE events",
        "ALTER TABLE new_events RENAME TO events",
        "CREATE INDEX events_media ON events(media_id, id)",
    ),
    (
        """
        CREATE TABLE changes (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            changed_at TEXT NOT NULL,
            action TEXT NOT NULL,
            kind TEXT NOT NULL,
            item_id INTEGER NOT NULL,
            media_id INTEGER,
            name TEXT NOT NULL,
            type TEXT,
            fields TEXT NOT NULL
        )
        """,
    ),
    (
        """
        CREATE TABLE settings (
            name TEXT PRIMARY KEY,
            value TEXT NOT NULL
        )
        """,
    ),
)

SCHEMA_VERSION = 1 + len(UPGRADES)

T = TypeVar("T")

SCHEMA = """
CREATE TABLE media (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    type TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    metadata TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT NOT NULL UNIQUE,
    media_id INTEGER NOT NULL REFERENCES media(id) ON DELETE CASCADE,
    status TEXT NOT NULL,
    position TEXT NOT NULL,
    created_at TEXT
);
CREATE INDEX events_media ON events(media_id, id);
CREATE TABLE notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT NOT NULL UNIQUE,
    media_id INTEGER NOT NULL REFERENCES media(id) ON DELETE CASCADE,
    text TEXT NOT NULL,
    status TEXT NOT NULL,
    position TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE INDEX notes_media ON notes(media_id, id);
CREATE TABLE entry_groups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT NOT NULL UNIQUE,
    name TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE group_members (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT NOT NULL UNIQUE,
    group_id INTEGER NOT NULL REFERENCES entry_groups(id) ON DELETE CASCADE,
    media_id INTEGER NOT NULL REFERENCES media(id) ON DELETE CASCADE,
    number INTEGER,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (group_id, media_id)
);
CREATE INDEX group_members_media ON group_members(media_id);
CREATE TABLE tombstones (
    uid TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    deleted_at TEXT NOT NULL
);
CREATE TABLE changes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    changed_at TEXT NOT NULL,
    action TEXT NOT NULL,
    kind TEXT NOT NULL,
    item_id INTEGER NOT NULL,
    media_id INTEGER,
    name TEXT NOT NULL,
    type TEXT,
    fields TEXT NOT NULL
);
CREATE TABLE settings (
    name TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class Entry:
    id: int
    title: str
    type: MediaType
    status: Status
    position: Position
    last_interaction: str | None
    added: str
    metadata: Metadata

    @property
    def where(self) -> str:
        return describe(self.type, self.position, self.status)


@dataclass(frozen=True)
class Note:
    id: int
    media_id: int
    text: str
    where: str
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class EntryGroup:
    id: int
    name: str
    ordered: bool
    entries: list[Entry]


def default_path() -> Path:
    if override := os.environ.get("MEDIA_MEMORY_DB"):
        return Path(override).expanduser()
    data_home = os.environ.get("XDG_DATA_HOME") or "~/.local/share"
    return Path(data_home).expanduser() / "media-memory" / "media.db"


def normalize(text: str) -> str:
    """Fold case, accents and spacing so 'pokemon' finds 'Pokémon'."""
    decomposed = unicodedata.normalize("NFKD", text)
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return " ".join(plain.casefold().split())


def _split_type(wanted: str, names: list[str]) -> tuple[MediaType | None, str]:
    """Split 'book:dune' into its type and title, unless a title is exactly that."""
    prefix, colon, rest = wanted.partition(":")
    if colon and prefix in list(MediaType) and rest.strip():
        if not any(normalize(name) == wanted for name in names):
            return MediaType(prefix), rest.strip()
    return None, wanted


def _matches(wanted: str, items: list[T], name: Callable[[T], str]) -> list[T]:
    """The items whose name fits best.

    Tries the exact name, then its start, the start of a word, and any part of it.
    """
    tests = (
        lambda text: text == wanted,
        lambda text: text.startswith(wanted),
        lambda text: f" {wanted}" in text,
        lambda text: wanted in text,
    )
    for test in tests:
        if matches := [item for item in items if test(normalize(name(item)))]:
            return matches
    return []


def _uid() -> str:
    return str(uuid.uuid4())


def _new_backup_file(path: Path, version: int) -> Path:
    """Create an empty file such as ``media.db.v1.bak``, never replacing an earlier copy."""
    for number in itertools.count(1):
        suffix = f".v{version}.bak" if number == 1 else f".v{version}.{number}.bak"
        backup = path.with_name(path.name + suffix)
        try:
            backup.touch(mode=0o600, exist_ok=False)
        except FileExistsError:
            continue
        return backup


def _copy_database(source: Path, target: Path) -> None:
    shutil.copymode(source, target)
    with closing(sqlite3.connect(source)) as old, closing(sqlite3.connect(target)) as new:
        old.backup(new)


class Store:
    def __init__(self, path: Path):
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            self.db = sqlite3.connect(path)
            self.db.row_factory = sqlite3.Row
            version = self.db.execute("PRAGMA user_version").fetchone()[0]
        except (OSError, sqlite3.Error) as error:
            raise MediaMemoryError(f"Cannot open the database at {path}: {error}") from error
        if version > SCHEMA_VERSION:
            self.close()
            raise MediaMemoryError(
                f"The database at {path} was made by a newer version of Media Memory."
            )
        if version == 0:
            self.db.executescript(
                f"BEGIN; {SCHEMA} PRAGMA user_version = {SCHEMA_VERSION}; COMMIT;"
            )
        elif version < SCHEMA_VERSION:
            self._upgrade(path)
        self.db.execute("PRAGMA foreign_keys = ON")

    def _upgrade(self, path: Path) -> None:
        """Bring an older database up to date, leaving a copy of the old one next to it."""
        backup = None
        try:
            # Otherwise a step that replaces a table would delete the rows that refer to it.
            # This has no effect inside a transaction, so it has to come first.
            self.db.execute("PRAGMA foreign_keys = OFF")
            self.db.execute("BEGIN IMMEDIATE")
            # Another command may have done the upgrade while this one waited for the lock.
            version = self.db.execute("PRAGMA user_version").fetchone()[0]
            if version < SCHEMA_VERSION:
                backup = _new_backup_file(path, version)
                _copy_database(path, backup)
                for step in UPGRADES[version - 1 :]:
                    for statement in step:
                        self.db.execute(statement)
                if self.db.execute("PRAGMA foreign_key_check").fetchone():
                    raise sqlite3.IntegrityError("some rows lost the title they belong to")
                self.db.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
            self.db.commit()
        except (OSError, sqlite3.Error) as error:
            # Closing rolls back, so the database is as it was and needs no copy.
            self.close()
            if backup:
                backup.unlink(missing_ok=True)
            raise MediaMemoryError(
                f"Cannot upgrade the database at {path}, so it was left as it was: {error}"
            ) from error

    def close(self) -> None:
        self.db.close()

    # Settings

    def setting(self, setting: Setting) -> str:
        row = self.db.execute(
            "SELECT value FROM settings WHERE name = ?", (setting.name,)
        ).fetchone()
        return row["value"] if row else setting.default

    def change_setting(self, setting: Setting, value: str) -> None:
        value = setting.check(value)
        with self.db:
            self.db.execute(
                "INSERT INTO settings (name, value) VALUES (?, ?)"
                " ON CONFLICT (name) DO UPDATE SET value = excluded.value",
                (setting.name, value),
            )

    def reset_setting(self, setting: Setting) -> None:
        with self.db:
            self.db.execute("DELETE FROM settings WHERE name = ?", (setting.name,))

    # History

    @contextmanager
    def _write(self) -> Iterator[None]:
        """A transaction that also logs what it changed, unless the user turned that off."""
        with self.db:
            # Take the lock first, so that the log cannot include another command's changes.
            self.db.execute("BEGIN IMMEDIATE")
            before = self._snapshot() if self.setting(settings.HISTORY) == "on" else None
            yield
            now = dates.now()
            if before is not None:
                self.db.executemany(
                    "INSERT INTO changes"
                    " (changed_at, action, kind, item_id, media_id, name, type, fields)"
                    " VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    [
                        (
                            change.changed_at,
                            change.action,
                            change.kind,
                            change.item_id,
                            change.media_id,
                            change.name,
                            change.type,
                            json.dumps(change.fields),
                        )
                        for change in history.compare(before, self._snapshot(), now)
                    ],
                )
            self.db.execute("DELETE FROM changes WHERE changed_at < ?", (history.oldest_kept(now),))

    def _snapshot(self) -> Snapshot:
        """Everything the user can see and change."""
        items: Snapshot = {}
        entries = {entry.id: entry for entry in self.entries()}
        for entry in entries.values():
            fields = {
                "Title": history.text(entry.title),
                "Status": history.text(entry.status.capitalize()),
                "Progress": Value(entry.position, entry.where),
                "Date": history.day(entry.last_interaction),
                "Creator": history.text(entry.metadata.get("creator")),
                "Released": history.text(entry.metadata.get("released")),
                "Foreign title": history.text(entry.metadata.get("foreign_title")),
                "ISBN": history.text(entry.metadata.get("isbn")),
            }
            items["title", entry.id] = Item(entry.title, entry.id, entry.type, fields)
        for note in self.notes():
            entry = entries[note.media_id]
            fields = {
                "Text": history.text(note.text),
                "Progress": history.text(note.where),
                "Written": history.day(note.created_at),
            }
            items["note", note.id] = Item(entry.title, entry.id, entry.type, fields)
        for group in self.groups():
            ids = [entry.id for entry in group.entries]
            titles = [f"{entry.title} ({entry.type.label})" for entry in group.entries]
            if group.ordered:
                titles = [f"{number}. {title}" for number, title in enumerate(titles, 1)]
            fields = {
                "Name": history.text(group.name),
                # Without an order they go by title, so a rename can move them.
                "Titles": Value(
                    (group.ordered, ids if group.ordered else sorted(ids)),
                    ", ".join(titles) or None,
                ),
            }
            items["group", group.id] = Item(group.name, None, None, fields)
        return items

    def history(self, query: str | None = None) -> list[Change]:
        """Recent changes, oldest first.

        ``query`` limits them to the titles, with their notes, and groups it fits best. It
        can be a name from before a rename, or of something deleted.
        """
        rows = self.db.execute(
            "SELECT * FROM changes WHERE changed_at >= ? ORDER BY id",
            (history.oldest_kept(dates.now()),),
        )
        changes = [
            Change(
                row["changed_at"],
                row["action"],
                row["kind"],
                row["item_id"],
                row["media_id"],
                row["name"],
                MediaType(row["type"]) if row["type"] else None,
                {field: tuple(values) for field, values in json.loads(row["fields"]).items()},
            )
            for row in rows
        ]
        if query is None:
            return changes

        def owner(change: Change) -> tuple[str, int]:
            """A note belongs to its title."""
            if change.kind == "group":
                return "group", change.item_id
            return "title", change.media_id

        # The log has every name from before a rename. The current ones may not be in it.
        named = [(change.name, change.type, owner(change)) for change in changes]
        named += [(entry.title, entry.type, ("title", entry.id)) for entry in self.entries()]
        named += [(group.name, None, ("group", group.id)) for group in self.groups()]
        media_type, wanted = _split_type(normalize(query), [name for name, _, _ in named])
        if not wanted:
            raise MediaMemoryError("Give a title to look for.")
        named = [item for item in named if media_type in (None, item[1])]
        owners = {item[2] for item in _matches(wanted, named, lambda item: item[0])}
        return [change for change in changes if owner(change) in owners]

    # Entries

    def entries(self) -> list[Entry]:
        """All entries, most recent interaction first and those without a date last."""
        rows = self.db.execute(
            """
            SELECT m.id, m.title, m.type, m.created_at AS added, m.metadata,
                e.status, e.position, e.created_at
            FROM media m
            JOIN events e ON e.id = (SELECT MAX(id) FROM events WHERE media_id = m.id)
            ORDER BY e.created_at DESC NULLS LAST, e.id DESC
            """
        )
        return [
            Entry(
                row["id"],
                row["title"],
                MediaType(row["type"]),
                Status(row["status"]),
                json.loads(row["position"]),
                row["created_at"],
                row["added"],
                json.loads(row["metadata"]),
            )
            for row in rows
        ]

    def get(self, media_id: int) -> Entry:
        return next(entry for entry in self.entries() if entry.id == media_id)

    def find(self, query: str, group: EntryGroup | None = None) -> Entry:
        """Find the one entry a query means, or explain why there isn't one.

        'book:dune' limits the match to one type, and ``group`` to the entries in it.
        """
        entries = group.entries if group else self.entries()
        media_type, wanted = _split_type(normalize(query), [entry.title for entry in entries])
        entries = [entry for entry in entries if media_type in (None, entry.type)]
        if not wanted:
            raise MediaMemoryError("Give a title to look for.")

        matches = _matches(wanted, entries, lambda entry: entry.title)
        if len(matches) == 1:
            return matches[0]
        if matches:
            options = "\n".join(f"  {entry.type}:{entry.title}" for entry in matches)
            raise MediaMemoryError(f"'{query}' matches more than one entry:\n{options}")
        if group:
            raise MediaMemoryError(f"Nothing in {group.name} matches '{query}'.")
        raise MediaMemoryError(f"Nothing matches '{query}'. Use 'mm add' to add it.")

    def search(self, text: str) -> list[Entry]:
        """Entries with the text in their title, foreign title, creator or notes."""
        wanted = normalize(text)
        noted = {note.media_id for note in self.notes() if wanted in normalize(note.text)}

        def matches(entry: Entry) -> bool:
            texts = [
                entry.title,
                *(entry.metadata.get(f, "") for f in ("foreign_title", "creator")),
            ]
            return entry.id in noted or any(wanted in normalize(text) for text in texts)

        return [entry for entry in self.entries() if matches(entry)]

    def _check_title(self, title: str, media_type: MediaType, ignore: int | None = None) -> str:
        title = " ".join(title.split())
        if not title:
            raise MediaMemoryError("The title cannot be empty.")
        for entry in self.entries():
            same = normalize(entry.title) == normalize(title) and entry.type == media_type
            if same and entry.id != ignore:
                raise MediaMemoryError(f"{entry.title} ({media_type.label}) is already here.")
        return title

    def add(
        self,
        title: str,
        media_type: MediaType,
        status: Status,
        position: Position,
        when: str | None,
        metadata: Metadata | None = None,
    ) -> Entry:
        title = self._check_title(title, media_type)
        now = dates.now()
        with self._write():
            media_id = self.db.execute(
                "INSERT INTO media (uid, title, type, created_at, updated_at, metadata)"
                " VALUES (?, ?, ?, ?, ?, ?)",
                (_uid(), title, media_type, now, now, json.dumps(metadata or {})),
            ).lastrowid
            self._add_event(media_id, status, position, when)
        return self.get(media_id)

    def update(self, entry: Entry, status: Status, position: Position, when: str | None) -> Entry:
        with self._write():
            self._add_event(entry.id, status, position, when)
        return self.get(entry.id)

    def _add_event(
        self, media_id: int, status: Status, position: Position, when: str | None
    ) -> None:
        self.db.execute(
            "INSERT INTO events (uid, media_id, status, position, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (_uid(), media_id, status, json.dumps(position), when),
        )

    def rename(self, entry: Entry, title: str) -> Entry:
        title = self._check_title(title, entry.type, ignore=entry.id)
        with self._write():
            self.db.execute(
                "UPDATE media SET title = ?, updated_at = ? WHERE id = ?",
                (title, dates.now(), entry.id),
            )
        return self.get(entry.id)

    def set_metadata(self, entry: Entry, metadata: Metadata) -> Entry:
        with self._write():
            self.db.execute(
                "UPDATE media SET metadata = ?, updated_at = ? WHERE id = ?",
                (json.dumps(metadata), dates.now(), entry.id),
            )
        return self.get(entry.id)

    def delete(self, entry: Entry) -> None:
        with self._write():
            self._delete("media", entry.id)

    def undo(self, entry: Entry | None = None) -> tuple[Entry, Entry]:
        """Take back the newest change, of one entry or of all. Returns (before, after)."""
        if entry is None:
            newest = self.db.execute(
                "SELECT media_id FROM events ORDER BY id DESC LIMIT 1"
            ).fetchone()
            if newest is None:
                raise MediaMemoryError("There is nothing to undo.")
            entry = self.get(newest["media_id"])
        events = self.db.execute(
            "SELECT id FROM events WHERE media_id = ? ORDER BY id DESC LIMIT 2", (entry.id,)
        ).fetchall()
        if len(events) < 2:
            raise MediaMemoryError(
                f"{entry.title} has no changes to undo. Use 'mm delete' to remove it."
            )
        with self._write():
            self._delete("events", events[0]["id"])
        return entry, self.get(entry.id)

    def _delete(self, table: str, row_id: int) -> None:
        self.db.execute(
            f"INSERT INTO tombstones SELECT uid, ?, ? FROM {table} WHERE id = ?",
            (table, dates.now(), row_id),
        )
        self.db.execute(f"DELETE FROM {table} WHERE id = ?", (row_id,))

    # Notes

    def notes(self, entry: Entry | None = None) -> list[Note]:
        """Notes in the order they were written."""
        rows = self.db.execute(
            "SELECT n.*, m.type FROM notes n JOIN media m ON m.id = n.media_id"
            " WHERE ?1 IS NULL OR n.media_id = ?1 ORDER BY n.id",
            (entry.id if entry else None,),
        )
        return [
            Note(
                row["id"],
                row["media_id"],
                row["text"],
                describe(
                    MediaType(row["type"]), json.loads(row["position"]), Status(row["status"])
                ),
                row["created_at"],
                row["updated_at"],
            )
            for row in rows
        ]

    def note(self, note_id: int) -> Note:
        for note in self.notes():
            if note.id == note_id:
                return note
        raise MediaMemoryError(f"There is no note #{note_id}.")

    def add_note(self, entry: Entry, text: str) -> Note:
        text, now = self._check_note(text), dates.now()
        with self._write():
            note_id = self.db.execute(
                "INSERT INTO notes (uid, media_id, text, status, position, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (_uid(), entry.id, text, entry.status, json.dumps(entry.position), now, now),
            ).lastrowid
        return self.note(note_id)

    def edit_note(self, note: Note, text: str) -> Note:
        text = self._check_note(text)
        with self._write():
            self.db.execute(
                "UPDATE notes SET text = ?, updated_at = ? WHERE id = ?",
                (text, dates.now(), note.id),
            )
        return self.note(note.id)

    def delete_note(self, note: Note) -> None:
        with self._write():
            self._delete("notes", note.id)

    @staticmethod
    def _check_note(text: str) -> str:
        if not text.strip():
            raise MediaMemoryError("The note is empty, so nothing was saved.")
        return text.strip()

    # Groups

    def groups(self, entry: Entry | None = None) -> list[EntryGroup]:
        """Groups by name, or only those an entry is in. Without an order, entries go by title."""
        entries = {item.id: item for item in self.entries()}
        members: dict[int, list[sqlite3.Row]] = {}
        for row in self.db.execute("SELECT * FROM group_members ORDER BY number, id"):
            members.setdefault(row["group_id"], []).append(row)
        groups = []
        for row in self.db.execute("SELECT id, name FROM entry_groups"):
            rows = members.get(row["id"], [])
            ordered = any(member["number"] is not None for member in rows)
            inside = [entries[member["media_id"]] for member in rows]
            if not ordered:
                inside.sort(key=lambda item: (normalize(item.title), item.type))
            if entry is None or any(item.id == entry.id for item in inside):
                groups.append(EntryGroup(row["id"], row["name"], ordered, inside))
        return sorted(groups, key=lambda group: normalize(group.name))

    def _group(self, group_id: int) -> EntryGroup:
        return next(group for group in self.groups() if group.id == group_id)

    def find_group(self, query: str) -> EntryGroup:
        """Find the one group a query means, by any part of its name."""
        wanted = normalize(query)
        if not wanted:
            raise MediaMemoryError("Give a group to look for.")
        matches = _matches(wanted, self.groups(), lambda group: group.name)
        if len(matches) == 1:
            return matches[0]
        if matches:
            options = "\n".join(f"  {group.name}" for group in matches)
            raise MediaMemoryError(f"'{query}' matches more than one group:\n{options}")
        raise MediaMemoryError(f"No group matches '{query}'. Use 'mm group create' to make it.")

    def _check_group_name(self, name: str, ignore: int | None = None) -> str:
        name = " ".join(name.split())
        if not name:
            raise MediaMemoryError("The group's name cannot be empty.")
        for group in self.groups():
            if normalize(group.name) == normalize(name) and group.id != ignore:
                raise MediaMemoryError(f"There is already a group called {group.name}.")
        return name

    def create_group(self, name: str, entries: list[Entry]) -> EntryGroup:
        name, now = self._check_group_name(name), dates.now()
        with self._write():
            group_id = self.db.execute(
                "INSERT INTO entry_groups (uid, name, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (_uid(), name, now, now),
            ).lastrowid
            self._add_members(group_id, entries)
        return self._group(group_id)

    def add_to_group(self, group: EntryGroup, entries: list[Entry]) -> EntryGroup:
        """Add entries, at the end if the group has an order."""
        inside = {entry.id for entry in group.entries}
        for entry in entries:
            if entry.id in inside:
                raise MediaMemoryError(f"{entry.title} is already in {group.name}.")
        with self._write():
            self._add_members(group.id, entries)
            if group.ordered:
                self._number_members(group.id, [*group.entries, *entries])
        return self._group(group.id)

    def _add_members(self, group_id: int, entries: list[Entry]) -> None:
        now = dates.now()
        self.db.executemany(
            "INSERT INTO group_members (uid, group_id, media_id, created_at, updated_at)"
            " VALUES (?, ?, ?, ?, ?)",
            [(_uid(), group_id, entry.id, now, now) for entry in entries],
        )

    def _number_members(self, group_id: int, entries: list[Entry]) -> None:
        now = dates.now()
        self.db.executemany(
            "UPDATE group_members SET number = ?, updated_at = ?"
            " WHERE group_id = ? AND media_id = ?",
            [(number, now, group_id, entry.id) for number, entry in enumerate(entries, 1)],
        )

    def order_group(self, group: EntryGroup, first: list[Entry]) -> EntryGroup:
        """Put these entries first, in this order. The others follow in the order they had."""
        chosen = {entry.id for entry in first}
        rest = [entry for entry in group.entries if entry.id not in chosen]
        with self._write():
            self._number_members(group.id, [*first, *rest])
        return self._group(group.id)

    def clear_group_order(self, group: EntryGroup) -> EntryGroup:
        with self._write():
            self.db.execute(
                "UPDATE group_members SET number = NULL, updated_at = ? WHERE group_id = ?",
                (dates.now(), group.id),
            )
        return self._group(group.id)

    def remove_from_group(self, group: EntryGroup, entries: list[Entry]) -> EntryGroup:
        with self._write():
            for entry in entries:
                member = self.db.execute(
                    "SELECT id FROM group_members WHERE group_id = ? AND media_id = ?",
                    (group.id, entry.id),
                ).fetchone()
                self._delete("group_members", member["id"])
        return self._group(group.id)

    def rename_group(self, group: EntryGroup, name: str) -> EntryGroup:
        name = self._check_group_name(name, ignore=group.id)
        with self._write():
            self.db.execute(
                "UPDATE entry_groups SET name = ?, updated_at = ? WHERE id = ?",
                (name, dates.now(), group.id),
            )
        return self._group(group.id)

    def delete_group(self, group: EntryGroup) -> None:
        """Delete a group but not the entries in it."""
        with self._write():
            self._delete("entry_groups", group.id)
