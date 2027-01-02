"""The `mm` command."""

import csv
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
from enum import StrEnum
from pathlib import Path
from typing import Annotated

import typer
from rich import box
from rich.console import Console
from rich.table import Table
from rich.text import Text
from typer.core import TyperGroup

from media_memory import __version__, dates, metadata, settings
from media_memory import history as changelog
from media_memory.errors import MediaMemoryError
from media_memory.position import MediaType, Position, Status, advance, move_to
from media_memory.store import Entry, EntryGroup, Note, Store, default_path, normalize


class Group(TyperGroup):
    """Shows expected problems as one plain message instead of a traceback."""

    def invoke(self, ctx):
        try:
            return super().invoke(ctx)
        except MediaMemoryError as error:
            typer.echo(str(error), err=True)
            raise typer.Exit(1) from error


app = typer.Typer(
    cls=Group,
    help="Remember where you were in your shows, movies, manga, comics and books.",
    epilog="Run 'mm' on its own to see what you are in the middle of.",
    context_settings={"help_option_names": ["-h", "--help"]},
)
note_app = typer.Typer(help="Write, read, edit and delete notes.", no_args_is_help=True)
app.add_typer(note_app, name="note")
group_app = typer.Typer(
    help="Group titles of any type, such as the books in a series.", no_args_is_help=True
)
app.add_typer(group_app, name="group")

Title = Annotated[
    str, typer.Argument(help="Any part of the title. 'book:dune' looks at books only.")
]
Season = Annotated[str | None, typer.Option("--season", "-s", help="TV and anime.")]
Episode = Annotated[str | None, typer.Option("--episode", "-e", help="TV and anime.")]
Volume = Annotated[str | None, typer.Option("--volume", "-v", help="Manga and comics.")]
Chapter = Annotated[str | None, typer.Option("--chapter", "-c", help="Manga and books.")]
Issue = Annotated[str | None, typer.Option("--issue", "-i", help="Comics.")]
Page = Annotated[str | None, typer.Option("--page", "-p", help="Books.")]
Time = Annotated[str | None, typer.Option("--time", help="Movies, as 1:12 or 1:12:30.")]
Creator = Annotated[
    str | None, typer.Option("--creator", help="Who made it, such as the author or director.")
]
Released = Annotated[
    str | None,
    typer.Option("--released", help="When it came out, as 1965-08-01, 1965-08 or 1965."),
]
ForeignTitle = Annotated[
    str | None, typer.Option("--foreign-title", help="Its title in another language.")
]
Isbn = Annotated[str | None, typer.Option("--isbn", help="Books, manga and comics.")]
Day = "Such as 2026-12-29, yesterday, '2 days ago', or none for no date."
Yes = Annotated[bool, typer.Option("--yes", "-y", help="Do not ask first.")]


# Output


def console() -> Console:
    return Console(highlight=False)


def new_table() -> Table:
    # A line under the headings. Rich uses plain dashes where the terminal is not UTF-8.
    return Table(
        box=box.SIMPLE_HEAD,
        show_edge=False,
        padding=(0, 1, 0, 0),
        pad_edge=False,
        header_style="bold",
    )


def print_table(entries: list[Entry], numbered: bool = False) -> None:
    table = new_table()
    if numbered:
        table.add_column("#", no_wrap=True, justify="right")
    for heading in ("Type", "Title", "Where", "Status", "Last interaction"):
        # In a narrow terminal only titles and positions wrap, without losing any letters.
        wraps = heading in ("Title", "Where")
        table.add_column(heading, no_wrap=not wraps, overflow="fold" if wraps else "ellipsis")
    for number, entry in enumerate(entries, 1):
        # Text, not str, so that brackets in a title are not read as styling.
        table.add_row(
            *([str(number)] if numbered else []),
            Text(entry.type.label),
            Text(entry.title, style="bold"),
            Text(entry.where),
            Text(entry.status.capitalize()),
            Text(dates.describe(entry.last_interaction, short=True), style="dim"),
        )
    console().print(table)


