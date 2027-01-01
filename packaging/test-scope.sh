#!/bin/sh
# Decide how much package testing a pull request needs, from its changed files on standard input.
# Usage: git diff --name-only --no-renames dev | packaging/test-scope.sh
# Prints "full" (every distribution), "quick" (one distribution) or "none".
set -eu

scope=none
while IFS= read -r file; do
    case "$file" in
        packaging/*|.github/workflows/packages.yml|pyproject.toml|uv.lock) scope=full ;;
        *.md|assets/*) ;;
        *) [ "$scope" = full ] || scope=quick ;;
    esac
done
echo "$scope"
