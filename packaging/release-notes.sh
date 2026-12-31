#!/bin/sh
# Print the release notes for a version, taken from its section of CHANGELOG.md.
# Usage: packaging/release-notes.sh VERSION, for example: packaging/release-notes.sh 0.1.0
set -eu
cd "$(dirname "$0")/.."

heading="## [$1] - "
released=$(awk -v h="$heading" 'index($0, h) == 1 { print substr($0, length(h) + 1); exit }' CHANGELOG.md)
if [ -z "$released" ]; then
    echo "CHANGELOG.md has no heading like: ${heading}2026-12-31" >&2
    exit 1
fi

LC_ALL=C date -d "$released" '+%B %-d, %Y'
echo
# Stop at the next version, or at the links that end the file. GitHub links #123 by itself.
awk -v h="$heading" '
    index($0, h) == 1 { found = 1; next }
    found && (/^## / || /^\[[^]]*\]: /) { exit }
    found
' CHANGELOG.md | sed -E 's/\[(#[0-9]+)\]\([^)]*\)/\1/g'
echo "To install, see the [instructions](https://github.com/sirdog3355/media-memory/blob/v$1/README.md#install)."
