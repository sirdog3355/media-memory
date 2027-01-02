import json
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pytest
from typer.testing import CliRunner

from media_memory import dates, store
from media_memory.cli import app, editor_environment


@pytest.fixture
def db(tmp_path, monkeypatch):
    path = tmp_path / "data" / "media.db"
    monkeypatch.setenv("MEDIA_MEMORY_DB", str(path))
    monkeypatch.setenv("COLUMNS", "200")
    monkeypatch.delenv("MEDIA_MEMORY_DATES", raising=False)
    monkeypatch.delenv("MEDIA_MEMORY_FINISH_DATE", raising=False)
    monkeypatch.delenv("MEDIA_MEMORY_HISTORY", raising=False)
    return path


@pytest.fixture
def mm(db):
    def run(*args, code=0, **kwargs):
        # Otherwise a crash would look like an expected error, which also exits with 1.
        result = CliRunner().invoke(app, list(args), catch_exceptions=False, **kwargs)
        assert result.exit_code == code, result.output
        return result.output

    return run


def test_first_run_suggests_adding(mm):
    assert "mm add" in mm()
    assert "Nothing to list" in mm("list")


def test_precise_dates_apply_to_titles_and_notes(mm, monkeypatch):
    day = dates.datetime.now().astimezone().date() - dates.timedelta(days=500)
    with monkeypatch.context() as patch:
        patch.setattr(dates, "now", lambda: f"{day}T12:00:00+00:00")
        mm("add", "Severance", "--type", "tv", "-s", "2", "-e", "4")
        mm("note", "add", "severance", "hello")
    commands = [("show", "severance"), ("note", "list", "severance"), ("list",), ("search", "sev")]
    for command in [*commands, ()]:
        assert "(1 year ago)" in mm(*command)
    mm("config", "dates", "precise")
    for command in [*commands, ()]:
        assert "(1 year, 4 months, " in mm(*command)
    assert mm("show", "severance").count("(1 year, 4 months, ") == 2


def test_settings_can_be_changed_and_reset(mm, old_db):
    shown = mm("config")
    assert "short (default), precise" in shown
    assert "finish-date" in shown and "history" in shown
    assert mm("config", "dates") == "dates: short\n"
    assert mm("config", "dates", "precise") == "dates: precise\n"
    assert mm("config", "dates") == "dates: precise\n"
    assert read(old_db, "SELECT name, value FROM settings") == [("dates", "precise")]
    assert mm("config", "dates", "--reset") == "dates: short\n"
    assert read(old_db, "SELECT name, value FROM settings") == []


def test_wrong_settings_change_nothing(mm, db):
    mm("config", "dates", "precise")
    assert "Use short or precise" in mm("config", "dates", "exact", code=1)
    assert "The settings are dates, finish-date, history" in mm("config", "date", code=1)
    assert "give only its name" in mm("config", "--reset", code=1)
    assert "give only its name" in mm("config", "dates", "short", "--reset", code=1)
    assert read(db, "SELECT name, value FROM settings") == [("dates", "precise")]


def test_old_setting_variables_only_give_a_hint(mm, monkeypatch):
    monkeypatch.setenv("MEDIA_MEMORY_DATES", "precise")
    monkeypatch.setenv("MEDIA_MEMORY_HISTORY", "no")
    shown = mm("config", "dates")
    assert "Use 'mm config dates precise' instead" in shown
    assert "Use 'mm config history' instead" in shown
    assert "FINISH_DATE" not in shown
    assert shown.endswith("dates: short\n")
    mm("add", "Dune", "-t", "book", "--date", "500 days ago")
    assert "(1 year ago)" in mm("show", "dune")


