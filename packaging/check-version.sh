#!/bin/sh
# Check that the version is not released yet and that the changelog has a section for it.
# Usage: packaging/check-version.sh
set -eu
cd "$(dirname "$0")/.."

version=$(sed -n 's/^version = "\(.*\)"$/\1/p' pyproject.toml)
tags=$(git ls-remote --tags origin "refs/tags/v$version")
if [ -n "$tags" ]; then
    echo "Version $version is already released. Start the next one, see Releases in AGENTS.md." >&2
    exit 1
fi
packaging/release-notes.sh "$version" > /dev/null
echo "Version $version is ready to release."
