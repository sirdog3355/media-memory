#!/bin/sh
# Build the .deb, .rpm and Arch packages for this machine's architecture into dist/.
# Needs uv and nfpm (https://nfpm.goreleaser.com).
set -eu
cd "$(dirname "$0")/.."

case "$(uname -m)" in
    x86_64) ARCH=amd64 ;;
    aarch64) ARCH=arm64 ;;
    *) echo "Unsupported architecture: $(uname -m)" >&2; exit 1 ;;
esac

# uv's own Python runs on older distributions than the build machine's would.
# The metadata carries the version number and the licenses of the bundled libraries.
uv run --isolated --locked --no-default-groups --group package --managed-python --python 3.14 \
    pyinstaller --noconfirm --clean --log-level WARN \
    --name mm --recursive-copy-metadata media-memory --exclude-module setuptools \
    --distpath build/app --workpath build/work --specpath build \
    src/media_memory/__main__.py

# Copied from the build machine, it would need that machine's glibc or newer.
# The packages depend on the distribution's own copy instead.
rm -f build/app/mm/_internal/libgcc_s.so.1

# Package the version embedded in the executable.
banner=$(build/app/mm/mm --version)
VERSION=${banner#mm }
export ARCH VERSION
mkdir -p dist
for format in deb rpm archlinux; do
    nfpm package --config packaging/nfpm.yaml --packager "$format" --target dist/
done
