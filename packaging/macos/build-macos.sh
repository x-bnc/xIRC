#!/usr/bin/env sh
# Genera xIRC.app y un .dmg en macOS. Requiere: python3 >= 3.10, requirements-dev.txt instalados.
set -eu
cd "$(dirname "$0")/../.."
python3 -m pip install -r requirements-dev.txt
QT_QPA_PLATFORM=offscreen python3 -m pytest -q
python3 -m PyInstaller --noconfirm packaging/pyinstaller/xirc.spec
hdiutil create -volname xIRC -srcfolder dist/xIRC.app -ov -format UDZO dist/xIRC-1.0.0.dmg
echo "Listo: dist/xIRC-1.0.0.dmg (sin firmar; firma con codesign/notarytool para distribuirlo)"
