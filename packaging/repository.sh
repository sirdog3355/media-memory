#!/bin/sh
# Turn a folder into signed package repositories: FOLDER/rpm for DNF and Zypper, FOLDER/deb for APT.
# Put the packages in FOLDER/rpm and FOLDER/deb/pool first.
# Usage: packaging/repository.sh FOLDER URL, where URL is where the folder will be served.
# RPM_SIGNING_KEY must hold the armored private key, without a passphrase.
# Needs gpg, rpmsign, createrepo_c and apt-ftparchive.
set -eu
: "${RPM_SIGNING_KEY:?is not set}"
rpm=$1/rpm
deb=$1/deb
url=$2

GNUPGHOME=$(mktemp -d)
export GNUPGHOME
trap 'gpgconf --kill all; rm -rf "$GNUPGHOME"' EXIT
printf '%s\n' "$RPM_SIGNING_KEY" | gpg --batch --quiet --import
key=$(gpg --batch --list-secret-keys --with-colons | awk -F: '$1 == "fpr" { print $10; exit }')

# Ubuntu's rpm looks for gpg2, which Ubuntu does not have.
rpmsign --define "__gpg $(command -v gpg)" --define "_gpg_name $key" --addsign "$rpm"/*.rpm
createrepo_c --quiet "$rpm"
gpg --batch --yes --local-user "$key" --armor --detach-sign "$rpm/repodata/repomd.xml"
gpg --batch --yes --armor --output "$rpm/media-memory.asc" --export "$key"

cat > "$rpm/media-memory.repo" <<REPO
[media-memory]
name=Media Memory
baseurl=$url/rpm
enabled=1
gpgcheck=1
repo_gpgcheck=1
gpgkey=$url/rpm/media-memory.asc
REPO

# APT checks the signed index, which holds the checksum of every package.
(
    cd "$deb"
    for arch in amd64 arm64; do
        mkdir -p "dists/stable/main/binary-$arch"
        apt-ftparchive --arch "$arch" packages pool > "dists/stable/main/binary-$arch/Packages"
        gzip -9kf "dists/stable/main/binary-$arch/Packages"
    done
    rm -f dists/stable/Release dists/stable/InRelease
    apt-ftparchive \
        -o APT::FTPArchive::Release::Origin="Media Memory" \
        -o APT::FTPArchive::Release::Label="Media Memory" \
        -o APT::FTPArchive::Release::Suite=stable \
        -o APT::FTPArchive::Release::Codename=stable \
        -o APT::FTPArchive::Release::Components=main \
        -o APT::FTPArchive::Release::Architectures="amd64 arm64" \
        release dists/stable > "$GNUPGHOME/Release"
    mv "$GNUPGHOME/Release" dists/stable/Release
    gpg --batch --yes --local-user "$key" --clearsign --output dists/stable/InRelease dists/stable/Release
)

# The key goes inside the file, so that adding the repository takes one download.
{
    cat <<REPO
Types: deb
URIs: $url/deb
Suites: stable
Components: main
Signed-By:
REPO
    gpg --batch --armor --export "$key" | sed 's/^$/./; s/^/ /'
} > "$deb/media-memory.sources"
