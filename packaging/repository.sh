#!/bin/sh
# Sign the .rpm files in a folder and turn the folder into a DNF and Zypper repository.
# Usage: packaging/repository.sh FOLDER URL, where URL is where the folder will be served.
# RPM_SIGNING_KEY must hold the armored private key, without a passphrase.
# Needs gpg, rpmsign and createrepo_c.
set -eu
: "${RPM_SIGNING_KEY:?is not set}"
folder=$1
url=$2

GNUPGHOME=$(mktemp -d)
export GNUPGHOME
trap 'gpgconf --kill all; rm -rf "$GNUPGHOME"' EXIT
printf '%s\n' "$RPM_SIGNING_KEY" | gpg --batch --quiet --import
key=$(gpg --batch --list-secret-keys --with-colons | awk -F: '$1 == "fpr" { print $10; exit }')

# Ubuntu's rpm looks for gpg2, which Ubuntu does not have.
rpmsign --define "__gpg $(command -v gpg)" --define "_gpg_name $key" --addsign "$folder"/*.rpm
createrepo_c --quiet "$folder"
gpg --batch --yes --local-user "$key" --armor --detach-sign "$folder/repodata/repomd.xml"
gpg --batch --yes --armor --output "$folder/media-memory.asc" --export "$key"

cat > "$folder/media-memory.repo" <<REPO
[media-memory]
name=Media Memory
baseurl=$url
enabled=1
gpgcheck=1
repo_gpgcheck=1
gpgkey=$url/media-memory.asc
REPO
