#!/bin/sh
# Install a package from dist/ in a container of a real distribution and try it.
# Usage: packaging/test.sh IMAGE, for example: packaging/test.sh debian:12
set -eu
cd "$(dirname "$0")/.."

case "$1" in
    *debian*|*ubuntu*) install='apt-get update -qq && apt-get install -y -qq /dist/*.deb'
                       remove='apt-get remove -y -qq media-memory' ;;
    *fedora*|*rocky*)  install='dnf install -y -q --nogpgcheck /dist/*.rpm'
                       remove='dnf remove -y -q media-memory' ;;
    *opensuse*)        install='zypper -nq install --allow-unsigned-rpm /dist/*.rpm'
                       remove='zypper -nq remove media-memory' ;;
    *archlinux*)       install='pacman -Sy --noconfirm >/dev/null && pacman -U --noconfirm /dist/*.pkg.tar.zst'
                       remove='pacman -R --noconfirm media-memory' ;;
    *) echo "Unknown image: $1" >&2; exit 1 ;;
esac

expected=$(uv run --locked --no-dev mm --version)
docker run --rm -v "$PWD/dist:/dist:ro" "$1" sh -euc "
    export DEBIAN_FRONTEND=noninteractive
    ($install) >/tmp/log 2>&1 || { cat /tmp/log; exit 1; }
    mm --version | grep -Fx '$expected'
    media-memory --version | grep -Fx '$expected'
    mm add Pokémon --type anime --episode 4
    mm next pokemon | grep 'Episode 5'
    printf '#!/bin/sh\necho \"libs=\$LD_LIBRARY_PATH.\" > \"\$1\"\n' > /tmp/editor
    chmod +x /tmp/editor
    EDITOR=/tmp/editor mm note add pokemon | grep 'libs=\.'
    mm show pokemon
    ($remove) >/tmp/log 2>&1 || { cat /tmp/log; exit 1; }
    for path in /usr/bin/mm /usr/bin/media-memory /usr/lib/media-memory; do
        if [ -e \$path ] || [ -L \$path ]; then echo \"left behind: \$path\"; exit 1; fi
    done
"
echo "ok: $1"
