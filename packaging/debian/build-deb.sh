#!/usr/bin/env sh
# Builds a self-contained .deb package (Debian 12+/Ubuntu 22.04+).
# xIRC and its Python dependencies are installed in /opt/xirc (an isolated virtual environment),
# because PySide6 6.x is not packaged in every Debian/Ubuntu version.
# Build requirements: python3 (>=3.10), python3-venv, dpkg-deb. Use the system Python (PYTHON=/usr/bin/python3)
# so that the package depends on a Python that the target system has.
set -eu
cd "$(dirname "$0")/../.."
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' src/xirc/__init__.py)"   # the one place the version lives
ARCH="$(dpkg --print-architecture)"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
PY="${PYTHON:-python3}"
[ -n "$(ls dist/xirc-$VERSION-*.whl 2>/dev/null)" ] || SKIP_TESTS=1 sh scripts/build.sh

"$PY" -m venv --copies "$STAGE/opt/xirc"
"$STAGE/opt/xirc/bin/python" -m pip install --no-cache-dir --upgrade pip     # Ubuntu 22.04 brings pip 22.0
"$STAGE/opt/xirc/bin/python" -m pip install --no-cache-dir -r requirements.txt
"$STAGE/opt/xirc/bin/python" -m pip install --no-cache-dir --no-deps dist/xirc-$VERSION-*.whl
# the venv was created in a temporary folder: fix the paths in its scripts
for f in "$STAGE"/opt/xirc/bin/*; do
  [ -f "$f" ] && sed -i "1s|^#!.*/python[0-9.]*$|#!/opt/xirc/bin/python3|" "$f" || true
done
sed -i "s|$STAGE/opt/xirc|/opt/xirc|g" "$STAGE/opt/xirc/bin/activate" "$STAGE/opt/xirc/pyvenv.cfg" 2>/dev/null || true

mkdir -p "$STAGE/usr/bin" "$STAGE/usr/share/applications" "$STAGE/usr/share/doc/xirc" "$STAGE/DEBIAN"
for size in 16 24 32 48 64 128 256 512; do
  install -Dm644 "packaging/icons/xirc-$size.png" "$STAGE/usr/share/icons/hicolor/${size}x${size}/apps/xirc.png"
done
ln -s /opt/xirc/bin/xirc "$STAGE/usr/bin/xirc"
cp packaging/linux/xirc.desktop "$STAGE/usr/share/applications/"
cp README.md CHANGELOG.md LICENSE "$STAGE/usr/share/doc/xirc/"
SIZE="$(du -sk "$STAGE" | cut -f1)"
PYVER="$("$PY" -c 'import sys;print(f"{sys.version_info[0]}.{sys.version_info[1]}")')"
cat > "$STAGE/DEBIAN/control" <<CTRL
Package: xirc
Version: $VERSION
Section: net
Priority: optional
Architecture: $ARCH
Installed-Size: $SIZE
Depends: python$PYVER, libgl1, libegl1, libxkbcommon0, libxkbcommon-x11-0, libfontconfig1, libdbus-1-3, libxcb-cursor0
Recommends: gnome-keyring | kwalletmanager
Maintainer: Luis P. (y2k) <https://github.com/x-bnc>
Homepage: https://irc.xbnc.org
Description: Modern IRC client for xBNC and any IRC network
 xIRC is a desktop IRC client with IRCv3, verified TLS, SASL, several
 networks at once and a modern Qt interface with dark and light themes.
CTRL
cat > "$STAGE/DEBIAN/postrm" <<'POSTRM'
#!/bin/sh
set -e
# removes the .pyc files created at run time
if [ "$1" = "remove" ] || [ "$1" = "purge" ]; then rm -rf /opt/xirc; fi
POSTRM
chmod 755 "$STAGE/DEBIAN/postrm"
mkdir -p dist
dpkg-deb --root-owner-group --build "$STAGE" "dist/xirc_${VERSION}_${ARCH}.deb"
echo "Package created: dist/xirc_${VERSION}_${ARCH}.deb"
