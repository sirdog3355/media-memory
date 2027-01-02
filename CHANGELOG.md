# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html). Before 1.0.0, minor versions may include breaking changes.

## [Unreleased]

### Features
- Go back to not started with `mm at dune --clear`, which also sets the status to `planned`. `mm date dune --clear` removes the date, and `mm meta dune --clear` removes all metadata.

### Changes
- Source installs and Linux packages now take their release version from the Git tag.
- Extend the MIT license copyright notice to cover 2026 and 2027.

## [0.4.0] - 2027-01-01

### Features
- Remove the date of a title with `mm date dune none`. `mm done --on` and `mm add --date` also accept `none`. ( PR [#36](https://github.com/sirdog3355/media-memory/pull/36) )
- See what changed in the last 7 days, with the values before and after, with `mm history`. It covers titles, notes and groups, including deleted ones. Use `mm config history off` to turn it off. ( PR [#38](https://github.com/sirdog3355/media-memory/pull/38) )
- Show and change your settings with `mm config`. They are saved in the database. ( PR [#40](https://github.com/sirdog3355/media-memory/pull/40) )

### Changes
- The date of a title only changes when you add it or your progress changes. `mm status` and `mm done` now keep it, so use `mm done --on today` to change it as you finish. Use `mm config finish-date today` to always use today's date for titles you mark `done` or `dropped`. ( PR [#37](https://github.com/sirdog3355/media-memory/pull/37) )
- `MEDIA_MEMORY_DATES` no longer does anything. Use `mm config dates precise` instead. ( PR [#40](https://github.com/sirdog3355/media-memory/pull/40) )

## [0.3.0] - 2026-12-31

### Features
- Group titles of any type, such as the books in a series, with `mm group`, and put them in order if you like. A title can be in several groups. ( PR [#31](https://github.com/sirdog3355/media-memory/pull/31) )
- Record the creator, release date, foreign title and ISBN of a title with `mm meta` or `mm add`. All are optional, and `mm search` also looks at creators and foreign titles. ( PR [#32](https://github.com/sirdog3355/media-memory/pull/32) )

### Changes
- Lists have a line between the column names and the titles. ( PR [#33](https://github.com/sirdog3355/media-memory/pull/33) )

### Miscellaneous
- Prepare for changes to the database format: an older database is upgraded by itself on the next `mm` command, after saving a copy next to it. ( PR [#29](https://github.com/sirdog3355/media-memory/pull/29) )

## [0.2.0] - 2026-12-31

### Features
- Add a title you last watched or read on an earlier day with `mm add --date`. ( PR [#16](https://github.com/sirdog3355/media-memory/pull/16) )
- Choose the order of `mm list` with `--sort`: `title`, `recent`, `added`, `type` or `status`. ( PR [#18](https://github.com/sirdog3355/media-memory/pull/18) )
- Show exact years, months and days in relative dates by setting `MEDIA_MEMORY_DATES=precise`. ( PR [#19](https://github.com/sirdog3355/media-memory/pull/19) )
- Update on Fedora, RHEL, Rocky and openSUSE with `dnf upgrade` or `zypper update`, from a signed package repository. ( PR [#22](https://github.com/sirdog3355/media-memory/pull/22) )
- Update on Debian, Ubuntu and Mint with `apt upgrade`, from a signed package repository. ( PR [#24](https://github.com/sirdog3355/media-memory/pull/24) )

### Changes
- `mm show` now says "Last interaction on" before the date, without a colon. ( PR [#15](https://github.com/sirdog3355/media-memory/pull/15) )
- Lists fit in narrower terminals: months are abbreviated, and only titles and positions wrap. ( PR [#20](https://github.com/sirdog3355/media-memory/pull/20) )
- `mm list` is sorted by title by default. Use `--sort recent` for the previous order, most recent interaction first. ( PR [#18](https://github.com/sirdog3355/media-memory/pull/18) )
- `mm show` no longer repeats "Watched" or "Finished" below a title already marked done. ( PR [#17](https://github.com/sirdog3355/media-memory/pull/17) )

### Known Issues
- The Arch package is not signed and does not update itself. To update, download and install the newer package.

## [0.1.0] - 2026-12-31
First version.

### Features
- Track TV, anime, movies, manga, comics and books.
- See when you last interacted with each title, and how long ago that was. Lists are sorted by this date.
- Change the date of your last interaction with `mm date`, or finish a title on an earlier day with `mm done --on`. ( PR [#2](https://github.com/sirdog3355/media-memory/pull/2) )
- Add, read, edit and delete notes.
- Search, undo, and export to JSON or CSV.
- Linux packages for Debian, Fedora, openSUSE, Arch and their relatives, on Intel/AMD and ARM. ( PR [#3](https://github.com/sirdog3355/media-memory/pull/3) )

### Known Issues
- The packages are not signed.
- The packages do not update themselves. To update, download and install the newer package.

[Unreleased]: https://github.com/sirdog3355/media-memory/compare/v0.4.0...dev
[0.4.0]: https://github.com/sirdog3355/media-memory/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/sirdog3355/media-memory/compare/v0.2.0...v0.3.0
[0.2.0]: https://github.com/sirdog3355/media-memory/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/sirdog3355/media-memory/releases/tag/v0.1.0
