#!/usr/bin/env sh
# Genera xIRC.app y un .dmg en macOS. Requiere: python3 >= 3.10, requirements-dev.txt instalados.
set -eu
cd "$(dirname "$0")/../.."
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' src/xirc/__init__.py)"
python3 -m pip install -r requirements-dev.txt
QT_QPA_PLATFORM=offscreen python3 -m pytest -q
python3 -m PyInstaller --noconfirm packaging/pyinstaller/xirc.spec
packaging/signing/sign-macos.sh app dist/xIRC.app
hdiutil create -volname xIRC -srcfolder dist/xIRC.app -ov -format UDZO "dist/xIRC-$VERSION.dmg"
packaging/signing/sign-macos.sh dmg "dist/xIRC-$VERSION.dmg"
echo "Listo: dist/xIRC-$VERSION.dmg (firmado y notarizado si MACOS_CERT_P12_BASE64 y los demás datos están definidos)"