def print_line(entry: Entry) -> None:
    console().print(Text.assemble((entry.title, "bold"), " · ", entry.where))


def print_note(note: Note) -> None:
    edited = " · edited" if note.updated_at != note.created_at else ""
    heading = f"{dates.describe(note.created_at)} · {note.where}{edited}"
    console().print(Text.assemble((f"#{note.id}", "bold"), "  ", (heading, "dim")))
    console().print(Text(note.text))


def print_change(change: changelog.Change) -> None:
    heading = f"{change.action} {dates.describe(change.changed_at)} at "
    heading += dates.clock(change.changed_at)
    console().print(Text.assemble((change.label, "bold"), "  ", (heading, "dim")))
    for line in changelog.describe(change):
        console().print(Text(line))


def print_group(group: EntryGroup) -> None:
    console().print(Text.assemble((group.name, "bold"), " · ", count_titles(group)))
    if group.entries:
        print_table(group.entries, numbered=group.ordered)


def count_titles(group: EntryGroup) -> str:
    count = len(group.entries)
    return f"{count} title{'' if count == 1 else 's'}"


def number_in(group: EntryGroup, entry: Entry) -> int | None:
    """The entry's place in the group, counting from 1, if the group has an order."""
    if not group.ordered:
        return None
    return [item.id for item in group.entries].index(entry.id) + 1


def print_entry(entry: Entry, notes: list[Note], groups: list[EntryGroup]) -> None:
    out = console()
    details = f" · {entry.type.label} · {entry.status.capitalize()}"
    out.print(Text.assemble((entry.title, "bold"), details))
    # A finished movie is only ever "Watched", which the status above already says.
    has_position = bool(entry.position) and entry.type is not MediaType.MOVIE
    if entry.status is not Status.DONE or has_position:
        out.print(Text(entry.where))
    when = entry.last_interaction
    out.print(Text(f"Last interaction on {dates.describe(when)}" if when else "No date"))
    for line in metadata.describe(entry.metadata):
        out.print(Text(line))
    for group in groups:
        number = number_in(group, entry)
        place = f"Number {number} of {len(group.entries)} in " if number else "In "
        out.print(Text(f"{place}{group.name}"))
    if notes:
        out.print("\n[bold]Notes[/bold]")
        for note in notes:
            print_note(note)


def editor_environment() -> dict[str, str]:
    """The user's environment, without what the packaged app adds for its own libraries."""
    env = dict(os.environ)
    if getattr(sys, "frozen", False):
        # PyInstaller saves the user's own value, if any, under this name.
        original = env.pop("LD_LIBRARY_PATH_ORIG", None)
        env.pop("LD_LIBRARY_PATH", None)
        if original is not None:
            env["LD_LIBRARY_PATH"] = original
    return env


def edit_text(text: str = "") -> str:
    """Open the user's editor and return what they saved."""
    editor = os.environ.get("VISUAL") or os.environ.get("EDITOR")
    if not editor:
        editor = next((name for name in ("nano", "vi") if shutil.which(name)), None)
    if not editor:
        raise MediaMemoryError("No editor found. Set EDITOR, or put the text in the command.")
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "note.md"
        path.write_text(text, encoding="utf-8")
        try:
            subprocess.run([*shlex.split(editor), str(path)], check=True, env=editor_environment())
        except (OSError, subprocess.CalledProcessError) as error:
            raise MediaMemoryError(f"The editor failed, so nothing was saved: {error}") from error
        return path.read_text(encoding="utf-8")


# Entries


def show_version(value: bool) -> None:
    if value:
        typer.echo(f"mm {__version__}")
        raise typer.Exit()


