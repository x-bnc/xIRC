#!/usr/bin/env sh
# Publish signed .deb packages as an APT repository (static files you can host anywhere, e.g. GitHub Pages).
# Requires: reprepro, a GPG key.  Usage: GPG_KEY=<key id> sh packaging/apt/publish-apt-repo.sh dist/*.deb
# Users then add:  echo "deb [signed-by=/usr/share/keyrings/xirc.gpg] https://<host>/apt stable main" |
#                  sudo tee /etc/apt/sources.list.d/xirc.list
set -eu
: "${GPG_KEY:?Define GPG_KEY con el identificador de tu clave GPG}"
REPO="${REPO_DIR:-dist/apt}"
mkdir -p "$REPO/conf"
cat > "$REPO/conf/distributions" <<CONF
Origin: xIRC
Label: xIRC
Codename: stable
Architectures: amd64 arm64
Components: main
Description: Paquetes de xIRC
SignWith: $GPG_KEY
CONF
for deb in "$@"; do reprepro -b "$REPO" includedeb stable "$deb"; done
gpg --export "$GPG_KEY" > "$REPO/xirc.gpg"
echo "Repositorio listo en $REPO (publica esa carpeta)"
