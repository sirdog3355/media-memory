#!/bin/bash
# Check that the installed source version matches the requested release tag.
set -eu
cd "$(dirname "$0")/.."

number='(0|[1-9][0-9]*)'
if [[ ! $1 =~ ^v$number\.$number\.$number$ ]]; then
    echo "Expected a release tag like v1.2.3, got $1" >&2
    exit 1
fi

actual=$(uv run --locked --no-dev mm --version)
if [[ $actual != "mm ${1#v}" ]]; then
    echo "Expected $1, got $actual" >&2
    exit 1
fi