def test_next_updates_last_interaction(mm, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(dates, "now", lambda: "2020-03-05T12:00:00+00:00")
        mm("add", "Severance", "--type", "tv", "-s", "2", "-e", "4")
    assert "Last interaction on March 05, 2020 (" in mm("show", "severance")
    assert "years ago)" in mm("search", "sever")
    assert "Season 2, Episode 5" in mm("next", "sev")
    assert "(today)" in mm("show", "severance")


def test_next_by_several_or_to_a_new_season_or_volume(mm):
    mm("add", "Berserk", "-t", "manga", "-v", "3", "-c", "20", "--status", "paused")
    assert "Volume 3, Chapter 23" in mm("next", "berserk", "3")
    assert "Berserk · Manga · Active" in mm("show", "berserk")
    assert "Volume 4, Chapter 23" in mm("next", "berserk", "--volume")
    mm("add", "Severance", "-t", "tv", "-s", "2", "-e", "4")
    assert "Season 3, Episode 1" in mm("next", "severance", "--season")


def test_list_keeps_each_title_on_one_line(mm, monkeypatch):
    monkeypatch.setenv("COLUMNS", "88")
    mm("add", "Avengers: Doomsday", "-t", "movie")
    mm("add", "Modern Family", "-t", "tv", "-s", "5", "-e", "12")
    mm("date", "modern", "24 days ago")
    lines = mm("list").splitlines()
    assert len(lines) == 4
    assert "Avengers: Doomsday" in lines[2] and "Modern Family" in lines[3]
    assert "Season 5, Episode 12" in lines[3] and lines[3].rstrip().endswith("(24 days ago)")


def test_line_between_headings_and_entries(mm):
    mm("add", "Severance", "-t", "tv", "-e", "1")
    mm("group", "create", "Favorites", "severance")
    for args in ((), ("list",), ("search", "sev"), ("group", "show", "favorites")):
        headings, line, entry = mm(*args).splitlines()[-3:]
        assert headings.startswith("Type") and "Severance" in entry
        assert set(line) == {"─"} and len(line) == len(headings)


def test_narrow_list_wraps_titles_but_not_dates(mm, monkeypatch):
    monkeypatch.setenv("COLUMNS", "60")
    mm("add", "Avengers: Doomsday", "-t", "movie")
    mm("date", "avengers", "2020-03-05")
    headings, line, *rows = mm("list").splitlines()
    assert len(line) == 60
    assert "Mar 05, 2020 (" in rows[0] and rows[0].endswith("years ago)")
    title = slice(headings.index("Title"), headings.index("Where"))
    assert len(rows) > 1 and "".join(row[title].strip() for row in rows) == "Avengers:Doomsday"


def test_notes_do_not_count_as_an_interaction(mm, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(dates, "now", lambda: "2020-03-05T12:00:00+00:00")
        mm("add", "Severance", "--type", "tv")
    mm("note", "add", "severance", "hello")
    assert "Last interaction on March 05, 2020" in mm("show", "severance")


def test_plain_mm_shows_only_active_and_list_can_filter(mm):
    mm("add", "Dune", "-t", "book")
    mm("add", "Saga", "-t", "comic", "-i", "54")
    mm("add", "Fargo", "-t", "tv", "--status", "paused")
    mm("add", "Alien", "-t", "movie", "--status", "done")

    def titles(*args):
        return [line.split()[1] for line in mm(*args).splitlines()[2:]]

    assert titles() == ["Saga"]
    assert titles("list") == ["Alien", "Dune", "Fargo", "Saga"]
    assert titles("list", "--type", "book") == ["Dune"]
    assert titles("list", "--status", "paused") == ["Fargo"]


def test_list_order(mm):
    for title in ("Zodiac", "Élite", "dune", "Fargo", "Alien"):
        mm("add", title, "-t", "movie")
    mm("date", "alien", "2020-03-05")

    def order(*args):
        return [line.split()[1] for line in mm(*args).splitlines()[2:]]

    by_title = ["Alien", "dune", "Élite", "Fargo", "Zodiac"]
    recent = ["Fargo", "dune", "Élite", "Zodiac", "Alien"]
    assert order("list") == order("list", "--sort", "title") == by_title
    assert order("list", "--sort", "recent") == recent
    assert order("search", "") == recent
    mm("list", "--sort", "other", code=2)


def test_list_order_by_type_status_and_date_added(mm):
    mm("add", "Dune", "-t", "book", "--status", "done")
    mm("add", "Severance", "-t", "tv", "--status", "active")
    mm("add", "Alien", "-t", "movie", "--status", "done", "--date", "2019-03-05")
    mm("add", "Berserk", "-t", "manga", "--status", "planned")
    mm("add", "Fargo", "-t", "tv", "--status", "paused")
    mm("date", "fargo", "2020-03-05")
    mm("next", "severance")

    def order(sort):
        return [line.split()[1] for line in mm("list", "--sort", sort).splitlines()[2:]]

    assert order("type") == ["Fargo", "Severance", "Alien", "Berserk", "Dune"]
    assert order("status") == ["Berserk", "Severance", "Fargo", "Alien", "Dune"]
    # The dates of interactions do not change when a title was added.
    assert order("added") == ["Fargo", "Berserk", "Alien", "Severance", "Dune"]


def test_finding_titles(mm):
    mm("add", "Dune", "-t", "book")
    mm("add", "Dune", "-t", "movie")
    mm("add", "Dune Messiah", "-t", "book")
    mm("add", "Pokémon", "-t", "anime")
    assert "movie:Dune" in mm("show", "dune", code=1)
    assert "Dune · Movie" in mm("show", "movie:dune")
    assert "Dune Messiah" in mm("show", "messiah")
    assert "Pokémon" in mm("show", "pokemon")
    assert "Nothing matches" in mm("show", "berserk", code=1)


def test_duplicates_are_refused(mm):
    mm("add", "Dune", "-t", "book")
    assert "already here" in mm("add", "dune", "-t", "book", code=1)


def test_brackets_in_titles_are_kept(mm):
    mm("add", "[bold]Oshi no Ko[/bold]", "-t", "anime")
    assert "[bold]Oshi no Ko[/bold]" in mm("list")


def test_movie(mm):
    mm("add", "Blade Runner", "-t", "movie")
    assert "Stopped at 1:12:30" in mm("at", "blade", "--time", "1:12:30")
    mm("done", "blade")
    shown = mm("show", "blade")
    assert "Blade Runner · Movie · Done\nLast interaction on" in shown
    assert "Watched" in mm("list")
    mm("status", "blade", "active")
    assert "Not started" in mm("show", "blade")


def test_show_leaves_out_position_of_done_movies_and_titles_without_one(mm):
    mm("add", "Dune", "-t", "book")
    assert "Not started" in mm("show", "dune")
    mm("done", "dune")
    assert "Dune · Book · Done\nLast interaction on" in mm("show", "dune")
    mm("add", "Alien", "-t", "movie", "--time", "1:00:00", "--status", "done")
    assert "Alien · Movie · Done\nLast interaction on" in mm("show", "alien")
    mm("add", "Breaking Bad", "-t", "tv", "-s", "5", "-e", "16")
    mm("done", "breaking")
    assert "Done\nSeason 5, Episode 16\n" in mm("show", "breaking")


def test_undo(mm):
    mm("add", "Berserk", "-t", "manga", "-c", "364")
    mm("next", "berserk", "3")
    assert "back to Chapter 364" in mm("undo")
    assert "no changes to undo" in mm("undo", code=1)


def test_note_lifecycle(mm):
    mm("add", "Berserk", "-t", "manga", "-c", "364")
    mm("note", "add", "berserk", "Pick up after the boat arc")
    mm("next", "berserk")
    listed = mm("note", "list", "berserk")
    assert "#1" in listed and "Chapter 364" in listed and "boat arc" in listed
    assert "Berserk" in mm("search", "BOAT")
    mm("note", "add", "berserk", "Another note")
    mm("note", "edit", "1", "New text")
    shown = mm("show", "berserk")
    assert "New text" in shown and "Another note" in shown
    mm("note", "delete", "1", input="n\n", code=1)
    assert "New text" in mm("show", "berserk")
    mm("note", "delete", "1", input="y\n")
    assert "New text" not in mm("show", "berserk")
    assert "no note #1" in mm("note", "edit", "1", "x", code=1)
    assert "nothing was saved" in mm("note", "add", "berserk", "  ", code=1)


def test_note_editor(mm, tmp_path, monkeypatch):
    script = tmp_path / "editor.py"
    script.write_text(
        "import sys, pathlib\np = pathlib.Path(sys.argv[1])\np.write_text(p.read_text() + ' more')"
    )
    monkeypatch.setenv("VISUAL", f'"{sys.executable}" "{script}"')
    mm("add", "Dune", "-t", "book")
    mm("note", "add", "dune", "some")
    assert "some more" in mm("note", "edit", "1")


def test_change_the_date(mm):
    mm("add", "Doomsday", "-t", "movie", "--status", "done", "--date", "yesterday")
    mm("add", "Dune", "-t", "book", "-c", "3")
    assert "(2 days ago)" in mm("date", "doomsday", "2 days ago")
    shown = mm("show", "doomsday")
    assert "Done" in shown and "(2 days ago)" in shown
    listed = mm("list", "--sort", "recent")
    assert listed.index("Dune") < listed.index("Doomsday")
    # The date was the last thing changed, though it is not the most recent date.
    assert "Doomsday: back to" in mm("undo")
    assert "(yesterday)" in mm("show", "doomsday")


def test_add_on_another_day(mm):
    added = mm("add", "Tulsa King", "-t", "tv", "-s", "4", "-e", "0", "--date", "2020-03-05")
    assert "Season 4, Episode 0 · March 05, 2020 (" in added
    assert "Last interaction on March 05, 2020 (" in mm("show", "tulsa")
    mm("add", "Dune", "-t", "book", "-c", "3", "--date", "2 days ago")
    assert "(2 days ago)" in mm("show", "dune")


def test_done_on_another_day(mm):
    mm("add", "Doomsday", "-t", "movie", "--time", "1:12")
    assert "Done · March 05, 2020 (" in mm("done", "doomsday", "--on", "2020-03-05")
    assert "March 05, 2020" in mm("show", "doomsday")


def test_only_progress_changes_the_date(mm):
    mm("add", "Dune", "-t", "book", "-c", "3", "--date", "2020-03-05")
    for args, status in (
        (("status", "dune", "paused"), "Paused"),
        (("status", "dune", "dropped"), "Dropped"),
        (("done", "dune"), "Done"),
        (("at", "dune", "-c", "3"), "Active"),
    ):
        mm(*args)
        shown = mm("show", "dune")
        assert f"Dune · Book · {status}\n" in shown
        assert "Last interaction on March 05, 2020" in shown
    mm("at", "dune", "-c", "2")
    assert "(today)" in mm("show", "dune")
    mm("date", "dune", "none")
    mm("status", "dune", "paused")
    assert "No date" in mm("show", "dune")
    mm("done", "dune", "--on", "today")
    assert "(today)" in mm("show", "dune")


def test_finishing_can_set_today(mm):
    mm("config", "finish-date", "today")
    mm("add", "Dune", "-t", "book", "-c", "3", "--date", "2020-03-05")
    for args in (("done", "dune"), ("status", "dune", "done"), ("status", "dune", "dropped")):
        mm("status", "dune", "paused")
        assert "March 05, 2020" in mm("show", "dune")
        mm(*args)
        assert "(today)" in mm("show", "dune")
        mm("date", "dune", "2020-03-05")
        # It already has this status, so nothing was finished.
        mm(*args)
        assert "March 05, 2020" in mm("show", "dune")
    mm("done", "dune", "--on", "2021-03-05")
    assert "March 05, 2021" in mm("show", "dune")


def test_no_date(mm):
    mm("add", "Dune", "-t", "book", "-c", "3", "--date", "2020-03-05")
    mm("add", "Alien", "-t", "movie")
    assert mm("date", "alien", "None") == "Alien · No date\n"
    assert "\nNo date\n" in mm("show", "alien")
    # Without a date it goes last, though it was changed last.
    lines = mm("list", "--sort", "recent").splitlines()
    assert "Dune" in lines[2]
    assert "Alien" in lines[3] and lines[3].rstrip().endswith("No date")
    exported = {entry["title"]: entry["last_interaction"] for entry in json.loads(mm("export"))}
    assert exported["Alien"] is None and exported["Dune"].startswith("2020-03-05")
    assert "Alien,movie,planned,Not started,,," in mm("export", "-f", "csv")

    mm("date", "alien", "2020-03-05")
    assert mm("undo", "alien") == "Alien: back to no date\n"
    assert "(today)" in mm("undo", "alien")


def test_add_and_finish_without_a_date(mm):
    added = mm("add", "Dune", "-t", "book", "-c", "3", "--date", "none")
    assert added == "Dune · Chapter 3 · No date\n"
    # Progress sets a date again.
    mm("next", "dune")
    assert "(today)" in mm("show", "dune")
    assert mm("done", "dune", "--on", "none") == "Dune · Done · No date\n"
    assert "No date" in mm("show", "dune")


@pytest.mark.parametrize("day", ["9999-01-01", "2026-02-30", "soon", "", "9999999999 days ago"])
def test_bad_dates_change_nothing(mm, day):
    mm("add", "Dune", "-t", "book", "-c", "3")
    before = mm("show", "dune")
    mm("done", "dune", "--on", day, code=1)
    mm("date", "dune", day, code=1)
    mm("add", "Saga", "-t", "comic", "--date", day, code=1)
    assert "Saga" not in mm("list")
    assert mm("show", "dune") == before


@pytest.mark.parametrize("original", ["/users/own", None])
def test_packaged_app_hides_its_libraries_from_the_editor(monkeypatch, original):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("LD_LIBRARY_PATH", "/usr/lib/media-memory/_internal")
    monkeypatch.delenv("LD_LIBRARY_PATH_ORIG", raising=False)
    if original:
        monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", original)
    env = editor_environment()
    assert "LD_LIBRARY_PATH_ORIG" not in env
    if original:
        assert env["LD_LIBRARY_PATH"] == original
    else:
        assert "LD_LIBRARY_PATH" not in env


def test_rename_and_delete(mm, db):
    mm("add", "Dune", "-t", "book")
    mm("add", "Sevrance", "-t", "tv")
    mm("note", "add", "sev", "secret")
    mm("rename", "sev", "Severance")
    assert "Delete Severance" in mm("delete", "severance", input="n\n", code=1)
    assert "secret" in mm("show", "severance")
    listed = mm("list")
    assert "Severance" in listed and "Dune" in listed
    mm("delete", "severance", "--yes")
    listed = mm("list")
    assert "Severance" not in listed and "Dune" in listed
    connection = sqlite3.connect(db)
    assert connection.execute("SELECT COUNT(*) FROM notes").fetchone() == (0,)
    connection.close()


def test_export(mm, tmp_path):
    mm("add", "Dune", "-t", "book", "-c", "14", "-p", "212")
    mm("note", "add", "dune", "Spice")
    [entry] = json.loads(mm("export"))
    assert entry["position"] == {"chapter": "14", "page": "212"}
    assert entry["notes"][0]["text"] == "Spice"
    target = tmp_path / "out.csv"
    mm("export", "-f", "csv", "-o", str(target))
    assert '"Chapter 14, Page 212"' in target.read_text()


def test_metadata(mm):
    mm("add", "Dune", "-t", "book", "--creator", "Frank  Herbert", "--released", "1965-8")
    mm("add", "Your Name", "-t", "movie")
    before = mm("show", "your name")
    shown = mm("show", "dune")
    assert "\nBy Frank Herbert · Released August 1965\n" in shown
    assert "ISBN" not in shown

    mm("meta", "your name", "--foreign-title", "君の名は。", "--released", "2016-08-26")
    shown = mm("show", "your name")
    assert shown == before + "Released August 26, 2016 · 君の名は。\n"

    # Other fields stay, and empty text clears one.
    assert "\nISBN 9780441013593\n" in mm("meta", "dune", "--isbn", "978-0-441-01359-3")
    shown = mm("meta", "dune", "--creator", "")
    assert shown == "Dune\nReleased August 1965\nISBN 9780441013593\n"
    assert mm("meta", "dune") == shown
    mm("meta", "dune", "--released", "", "--isbn", "")
    assert "No metadata." in mm("meta", "dune")


def test_clear(mm):
    mm("add", "Dune", "--type", "book", "-c", "25", "-p", "300", "--creator", "Frank Herbert")
    mm("note", "add", "dune", "Who is Irulan?")
    for command in [
        ("at", "dune", "-c", "0"),
        ("meta", "dune", "--isbn", ""),
        ("date", "dune", "today"),
    ]:
        mm(*command, "--clear", code=1)
    mm("at", "dune", code=1)
    mm("date", "dune", code=1)
    assert "Chapter 25, Page 300" in mm("show", "dune")

    assert mm("at", "dune", "--clear") == "Dune · Not started\n"
    shown = mm("show", "dune")
    assert "Planned" in shown and "Frank Herbert" in shown and "Who is Irulan?" in shown
    assert "back to Chapter 25, Page 300 (active)" in mm("undo", "dune")

    mm("date", "dune", "--clear")
    assert "No date" in mm("show", "dune")
    assert "No metadata." in mm("meta", "dune", "--clear")
    assert "Chapter 25, Page 300" in mm("show", "dune")


def test_bad_metadata_changes_nothing(mm):
    mm("add", "Dune", "-t", "book", "--creator", "Frank Herbert")
    before = mm("show", "dune")
    for released in ("soon", "1965-13", "1965-02-30", "0000"):
        mm("meta", "dune", "--creator", "Someone", "--released", released, code=1)
    for isbn in ("9780441013594", "0441013590", "1234", "1239780441010"):
        mm("meta", "dune", "--isbn", isbn, code=1)
    assert mm("show", "dune") == before
    assert "ISBN" in mm("add", "Alien", "-t", "movie", "--isbn", "9780441013593", code=1)
    assert "Alien" not in mm("list")


def test_metadata_in_search_and_export(mm):
    mm("add", "Your Name", "-t", "movie", "--foreign-title", "君の名は。", "--released", "2999")
    mm("add", "Dune", "-t", "book", "--creator", "Frank Herbert", "--isbn", "0-8044-2957-X")
    found = mm("search", "君の")
    assert "Your Name" in found and "Dune" not in found
    found = mm("search", "herbert")
    assert "Dune" in found and "Your Name" not in found
    entries = {entry["title"]: entry for entry in json.loads(mm("export"))}
    assert entries["Your Name"]["foreign_title"] == "君の名は。"
    assert entries["Your Name"]["released"] == "2999"
    assert entries["Your Name"]["creator"] is None
    exported = mm("export", "-f", "csv")
    assert "last_interaction,creator,released,foreign_title,isbn\n" in exported
    assert ",Frank Herbert,,,080442957X\n" in exported


def test_newer_database_is_refused(mm, db):
    mm()
    connection = sqlite3.connect(db)
    connection.execute("PRAGMA user_version = 99")
    connection.close()
    assert "newer version" in mm("list", code=1)


# History


def test_history_shows_before_and_after(mm):
    mm("add", "Dune", "-t", "book", "-c", "3", "--date", "2020-03-05")
    mm("date", "dune", "2021-04-06")
    mm("at", "dune", "-c", "4")
    mm("date", "dune", "none")
    mm("meta", "dune", "--creator", "Frank Herbert")
    mm("rename", "dune", "Arrakis")
    added, dated, moved, undated, credited, renamed = mm("history").split("\n\n")
    assert added.startswith("Dune (Book)  added ") and "(today) at " in added
    assert added.splitlines()[1:3] == ["Title: Dune", "Status: Active"]
    [line] = dated.splitlines()[1:]
    assert line.startswith("Date: March 05, 2020 (") and " -> April 06, 2021 (" in line
    assert "Progress: Chapter 3 -> Chapter 4\nDate: April 06, 2021" in moved
    assert undated.endswith("(today) -> none")
    assert credited.endswith("\nCreator: none -> Frank Herbert")
    assert renamed.endswith("\nTitle: Dune -> Arrakis\n")
    # Both the old and the new title find all of it.
    assert mm("history", "dune") == mm("history", "book:arrakis") == mm("history")
    assert "No changes to 'movie:dune'" in mm("history", "movie:dune")


def test_history_covers_what_was_deleted_and_undone(mm):
    mm("add", "Dune", "-t", "book", "-c", "3")
    mm("add", "Alien", "-t", "movie", "--time", "1:12")
    mm("group", "create", "Sci-fi", "alien", "dune")
    mm("group", "order", "sci-fi", "dune")
    mm("note", "add", "dune", "Who is Irulan?")
    mm("note", "edit", "1", "One\nTwo")
    mm("done", "alien")
    mm("undo", "alien")
    mm("delete", "dune", "--yes")
    shown = mm("history", "dune")
    assert "Alien" not in shown
    assert "Note #1 on Dune  added " in shown
    assert "Text before: Who is Irulan?\nText after: One\nTwo\n" in shown
    title, note = shown.split("\n\n")[-2:]
    assert "Dune (Book)  deleted" in title and "Progress: Chapter 3" in title
    assert "deleted" in note and "Text: One\nTwo\nProgress: Chapter 3\nWritten: " in note
    shown = mm("history", "alien")
    assert "Progress: Stopped at 1:12:00 -> Watched" in shown
    assert "Progress: Watched -> Stopped at 1:12:00" in shown
    shown = mm("history", "sci-fi")
    assert "Titles: Alien (Movie), Dune (Book) -> 1. Dune (Book), 2. Alien (Movie)" in shown
    assert "Titles: 1. Dune (Book), 2. Alien (Movie) -> 1. Alien (Movie)" in shown
    mm("group", "delete", "sci-fi", "--yes")
    assert mm("history").endswith("Name: Sci-fi\nTitles: 1. Alien (Movie)\n")


def test_history_leaves_out_what_did_not_change(mm, monkeypatch):
    monkeypatch.setattr(dates, "now", lambda: "2020-03-05T12:00:00+00:00")
    mm("add", "Dune", "-t", "book")
    mm("add", "Alien", "-t", "movie")
    mm("group", "create", "Sci-fi", "alien", "dune")
    before = mm("history")
    # Another time on the same day is the same date.
    monkeypatch.setattr(dates, "now", lambda: "2020-03-05T13:00:00+00:00")
    mm("status", "dune", "planned")
    mm("date", "dune", "today")
    assert mm("history") == before
    # Renaming a title moves it in a group without an order, but does not change the group.
    mm("rename", "alien", "Zardoz")
    assert mm("history").count("Group Sci-fi") == 1


def test_history_is_kept_for_seven_days(mm, db, monkeypatch):
    def on(day):
        monkeypatch.setattr(dates, "now", lambda: f"2020-03-{day}T12:00:00+00:00")

    on("01")
    mm("add", "Dune", "-t", "book")
    on("05")
    mm("add", "Alien", "-t", "movie")
    on("08")
    assert "Dune" in mm("history")
    on("09")
    assert "Dune" not in mm("history") and "Alien" in mm("history")
    mm("config", "history", "off")
    mm("next", "dune")
    assert read(db, "SELECT name FROM changes") == [("Alien",)]


def test_history_can_be_turned_off(mm):
    mm("add", "Dune", "-t", "book")
    mm("config", "history", "off")
    mm("next", "dune")
    shown = mm("history")
    assert "added" in shown and "changed" not in shown and "not logged" in shown
    mm("config", "history", "on")
    mm("next", "dune")
    shown = mm("history")
    assert "changed" in shown and "not logged" not in shown


def test_history_of_an_old_database(mm, old_db):
    assert "No changes in the last 7 days." in mm("history")
    mm("date", "mad max", "2021-04-06")
    assert "Date: March 05, 2020 (" in mm("history")


# Groups


@pytest.fixture
def series(mm):
    for title in ("Eragon", "Eldest", "Brisingr", "Inheritance"):
        mm("add", title, "-t", "book")
    mm("add", "Eragon", "-t", "movie")


def titles_in(output):
    """The titles in a group's table, without the group's name, the headings and the line."""
    names = ("Eragon", "Eldest", "Brisingr", "Inheritance")
    return [next(n for n in names if n in line) for line in output.splitlines()[3:]]


def test_group_holds_any_type_and_needs_no_order(mm, series):
    mm("group", "create", "The Inheritance Cycle", "book:eragon", "eldest")
    shown = mm("group", "add", "cycle", "movie:eragon")
    assert "The Inheritance Cycle · 3 titles" in shown
    assert "#" not in shown
    assert titles_in(shown) == ["Eldest", "Eragon", "Eragon"]
    assert "Movie" in shown and "Book" in shown
    assert "\nIn The Inheritance Cycle\n" in mm("show", "eldest")
    assert "Cycle" not in mm("show", "brisingr")
    assert mm("group", "list") == "The Inheritance Cycle · 3 titles\n"


def test_group_order(mm, series):
    mm("group", "create", "Cycle", "brisingr", "book:eragon", "eldest")
    mm("group", "create", "Dragons", "brisingr", "inheritance")
    mm("group", "order", "dragons", "inheritance")
    # Inside a group there is only one Eragon, so it needs no type.
    shown = mm("group", "order", "cycle", "eragon", "eldest")
    assert titles_in(shown) == ["Eragon", "Eldest", "Brisingr"]
    assert "#" in shown
    # New titles go last, and deleting one closes the gap.
    assert titles_in(mm("group", "add", "cycle", "inheritance"))[-1] == "Inheritance"
    assert "Number 4 of 4 in Cycle" in mm("show", "inheritance")
    mm("delete", "eldest", "--yes")
    assert "Number 3 of 3 in Cycle" in mm("show", "inheritance")
    # Naming one title moves it to the front.
    shown = mm("group", "order", "cycle", "inheritance")
    assert titles_in(shown) == ["Inheritance", "Eragon", "Brisingr"]
    shown = mm("group", "order", "cycle", "--clear")
    assert titles_in(shown) == ["Brisingr", "Eragon", "Inheritance"]
    assert "#" not in shown
    assert titles_in(mm("group", "show", "dragons")) == ["Inheritance", "Brisingr"]


def test_entry_in_several_groups(mm, series):
    mm("group", "create", "Dragons", "eldest", "brisingr")
    mm("group", "create", "Alagaësia", "eldest")
    mm("group", "order", "dragons", "eldest")
    shown = mm("show", "eldest")
    assert "In Alagaësia" in shown and "Number 1 of 2 in Dragons" in shown
    exported = {entry["title"]: entry["groups"] for entry in json.loads(mm("export"))}
    assert exported["Eldest"] == [
        {"name": "Alagaësia", "number": None},
        {"name": "Dragons", "number": 1},
    ]
    assert exported["Inheritance"] == []


def test_group_rename_remove_and_delete(mm, series, db):
    mm("group", "create", "Cycel", "eldest", "brisingr")
    mm("group", "create", "Dragons")
    mm("group", "rename", "cycel", "Cycle")
    assert mm("group", "list") == "Cycle · 2 titles\nDragons · 0 titles\n"
    mm("group", "delete", "dragons", "--yes")
    assert titles_in(mm("group", "remove", "cycle", "eldest")) == ["Brisingr"]
    mm("group", "delete", "cycle", input="n\n", code=1)
    mm("group", "delete", "cycle", "--yes")
    assert "No groups yet" in mm("group", "list")
    assert "Brisingr" in mm("list") and "Eldest" in mm("list")
    assert read(db, "SELECT COUNT(*) FROM group_members") == [(0,)]


def test_bad_group_commands_change_nothing(mm, series):
    mm("group", "create", "Cycle", "eldest")
    before = mm("group", "show", "cycle")
    assert "already a group" in mm("group", "create", "CYCLE", code=1)
    assert "cannot be empty" in mm("group", "create", " ", code=1)
    assert "already in Cycle" in mm("group", "add", "cycle", "brisingr", "eldest", code=1)
    assert "already named" in mm("group", "add", "cycle", "brisingr", "brisi", code=1)
    assert "more than one" in mm("group", "add", "cycle", "eragon", code=1)
    assert "Nothing in Cycle" in mm("group", "remove", "cycle", "eldest", "brisingr", code=1)
    assert "--clear" in mm("group", "order", "cycle", code=1)
    assert "--clear" in mm("group", "order", "cycle", "eldest", "--clear", code=1)
    assert "No group matches" in mm("group", "show", "dune", code=1)
    assert mm("group", "show", "cycle") == before
    assert mm("group", "list") == "Cycle · 1 title\n"


# Upgrades


@pytest.fixture
def old_db(db):
    """A database made by v0.1.0."""
    db.parent.mkdir()
    dump = Path(__file__).with_name("data") / "v0.1.0.sql"
    with closing(sqlite3.connect(db)) as connection:
        connection.executescript(dump.read_text(encoding="utf-8"))
    return db


def add_upgrades(monkeypatch, *steps):
    """Pretend that later versions added these steps after the real ones."""
    monkeypatch.setattr(store, "UPGRADES", (*store.UPGRADES, *steps))
    monkeypatch.setattr(store, "SCHEMA_VERSION", 1 + len(store.UPGRADES))


def read(path, query):
    with closing(sqlite3.connect(path)) as connection:
        return connection.execute(query).fetchall()


def contents(path):
    tables = ("media", "events", "notes", "tombstones")
    return {table: read(path, f"SELECT * FROM {table} ORDER BY 1") for table in tables}


ADD_COLUMN = ("ALTER TABLE media ADD COLUMN extra TEXT",)
# Replaces a table that others refer to, and needs the step before it.
REPLACE_TABLE = (
    "CREATE TABLE new_media (id INTEGER PRIMARY KEY AUTOINCREMENT, uid TEXT NOT NULL UNIQUE,"
    " title TEXT NOT NULL, type TEXT NOT NULL, created_at TEXT NOT NULL,"
    " updated_at TEXT NOT NULL, metadata TEXT NOT NULL, extra TEXT NOT NULL)",
    "INSERT INTO new_media SELECT id, uid, title, type, created_at, updated_at,"
    " metadata, COALESCE(extra, 'none') FROM media",
    "DROP TABLE media",
    "ALTER TABLE new_media RENAME TO media",
)


def test_old_database_is_upgraded_and_keeps_everything(mm, old_db, monkeypatch):
    before = contents(old_db)
    add_upgrades(monkeypatch, ADD_COLUMN, REPLACE_TABLE)

    shown = mm("show", "severance")
    assert "Season 2, Episode 5" in shown and "What's in the goat room?" in shown

    after = contents(old_db)
    assert after.pop("media") == [(*row, "{}", "none") for row in before["media"]]
    assert after == {table: rows for table, rows in before.items() if table != "media"}
    assert read(old_db, "PRAGMA user_version") == [(store.SCHEMA_VERSION,)]
    assert "Season 2, Episode 4" in mm("undo", "severance")

    # The copy is the database as it was, and later commands do not make another.
    [backup] = old_db.parent.glob("*.bak")
    assert backup.name == "media.db.v1.bak"
    assert contents(backup) == before
    assert read(backup, "PRAGMA user_version") == [(1,)]


def test_metadata_can_be_added_to_an_old_database(mm, old_db):
    assert "No metadata." in mm("meta", "dune")
    mm("meta", "dune", "--creator", "Frank Herbert")
    shown = mm("show", "dune")
    assert "By Frank Herbert" in shown and "Shadout Mapes" in shown


def test_date_can_be_removed_in_an_old_database(mm, old_db):
    before = mm("show", "dune")
    assert "No date" in mm("date", "dune", "none")
    mm("undo", "dune")
    assert mm("show", "dune") == before


def test_failed_upgrade_changes_nothing(mm, old_db, monkeypatch):
    before = old_db.read_bytes()
    add_upgrades(monkeypatch, ADD_COLUMN, ("DELETE FROM notes", "SELECT * FROM missing"))
    assert "left as it was" in mm("list", code=1)
    assert old_db.read_bytes() == before
    assert list(old_db.parent.iterdir()) == [old_db]


def test_upgrade_that_orphans_rows_is_refused(mm, old_db, monkeypatch):
    before = old_db.read_bytes()
    add_upgrades(monkeypatch, ("DELETE FROM media WHERE title = 'Dune'",))
    assert "left as it was" in mm("list", code=1)
    assert old_db.read_bytes() == before


def test_upgrade_runs_only_the_missing_steps(mm, old_db, monkeypatch):
    mm("list")
    add_upgrades(monkeypatch, ADD_COLUMN)
    mm("list")
    assert read(old_db, "SELECT extra FROM media WHERE title = 'Severance'") == [(None,)]


def test_upgrade_keeps_an_earlier_backup(mm, old_db):
    earlier = old_db.with_name("media.db.v1.bak")
    earlier.write_text("earlier")
    mm("list")
    assert earlier.read_text() == "earlier"
    assert old_db.with_name("media.db.v1.2.bak").exists()


def test_new_and_upgraded_databases_have_the_same_tables(mm, old_db, tmp_path, monkeypatch):
    def schema(path):
        names = read(path, "SELECT type, name, tbl_name FROM sqlite_master")
        details = {}
        for kind, name, _ in names:
            if kind == "table":
                columns = {column[1:] for column in read(path, f"PRAGMA table_info({name})")}
                details[name] = columns, read(path, f"PRAGMA foreign_key_list({name})")
            else:
                details[name] = [row[2] for row in read(path, f"PRAGMA index_info({name})")]
        return set(names), details

    mm("list")
    new_db = tmp_path / "new.db"
    monkeypatch.setenv("MEDIA_MEMORY_DB", str(new_db))
    mm("list")
    assert schema(new_db) == schema(old_db)
    assert read(new_db, "PRAGMA user_version") == read(old_db, "PRAGMA user_version")
    assert not list(tmp_path.glob("*.bak"))