@app.callback(invoke_without_command=True)
def main(
    ctx: typer.Context,
    version: Annotated[
        bool,
        typer.Option("--version", callback=show_version, is_eager=True, help="Show the version."),
    ] = False,
) -> None:
    for warning in settings.old_variable_warnings():
        typer.echo(warning, err=True)
    ctx.obj = store = Store(default_path())
    ctx.call_on_close(store.close)
    dates.precise = store.setting(settings.DATES) == "precise"
    if ctx.invoked_subcommand is None:
        entries = store.entries()
        active = [entry for entry in entries if entry.status is Status.ACTIVE]
        if active:
            print_table(active)
        elif entries:
            typer.echo("Nothing in progress. Use 'mm list' to see everything.")
        else:
            typer.echo('Nothing here yet. Try: mm add "Severance" --type tv')


@app.command()
def add(
    ctx: typer.Context,
    title: Annotated[str, typer.Argument(help="The full title.")],
    media_type: Annotated[MediaType, typer.Option("--type", "-t")],
    status: Annotated[
        Status | None,
        typer.Option(help="Defaults to active if you give a position, otherwise planned."),
    ] = None,
    season: Season = None,
    episode: Episode = None,
    volume: Volume = None,
    chapter: Chapter = None,
    issue: Issue = None,
    page: Page = None,
    time: Time = None,
    day: Annotated[
        str | None, typer.Option("--date", help=f"The day of your last interaction. {Day}")
    ] = None,
    creator: Creator = None,
    released: Released = None,
    foreign_title: ForeignTitle = None,
    isbn: Isbn = None,
) -> None:
    """Add a title, and where you are in it if you have started."""
    position = move_to(media_type, {}, fields(season, episode, volume, chapter, issue, page, time))
    status = status or (Status.ACTIVE if position else Status.PLANNED)
    details = metadata.change(
        media_type, {}, metadata_fields(creator, released, foreign_title, isbn)
    )
    entry = ctx.obj.add(title, media_type, status, position, dates.parse(day), details)
    parts = [entry.where]
    if day is not None:
        parts.append(dates.describe(entry.last_interaction))
    console().print(Text.assemble((entry.title, "bold"), " · ", " · ".join(parts)))


@app.command("next")
def next_(
    ctx: typer.Context,
    title: Title,
    count: Annotated[int, typer.Argument(min=1, help="How many to move forward.")] = 1,
    season: Annotated[bool, typer.Option("--season", "-s", help="Start the next season.")] = False,
    volume: Annotated[bool, typer.Option("--volume", "-v", help="Go to the next volume.")] = False,
) -> None:
    """Move to the next episode, chapter or issue."""
    if season and volume:
        raise MediaMemoryError("Use --season or --volume, not both.")
    entry = ctx.obj.find(title)
    group = "season" if season else "volume" if volume else None
    position = advance(entry.type, entry.position, count, group)
    print_line(ctx.obj.update(entry, Status.ACTIVE, position, dates.now()))


@app.command()
def at(
    ctx: typer.Context,
    title: Title,
    season: Season = None,
    episode: Episode = None,
    volume: Volume = None,
    chapter: Chapter = None,
    issue: Issue = None,
    page: Page = None,
    time: Time = None,
    clear: Annotated[bool, typer.Option("--clear", help="Go back to not started.")] = False,
) -> None:
    """Set exactly where you are."""
    entry = ctx.obj.find(title)
    changes = fields(season, episode, volume, chapter, issue, page, time)
    if clear == any(value is not None for value in changes.values()):
        raise MediaMemoryError(
            "Say where you are, such as 'mm at severance -s 2 -e 5', or use only --clear."
        )
    position = {} if clear else move_to(entry.type, entry.position, changes)
    new_status = Status.PLANNED if clear else Status.ACTIVE
    when = entry.last_interaction if position == entry.position else dates.now()
    print_line(ctx.obj.update(entry, new_status, position, when))


def fields(season, episode, volume, chapter, issue, page, time) -> dict[str, str | None]:
    return {
        "season": season,
        "episode": episode,
        "volume": volume,
        "chapter": chapter,
        "issue": issue,
        "page": page,
        "time": time,
    }


