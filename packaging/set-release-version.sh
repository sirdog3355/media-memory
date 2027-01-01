#!/bin/bash
# Only run in a disposable build checkout. Never commit these changes.
set -eu
cd "$(dirname "$0")/.."

number='(0|[1-9][0-9]*)'
if [[ ! $1 =~ ^v$number\.$number\.$number$ ]]; then
    echo "Expected a release tag like v1.2.3, got $1" >&2
    exit 1
fi

uv lock --check
uv version --no-sync "${1#v}"
