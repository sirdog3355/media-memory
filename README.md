<p align="center">
  <img src="assets/icon.svg" width="200" height="200" alt="Media Memory logo">
</p>

<h1 align="center">Media Memory</h1>

<p align="center">
  <a href="https://www.python.org/downloads/"><img src="https://img.shields.io/badge/python-3.11+-blue?logo=python" alt="Python 3.11+"></a>
  <a href="https://typer.tiangolo.com/"><img src="https://img.shields.io/badge/typer-0.35+-blueviolet?logo=typer" alt="Typer 0.35+"></a>
  <a href="https://www.aihonestybadge.com"><img src="https://www.aihonestybadge.com/badges/ai-generated-small.svg" alt="AI Generated"></a>
</p>
<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-green" alt="License: MIT"></a>
  <a href="CHANGELOG.md"><img src="https://img.shields.io/github/v/release/sirdog3355/media-memory?include_prereleases&label=version&color=blue" alt="Current version"></a>
  <a href="https://github.com/sirdog3355/media-memory/issues"><img src="https://img.shields.io/github/issues/sirdog3355/media-memory?color=blue" alt="Open issues"></a>
</p>
<br>

## About

> [!WARNING]
> Media Memory is predominantly AI-generated software. The maintainer chooses its features, sets its requirements and decides what to release. The maintainer is familiar with little or none of the source code and has not independently reviewed it all.
>
> Automated tests and AI-assisted code reviews help catch problems, but neither guarantees that the software is correct or secure. Use it with appropriate caution and keep your own backups.

A command-line tool that answers one question: **where was I?** It keeps your place in TV shows, anime, movies, manga, comics and books, and remembers when you last touched each one.

```
$ mm next severance
Severance · Season 2, Episode 5

$ mm show severance
Severance · TV · Active
Season 2, Episode 5
Last interaction on December 28, 2026 (3 days ago)

Notes
#12  December 20, 2026 (11 days ago) · Season 2, Episode 4
Rewatch the ending before continuing
```

## Install

Media Memory runs on Linux.

### Debian, Ubuntu, Mint

Add the repository once, then install:

```
sudo wget -qO /etc/apt/sources.list.d/media-memory.sources https://sirdog3355.github.io/media-memory/deb/media-memory.sources
sudo apt update
sudo apt install media-memory
```

New versions then arrive with `sudo apt update` and `sudo apt upgrade`, like the rest of your system. This needs Debian 12, Ubuntu 22.04, Mint 21 or newer.

### Fedora, RHEL, Rocky

Add the repository once, then install:

```
sudo curl -fsSLo /etc/yum.repos.d/media-memory.repo https://sirdog3355.github.io/media-memory/rpm/media-memory.repo
sudo dnf install media-memory
```

New versions then arrive with `sudo dnf upgrade`, like the rest of your system.

### openSUSE

```
sudo zypper addrepo https://sirdog3355.github.io/media-memory/rpm/media-memory.repo
sudo zypper install media-memory
```

New versions then arrive with `sudo zypper update`.

### Arch, Manjaro

