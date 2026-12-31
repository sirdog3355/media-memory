#!/bin/sh
# Update from an older version through a signed repository, in containers of real distributions.
# Usage: packaging/test-repository.sh IMAGE..., for example: packaging/test-repository.sh fedora:latest
# Run packaging/build.sh first. Needs what packaging/repository.sh needs, and nfpm.
set -eu
cd "$(dirname "$0")/.."

work=$(mktemp -d)
trap 'GNUPGHOME="$work/gnupg" gpgconf --kill all; rm -rf "$work"' EXIT
mkdir -m 700 "$work/gnupg"
mkdir "$work/old" "$work/new"

# A throwaway key, so that this also runs without access to the real one.
GNUPGHOME="$work/gnupg" gpg --batch --quiet --passphrase '' --quick-generate-key test rsa4096 sign never
RPM_SIGNING_KEY=$(GNUPGHOME="$work/gnupg" gpg --batch --armor --export-secret-keys)
export RPM_SIGNING_KEY

# The same program, packaged as an older version.
ARCH=$(uname -m) VERSION=0.0.1 nfpm package --config packaging/nfpm.yaml --packager rpm --target "$work/old/"
cp "$work"/old/*.rpm dist/*.rpm "$work/new/"
packaging/repository.sh "$work/old" file:///repo
packaging/repository.sh "$work/new" file:///repo
version=$(uv version --short)

for image; do
    case "$image" in
        *fedora*|*rocky*) add='cp /repo/media-memory.repo /etc/yum.repos.d/'
                          install='dnf install -y media-memory'
                          update='dnf upgrade -y --refresh media-memory' ;;
        *opensuse*)       add='zypper -n addrepo /repo/media-memory.repo'
                          install='zypper -n --gpg-auto-import-keys install media-memory'
                          update='zypper -n refresh --force media-memory && zypper -n update media-memory' ;;
        *) echo "Unknown image: $image" >&2; exit 1 ;;
    esac
    docker run --rm -v "$work/old:/old:ro" -v "$work/new:/new:ro" "$image" sh -euc "
        try() { sh -euc \"\$1\" >/tmp/log 2>&1 || { cat /tmp/log; exit 1; }; }
        cp -r /old /repo
        try '$add'
        try '$install'
        rpm -q --qf '%{version}\n' media-memory | grep -Fx 0.0.1
        rm -r /repo
        cp -r /new /repo
        try '$update'
        rpm -q --qf '%{version}\n' media-memory | grep -Fx '$version'
        mm --version
    "
    echo "ok: updated on $image"
done