def metadata_fields(creator, released, foreign_title, isbn) -> dict[str, str | None]:
    return {
        "creator": creator,
        "released": released,
        "foreign_title": foreign_title,
        "isbn": isbn,
    }


@app.command()
def meta(
    ctx: typer.Context,
    title: Title,
    creator: Creator = None,
    released: Released = None,
    foreign_title: ForeignTitle = None,
    isbn: Isbn = None,
    clear: Annotated[bool, typer.Option("--clear", help="Clear all of it.")] = False,
) -> None:
    """Show or change who made a title, when it came out and so on.

    Give an option empty text to clear only that one, such as --creator "".
    """
    entry = ctx.obj.find(title)
    changes = metadata_fields(creator, released, foreign_title, isbn)
    changing = any(value is not None for value in changes.values())
    if clear and changing:
        raise MediaMemoryError("Use --clear on its own. It clears all the metadata.")
    if clear:
        entry = ctx.obj.set_metadata(entry, {})
    elif changing:
        details = metadata.change(entry.type, entry.metadata, changes)
        entry = ctx.obj.set_metadata(entry, details)
    out = console()
    out.print(Text(entry.title, style="bold"))
    for line in metadata.describe(entry.metadata) or ["No metadata."]:
        out.print(Text(line))


@app.command()
def status(ctx: typer.Context, title: Title, new_status: Annotated[Status, typer.Argument()]):
    """Mark a title as planned, active, paused, done or dropped."""
    set_status(ctx.obj, title, new_status)


@app.command()
def done(
    ctx: typer.Context,
    title: Title,
    on: Annotated[str | None, typer.Option("--on", help=f"The day you finished. {Day}")] = None,
) -> None:
    """Mark a title as finished.

    Its date stays the same unless you use --on or run 'mm config finish-date today'.
    """
    set_status(ctx.obj, title, Status.DONE, on)


def set_status(store: Store, title: str, new_status: Status, day: str | None = None) -> None:
    entry = store.find(title)
    # A finished movie should not come back later as "Stopped at 1:12:30".
    finished_movie = entry.type is MediaType.MOVIE and new_status is Status.DONE
    position: Position = {} if finished_movie else entry.position
    # Setting the status it already has is not finishing it again.
    finished = new_status in (Status.DONE, Status.DROPPED) and new_status is not entry.status
    if day is not None:
        when = dates.parse(day)
    elif finished and store.setting(settings.FINISH_DATE) == "today":
        when = dates.now()
    else:
        when = entry.last_interaction
    entry = store.update(entry, new_status, position, when)
    parts = [entry.status.capitalize()]
    if day is not None:
        parts.append(dates.describe(entry.last_interaction))
    console().print(Text.assemble((entry.title, "bold"), " · ", " · ".join(parts)))


@app.command()
def date(
    ctx: typer.Context,
    title: Title,
    day: Annotated[str | None, typer.Argument(help=Day)] = None,
    clear: Annotated[bool, typer.Option("--clear", help="Remove the date, like none.")] = False,
) -> None:
    """Change the date of your last interaction, such as the day you finished."""
    if clear == (day is not None):
        raise MediaMemoryError("Give a day, such as yesterday, or use --clear to remove the date.")
    entry = ctx.obj.find(title)
    entry = ctx.obj.update(entry, entry.status, entry.position, None if clear else dates.parse(day))
    when = dates.describe(entry.last_interaction)
    console().print(Text.assemble((entry.title, "bold"), " · ", when))


@app.command()
def show(ctx: typer.Context, title: Title) -> None:
    """Show one title with its groups and notes."""
    entry = ctx.obj.find(title)
    print_entry(entry, ctx.obj.notes(entry), ctx.obj.groups(entry))


class SortOrder(StrEnum):
    TITLE = "title"
    RECENT = "recent"
    ADDED = "added"
    TYPE = "type"
    STATUS = "status"


