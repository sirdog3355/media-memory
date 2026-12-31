<img src="assets/icon.svg" width="64" height="64" alt="">

# Media Memory

A command-line tool that answers one question: **where was I?** It keeps your place in TV shows, anime, movies, manga, comics and books, and remembers when you last touched each one.

```
$ mm next severance
Severance · Season 2, Episode 5

$ mm show severance
Severance · TV · Active
Season 2, Episode 5
Last interaction: December 28, 2026 (3 days ago)

Notes
#12  December 20, 2026 (11 days ago) · Season 2, Episode 4
Rewatch the ending before continuing
```

## Install

You need [uv](https://docs.astral.sh/uv/) and a copy of this repository. From inside it, run:

```
uv tool install .
```

## Use

| Command | What it does |
|---|---|
| `mm` | Show what you are in the middle of |
| `mm add "Severance" --type tv` | Add a title. Types: `tv`, `anime`, `movie`, `manga`, `comic`, `book` |
| `mm next severance` | Move to the next episode, chapter or issue |
| `mm next berserk 3` | Move forward three |
| `mm next severance --season` | Start the next season (`--volume` for manga and comics) |
| `mm at dune --chapter 14 --page 212` | Set exactly where you are |
| `mm at "blade runner" --time 1:12:30` | Save your place in a movie |
| `mm done dune` | Mark as finished. Add `--on yesterday` if it was another day |
| `mm date dune 2026-12-29` | Change when you finished it, or last touched it |
| `mm status dune paused` | Set to `planned`, `active`, `paused`, `done` or `dropped` |
| `mm show dune` | Show one title with its notes |
| `mm list` | List everything. Filter with `--type` and `--status` |
| `mm search dune` | Search titles and notes |
| `mm undo` | Take back the last progress, status or date change |
| `mm rename dune "Dune Messiah"` | Change a title |
| `mm delete dune` | Delete a title and its notes |
| `mm export --format csv` | Export as JSON (the default) or CSV |

You only need to type part of a title. If a book and a movie share a name, use `book:dune` or `movie:dune`.

### Notes

Each note is stamped with where you were when you wrote it.

| Command | What it does |
|---|---|
| `mm note add dune "Who is Irulan?"` | Add a note. Leave out the text to use your editor |
| `mm note list dune` | Read the notes on a title |
| `mm note edit 12` | Edit note #12 in your editor, or give the new text |
| `mm note delete 12` | Delete note #12 |

### Good to know

- Dates can be `2026-12-29`, `today`, `yesterday` or `"2 days ago"`.
- "Last interaction" changes when your progress or status does, or when you set it with `mm date`. Notes keep their own dates.
- Moving a book to a new chapter clears its page. Books tracked only by page use `mm at`, not `mm next`.

## Your data

Everything is in one SQLite file, `~/.local/share/media-memory/media.db`. Set `MEDIA_MEMORY_DB` to use a different file.

Do not put that file in a Syncthing or Dropbox folder. If two machines change it before syncing, one set of changes is lost. Syncing between machines may come in a later version.

## Develop

```
uv sync
uv run mm
uv run pytest
uv run ruff check
uv run ruff format
```

`uv run mm` uses your real data unless you set `MEDIA_MEMORY_DB`.

## License

[GNU Affero General Public License v3.0](LICENSE) (`AGPL-3.0-only`).

Created in [T3 Code](https://t3.codes).
