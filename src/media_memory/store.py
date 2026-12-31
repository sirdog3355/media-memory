"""SQLite storage.

Every progress or status change is a row in ``events`` holding the full state after
the change. An entry's current state is its newest event, so undo removes that event.
Changing a date adds an event too. Event dates can be in the past, so "newest" always
means the highest id.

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
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from media_memory import dates
from media_memory.errors import MediaMemoryError
from media_memory.position import MediaType, Position, Status, describe

# The SQL statements of each step, in order. The first step goes from version 1 to 2, the
# next from 2 to 3, and so on. Never change a released step: some databases already had it.
UPGRADES: tuple[tuple[str, ...], ...] = ()

SCHEMA_VERSION = 1 + len(UPGRADES)

SCHEMA = """
CREATE TABLE media (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT NOT NULL UNIQUE,
    title TEXT NOT NULL,
    type TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
CREATE TABLE events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    uid TEXT NOT NULL UNIQUE,
    media_id INTEGER NOT NULL REFERENCES media(id) ON DELETE CASCADE,
    status TEXT NOT NULL,
    position TEXT NOT NULL,
    created_at TEXT NOT NULL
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
CREATE TABLE tombstones (
    uid TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    deleted_at TEXT NOT NULL
);
"""


@dataclass(frozen=True)
class Entry:
    id: int
    title: str
    type: MediaType
    status: Status
    position: Position
    last_interaction: str
    added: str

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

    # Entries

    def entries(self) -> list[Entry]:
        """All entries, most recent interaction first."""
        rows = self.db.execute(
            """
            SELECT m.id, m.title, m.type, m.created_at AS added,
                e.status, e.position, e.created_at
            FROM media m
            JOIN events e ON e.id = (SELECT MAX(id) FROM events WHERE media_id = m.id)
            ORDER BY e.created_at DESC, e.id DESC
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
            )
            for row in rows
        ]

    def get(self, media_id: int) -> Entry:
        return next(entry for entry in self.entries() if entry.id == media_id)

    def find(self, query: str) -> Entry:
        """Find the one entry a query means, or explain why there isn't one.

        Tries an exact title, then the start of a title, the start of a word, and any
        part of a title. 'book:dune' limits the match to one type.
        """
        entries = self.entries()
        wanted = normalize(query)
        prefix, colon, rest = wanted.partition(":")
        if colon and prefix in list(MediaType) and rest.strip():
            if not any(normalize(entry.title) == wanted for entry in entries):
                entries = [entry for entry in entries if entry.type == prefix]
                wanted = rest.strip()
        if not wanted:
            raise MediaMemoryError("Give a title to look for.")

        tests = (
            lambda title: title == wanted,
            lambda title: title.startswith(wanted),
            lambda title: f" {wanted}" in title,
            lambda title: wanted in title,
        )
        for test in tests:
            matches = [entry for entry in entries if test(normalize(entry.title))]
            if len(matches) == 1:
                return matches[0]
            if matches:
                options = "\n".join(f"  {entry.type}:{entry.title}" for entry in matches)
                raise MediaMemoryError(f"'{query}' matches more than one entry:\n{options}")
        raise MediaMemoryError(f"Nothing matches '{query}'. Use 'mm add' to add it.")

    def search(self, text: str) -> list[Entry]:
        """Entries with the text in their title or in one of their notes."""
        wanted = normalize(text)
        noted = {note.media_id for note in self.notes() if wanted in normalize(note.text)}
        return [e for e in self.entries() if wanted in normalize(e.title) or e.id in noted]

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
        when: str | None = None,
    ) -> Entry:
        title = self._check_title(title, media_type)
        now = dates.now()
        with self.db:
            media_id = self.db.execute(
                "INSERT INTO media (uid, title, type, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?)",
                (_uid(), title, media_type, now, now),
            ).lastrowid
            self._add_event(media_id, status, position, when or now)
        return self.get(media_id)

    def update(
        self, entry: Entry, status: Status, position: Position, when: str | None = None
    ) -> Entry:
        with self.db:
            self._add_event(entry.id, status, position, when or dates.now())
        return self.get(entry.id)

    def _add_event(self, media_id: int, status: Status, position: Position, now: str) -> None:
        self.db.execute(
            "INSERT INTO events (uid, media_id, status, position, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (_uid(), media_id, status, json.dumps(position), now),
        )

    def rename(self, entry: Entry, title: str) -> Entry:
        title = self._check_title(title, entry.type, ignore=entry.id)
        with self.db:
            self.db.execute(
                "UPDATE media SET title = ?, updated_at = ? WHERE id = ?",
                (title, dates.now(), entry.id),
            )
        return self.get(entry.id)

    def delete(self, entry: Entry) -> None:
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
        self._delete("events", events[0]["id"])
        return entry, self.get(entry.id)

    def _delete(self, table: str, row_id: int) -> None:
        with self.db:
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
        with self.db:
            note_id = self.db.execute(
                "INSERT INTO notes (uid, media_id, text, status, position, created_at, updated_at)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (_uid(), entry.id, text, entry.status, json.dumps(entry.position), now, now),
            ).lastrowid
        return self.note(note_id)

    def edit_note(self, note: Note, text: str) -> Note:
        text = self._check_note(text)
        with self.db:
            self.db.execute(
                "UPDATE notes SET text = ?, updated_at = ? WHERE id = ?",
                (text, dates.now(), note.id),
            )
        return self.note(note.id)

    def delete_note(self, note: Note) -> None:
        self._delete("notes", note.id)

    @staticmethod
    def _check_note(text: str) -> str:
        if not text.strip():
            raise MediaMemoryError("The note is empty, so nothing was saved.")
        return text.strip()