def sort_entries(entries: list[Entry], order: SortOrder) -> list[Entry]:
    """Sort entries that are in the store's order, most recent interaction first."""
    if order is SortOrder.RECENT:
        return entries
    if order is SortOrder.ADDED:
        return sorted(entries, key=lambda entry: (entry.added, entry.id), reverse=True)
    entries = sorted(entries, key=lambda entry: (normalize(entry.title), entry.type))
    # Types and statuses go in the order the help lists them, by title within each.
    if order is SortOrder.TYPE:
        entries.sort(key=lambda entry: list(MediaType).index(entry.type))
    elif order is SortOrder.STATUS:
        entries.sort(key=lambda entry: list(Status).index(entry.status))
    return entries


@app.command("list")
def list_(
    ctx: typer.Context,
    media_type: Annotated[MediaType | None, typer.Option("--type", "-t")] = None,
    status: Annotated[Status | None, typer.Option("--status")] = None,
    sort: Annotated[
        SortOrder,
        typer.Option(help="'recent' is by last interaction. It and 'added' are newest first."),
    ] = SortOrder.TITLE,
) -> None:
    """List everything, by title unless you choose another order."""
    entries = [
        entry
        for entry in ctx.obj.entries()
        if media_type in (None, entry.type) and status in (None, entry.status)
    ]
    if entries:
        print_table(sort_entries(entries, sort))
    else:
        typer.echo("Nothing to list.")


@app.command()
def search(ctx: typer.Context, text: str) -> None:
    """Search titles, foreign titles, creators and notes."""
    entries = ctx.obj.search(text)
    if not entries:
        raise MediaMemoryError(f"Nothing matches '{text}'.")
    print_table(entries)


@app.command()
def rename(ctx: typer.Context, title: Title, new_title: Annotated[str, typer.Argument()]) -> None:
    """Change a title."""
    print_line(ctx.obj.rename(ctx.obj.find(title), new_title))


@app.command()
def delete(ctx: typer.Context, title: Title, yes: Yes = False) -> None:
    """Delete a title and its notes."""
    entry = ctx.obj.find(title)
    if not yes:
        typer.confirm(f"Delete {entry.title} ({entry.type.label}) and all its notes?", abort=True)
    ctx.obj.delete(entry)
    typer.echo(f"Deleted {entry.title}.")


@app.command()
def undo(
    ctx: typer.Context,
    title: Annotated[str | None, typer.Argument(help="Defaults to the last one changed.")] = None,
) -> None:
    """Take back the last progress, status or date change."""
    before, after = ctx.obj.undo(ctx.obj.find(title) if title else None)
    if (before.where, before.status) == (after.where, after.status):
        when = after.last_interaction
        typer.echo(f"{after.title}: back to {dates.describe(when) if when else 'no date'}")
        return
    typer.echo(
        f"{after.title}: back to {after.where} ({after.status})"
        f" from {before.where} ({before.status})"
    )


@app.command()
def history(
    ctx: typer.Context,
    title: Annotated[
        str | None, typer.Argument(help="Any part of a title or a group's name.")
    ] = None,
) -> None:
    """Show what changed in the last 7 days, with the values before and after.

    The newest change is at the bottom. Use 'mm config history off' to stop logging.
    """
    changes = ctx.obj.history(title)
    for number, change in enumerate(changes):
        if number:
            typer.echo()
        print_change(change)
    if not changes:
        about = f" to '{title}'" if title else ""
        typer.echo(f"No changes{about} in the last {changelog.DAYS} days.")
    if ctx.obj.setting(settings.HISTORY) == "off":
        typer.echo("New changes are not logged. Use 'mm config history on' to log them.", err=True)