Download the package from the newest release on the [releases page](https://github.com/sirdog3355/media-memory/releases), then install it from the folder you saved it in. It comes in a 64-bit Intel/AMD version (`x86_64`) and an ARM version (`aarch64`).

```
sudo pacman -U ./media-memory-*.pkg.tar.zst
```

The Arch package is not signed. To update, download and install the newer package.

### Other distributions

Install [uv](https://docs.astral.sh/uv/getting-started/installation/) and [Git](https://git-scm.com/downloads), then run:

```
uv tool install git+https://github.com/sirdog3355/media-memory
```

## Use

| Command | What it does |
|---|---|
| `mm` | Show what you are in the middle of |
| `mm add "Severance" --type tv` | Add a title. Types: `tv`, `anime`, `movie`, `manga`, `comic`, `book` |
| `mm add "Tulsa King" --type tv -s 4 -e 1 --date yesterday` | Add a title you last watched or read on another day |
| `mm next severance` | Move to the next episode, chapter or issue |
| `mm next berserk 3` | Move forward three |
| `mm next severance --season` | Start the next season (`--volume` for manga and comics) |
| `mm at dune --chapter 14 --page 212` | Set exactly where you are |
| `mm at "blade runner" --time 1:12:30` | Save your place in a movie |
| `mm at dune --clear` | Go back to not started, with the status `planned`. Notes and metadata stay |
| `mm done dune` | Mark as finished. Add `--on today` or another day to change the date too |
| `mm date dune 2026-12-29` | Change when you finished it, or last touched it |
| `mm date dune --clear` | Remove the date, such as when you no longer know it |
| `mm status dune paused` | Set to `planned`, `active`, `paused`, `done` or `dropped` |
| `mm meta dune --creator "Frank Herbert" --released 1965` | Record [facts about a title](#metadata) |
| `mm show dune` | Show one title with its metadata, groups and notes |
| `mm list` | List everything by title. Filter with `--type` and `--status`, or change the order with `--sort`: `title`, `recent`, `added`, `type`, `status` |
| `mm search dune` | Search titles, foreign titles, creators and notes |
| `mm undo` | Take back the last progress, status or date change |
| `mm history` | Show [what changed](#history) in the last 7 days. Add a title, such as `mm history dune`, to see only its changes |
| `mm rename dune "Dune Messiah"` | Change a title |
| `mm delete dune` | Delete a title and its notes |
| `mm config` | Show or change your [settings](#settings) |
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

### Groups

A group holds titles that belong together, of any type. A title can be in several groups, and the order is optional.

| Command | What it does |
|---|---|
| `mm group create "The Inheritance Cycle" book:eragon eldest` | Make a group. You can leave out the titles and add them later |
| `mm group add inheritance brisingr movie:eragon` | Put titles in a group. If it has an order, they go at the end |
| `mm group order inheritance book:eragon eldest brisingr` | Set the order. Titles you leave out follow the ones you name. `--clear` removes the order |
| `mm group show inheritance` | Show the titles in a group |
| `mm group list` | List your groups |
| `mm group remove inheritance movie:eragon` | Take titles out of a group |
| `mm group rename inheritance "Eragon books"` | Change a group's name |
| `mm group delete inheritance` | Delete a group. Its titles stay |

### Metadata

All of it is optional. Use these options with `mm add` or `mm meta`:

| Option | What it is |
|---|---|
| `--creator "Frank Herbert"` | Who made it, such as the author or director |
| `--released 1965-08-01` | When it came out. `1965-08` or `1965` is fine too, and so is a future date |
| `--foreign-title "君の名は。"` | Its title in another language. You still find it by its main title |
| `--isbn 978-0-441-01359-3` | Books, manga and comics only |

`mm meta dune` shows what is set. To clear something, give it empty text, such as `--creator ""`. To clear all of it, use `mm meta dune --clear`.

### History

If you change something by accident, `mm history` shows what it was before. It covers titles, notes and groups, including deleted ones, with the newest change at the bottom:

```
$ mm history dune
Dune (Book)  changed December 31, 2026 (today) at 14:32
Date: December 20, 2026 (11 days ago) -> December 31, 2026 (today)
```

Changes are logged for 7 days, in the same file as [your data](#your-data). To turn this off, run `mm config history off`. Changes already logged still go away after 7 days.

### Settings

`mm config` lists your settings. They are saved in the same file as [your data](#your-data).

| Setting | Choices | What it does |
|---|---|---|
| `dates` | `short` (default), `precise` | Show relative dates rounded down, such as `1 year ago`, or in full, such as `1 year, 2 months, 5 days ago` |
| `finish-date` | `keep` (default), `today` | Keep a title's date when you mark it `done` or `dropped`, or change it to today. `mm done --on` works with either |
| `history` | `on` (default), `off` | Log changes for [`mm history`](#history) |

To change one, give its name and the new value, such as `mm config dates precise`. To go back to the default, use `mm config dates --reset`.

### Good to know

- Dates can be `2026-12-29`, `today`, `yesterday`, `"2 days ago"`, or `none` for no date. The next change to your progress sets a date again.
- "Last interaction" changes when your progress does, or when you set it with `mm date`, `mm done --on` or `mm add --date`. Changing only the status keeps the date. Notes keep their own dates.
- Moving a book to a new chapter clears its page. Books tracked only by page use `mm at`, not `mm next`.

## Your data

Everything is in one SQLite file, `~/.local/share/media-memory/media.db`. Set `MEDIA_MEMORY_DB` to use a different file.

When a new version of Media Memory needs to change this file, it does so by itself the next time you run `mm`. It first saves a copy of the old one next to it, such as `media.db.v1.bak`, which you can delete once everything looks right.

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

`packaging/build.sh` builds the Linux packages (it needs [nfpm](https://nfpm.goreleaser.com)), and `packaging/test.sh debian:12` tries one in Docker. `packaging/test-repository.sh fedora:latest` tries an update through a package repository.

To release, merge `dev` into `main` and push a tag such as `v0.5.0` on the merged commit. GitHub Actions takes the version from the tag, builds, tests and publishes the packages, and uses the `[Unreleased]` section of the changelog as the release notes. GitHub Actions also signs the RPMs and the APT and RPM repositories with the `RPM_SIGNING_KEY` secret, and publishes the repositories on GitHub Pages. Versions before 1.0.0 are marked as pre-releases. Installing from a Git checkout at a release tag gives the same version as the published packages. Untagged commits get a development version.

## License

[MIT License](LICENSE)

Created in [T3 Code](https://t3.codes).