@app.command()
def config(
    ctx: typer.Context,
    name: Annotated[str | None, typer.Argument(metavar="SETTING", help="Such as dates.")] = None,
    value: Annotated[
        str | None, typer.Argument(metavar="VALUE", help="What to change it to.")
    ] = None,
    reset: Annotated[bool, typer.Option("--reset", help="Go back to the default.")] = False,
) -> None:
    """Show or change your settings.

    They are saved with your titles. Without a setting, this lists them all.
    """
    if reset and (name is None or value is not None):
        raise MediaMemoryError("To reset a setting, give only its name: mm config dates --reset")
    if name is None:
        print_settings(ctx.obj)
        return
    setting = settings.find(name)
    if reset:
        ctx.obj.reset_setting(setting)
    elif value is not None:
        ctx.obj.change_setting(setting, value)
    typer.echo(f"{setting.name}: {ctx.obj.setting(setting)}")


def print_settings(store: Store) -> None:
    table = new_table()
    for heading in ("Setting", "Value", "Choices", "What it does"):
        table.add_column(heading, no_wrap=heading != "What it does")
    for setting in settings.SETTINGS:
        default, *others = setting.choices
        table.add_row(
            Text(setting.name, style="bold"),
            store.setting(setting),
            ", ".join([f"{default} (default)", *others]),
            setting.about,
        )
    console().print(table)


class ExportFormat(StrEnum):
    JSON = "json"
    CSV = "csv"


@app.command()
def export(
    ctx: typer.Context,
    export_format: Annotated[
        ExportFormat, typer.Option("--format", "-f", help="CSV leaves out notes and groups.")
    ] = ExportFormat.JSON,
    output: Annotated[Path | None, typer.Option("--output", "-o", help="File to write.")] = None,
) -> None:
    """Export where you are in everything."""
    rows = [
        {
            "title": entry.title,
            "type": entry.type.value,
            "status": entry.status.value,
            "where": entry.where,
            "last_interaction": entry.last_interaction,
            **{field: entry.metadata.get(field) for field in metadata.FIELDS},
        }
        for entry in ctx.obj.entries()
    ]
    if export_format is ExportFormat.CSV:
        buffer = io.StringIO()
        names = ["title", "type", "status", "where", "last_interaction", *metadata.FIELDS]
        writer = csv.DictWriter(buffer, names, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        text = buffer.getvalue()
    else:
        for row, entry in zip(rows, ctx.obj.entries(), strict=True):
            row["position"] = entry.position
            row["groups"] = [
                {"name": group.name, "number": number_in(group, entry)}
                for group in ctx.obj.groups(entry)
            ]
            row["notes"] = [
                {
                    "text": note.text,
                    "where": note.where,
                    "created_at": note.created_at,
                    "updated_at": note.updated_at,
                }
                for note in ctx.obj.notes(entry)
            ]
        text = json.dumps(rows, indent=2, ensure_ascii=False) + "\n"
    if output:
        try:
            output.write_text(text, encoding="utf-8")
        except OSError as error:
            raise MediaMemoryError(f"Cannot write {output}: {error}") from error
        typer.echo(f"Exported {len(rows)} to {output}.")
    else:
        typer.echo(text, nl=False)


# Notes

NoteId = Annotated[int, typer.Argument(metavar="NUMBER", help="The number shown after #.")]
NoteText = Annotated[str | None, typer.Argument(help="Leave this out to write in your editor.")]


@note_app.command("add")
def note_add(ctx: typer.Context, title: Title, text: NoteText = None) -> None:
    """Add a note, stamped with where you are now."""
    entry = ctx.obj.find(title)
    print_note(ctx.obj.add_note(entry, edit_text() if text is None else text))


@note_app.command("list")
def note_list(ctx: typer.Context, title: Title) -> None:
    """Show the notes on a title."""
    entry = ctx.obj.find(title)
    notes = ctx.obj.notes(entry)
    if not notes:
        typer.echo(f"{entry.title} has no notes.")
    for note in notes:
        print_note(note)


@note_app.command("edit")
def note_edit(ctx: typer.Context, number: NoteId, text: NoteText = None) -> None:
    """Change a note."""
    note = ctx.obj.note(number)
    print_note(ctx.obj.edit_note(note, edit_text(note.text) if text is None else text))


@note_app.command("delete")
def note_delete(ctx: typer.Context, number: NoteId, yes: Yes = False) -> None:
    """Delete a note."""
    note = ctx.obj.note(number)
    if not yes:
        print_note(note)
        typer.confirm("Delete this note?", abort=True)
    ctx.obj.delete_note(note)
    typer.echo(f"Deleted note #{number}.")


# Groups

GroupName = Annotated[
    str, typer.Argument(metavar="GROUP", help="Any part of the group's name.", show_default=False)
]
TitleList = Annotated[
    list[str],
    typer.Argument(metavar="TITLES...", help="Any part of each title, separated by spaces."),
]
OptionalTitles = Annotated[
    list[str] | None,
    typer.Argument(metavar="[TITLES]...", help="Any part of each title, separated by spaces."),
]


def find_all(store: Store, titles: list[str], group: EntryGroup | None = None) -> list[Entry]:
    """Find several entries, looking only inside the group if there is one."""
    entries: list[Entry] = []
    for title in titles:
        entry = store.find(title, group)
        if any(entry.id == other.id for other in entries):
            raise MediaMemoryError(f"'{title}' means {entry.title}, which is already named.")
        entries.append(entry)
    return entries


@group_app.command("create")
def group_create(
    ctx: typer.Context,
    name: Annotated[str, typer.Argument(help="The group's full name.")],
    titles: OptionalTitles = None,
) -> None:
    """Make a group, with titles in it if you name any."""
    print_group(ctx.obj.create_group(name, find_all(ctx.obj, titles or [])))


@group_app.command("add")
def group_add(ctx: typer.Context, name: GroupName, titles: TitleList) -> None:
    """Put titles in a group. A title can be in several."""
    group = ctx.obj.find_group(name)
    print_group(ctx.obj.add_to_group(group, find_all(ctx.obj, titles)))


@group_app.command("remove")
def group_remove(ctx: typer.Context, name: GroupName, titles: TitleList) -> None:
    """Take titles out of a group, without deleting them."""
    group = ctx.obj.find_group(name)
    print_group(ctx.obj.remove_from_group(group, find_all(ctx.obj, titles, group)))


@group_app.command("order")
def group_order(
    ctx: typer.Context,
    name: GroupName,
    titles: OptionalTitles = None,
    clear: Annotated[bool, typer.Option("--clear", help="Go back to having no order.")] = False,
) -> None:
    """Set the order of a group. Titles you leave out follow the ones you name."""
    if clear == bool(titles):
        raise MediaMemoryError("Name the titles in order, or use --clear to remove the order.")
    group = ctx.obj.find_group(name)
    if clear:
        print_group(ctx.obj.clear_group_order(group))
    else:
        print_group(ctx.obj.order_group(group, find_all(ctx.obj, titles, group)))


@group_app.command("show")
def group_show(ctx: typer.Context, name: GroupName) -> None:
    """Show the titles in a group."""
    print_group(ctx.obj.find_group(name))


@group_app.command("list")
def group_list(ctx: typer.Context) -> None:
    """List your groups."""
    groups = ctx.obj.groups()
    if not groups:
        typer.echo("No groups yet. Use 'mm group create' to make one.")
    for group in groups:
        console().print(Text.assemble((group.name, "bold"), " · ", count_titles(group)))


@group_app.command("rename")
def group_rename(
    ctx: typer.Context, name: GroupName, new_name: Annotated[str, typer.Argument()]
) -> None:
    """Change a group's name."""
    print_group(ctx.obj.rename_group(ctx.obj.find_group(name), new_name))


@group_app.command("delete")
def group_delete(ctx: typer.Context, name: GroupName, yes: Yes = False) -> None:
    """Delete a group. The titles in it stay."""
    group = ctx.obj.find_group(name)
    if not yes:
        typer.confirm(f"Delete the group {group.name}? Its titles stay.", abort=True)
    ctx.obj.delete_group(group)
    typer.echo(f"Deleted the group {group.name}.")
