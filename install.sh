#!/usr/bin/env sh
# Instalador de xIRC para Linux y macOS (usuario actual, sin privilegios de root).
# Crea un entorno virtual aislado, instala xIRC y añade un lanzador.
set -eu

PREFIX="${XIRC_PREFIX:-$HOME/.local/share/xirc}"
BIN_DIR="${XIRC_BIN_DIR:-$HOME/.local/bin}"
PYTHON="${PYTHON:-python3}"
HERE="$(cd "$(dirname "$0")" && pwd)"

if ! command -v "$PYTHON" >/dev/null 2>&1; then
  echo "Error: no se encuentra $PYTHON. Instala Python 3.10 o superior." >&2
  exit 1
fi
"$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' || {
  echo "Error: xIRC necesita Python 3.10 o superior." >&2; exit 1; }
"$PYTHON" -c 'import venv' 2>/dev/null || {
  echo "Error: falta el módulo venv (en Debian/Ubuntu: sudo apt install python3-venv)." >&2; exit 1; }

echo "→ Creando entorno en $PREFIX/venv"
mkdir -p "$PREFIX" "$BIN_DIR"
"$PYTHON" -m venv "$PREFIX/venv"
"$PREFIX/venv/bin/python" -m pip install --upgrade pip >/dev/null

WHEEL="$(ls "$HERE"/dist/xirc-*.whl 2>/dev/null | head -n 1 || true)"
echo "→ Instalando dependencias"
"$PREFIX/venv/bin/python" -m pip install -r "$HERE/requirements.txt"
if [ -n "$WHEEL" ]; then
  echo "→ Instalando $WHEEL"
  "$PREFIX/venv/bin/python" -m pip install --no-deps --force-reinstall "$WHEEL"
else
  echo "→ Instalando desde el código fuente"
  "$PREFIX/venv/bin/python" -m pip install --no-deps --force-reinstall "$HERE"
fi

cat > "$BIN_DIR/xirc" <<LAUNCH
#!/usr/bin/env sh
exec "$PREFIX/venv/bin/xirc" "\$@"
LAUNCH
chmod 755 "$BIN_DIR/xirc"

if [ "$(uname -s)" = "Linux" ]; then
  APPS="$HOME/.local/share/applications"
  mkdir -p "$APPS"
  for size in 16 24 32 48 64 128 256 512; do
    dir="$HOME/.local/share/icons/hicolor/${size}x${size}/apps"
    mkdir -p "$dir"
    cp "$HERE/packaging/icons/xirc-$size.png" "$dir/xirc.png"
  done
  DESKTOP_FILE="$APPS/xirc.desktop"
  sed -e "s|^Exec=.*|Exec=\"$PREFIX/venv/bin/xirc-gui\" %u|" \
      -e "s|^Icon=.*|Icon=$HOME/.local/share/icons/hicolor/256x256/apps/xirc.png|" \
      "$HERE/packaging/linux/xirc.desktop" > "$DESKTOP_FILE"
  chmod 755 "$DESKTOP_FILE"
  command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database "$APPS" >/dev/null 2>&1 || true
  command -v gtk-update-icon-cache >/dev/null 2>&1 && \
    gtk-update-icon-cache -f -t "$HOME/.local/share/icons/hicolor" >/dev/null 2>&1 || true
  # Desktop icon (double click to open). Skipped with XIRC_NO_DESKTOP_ICON=1.
  if [ "${XIRC_NO_DESKTOP_ICON:-0}" != "1" ]; then
    DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || true)"
    if [ -z "$DESKTOP_DIR" ] || [ "$DESKTOP_DIR" = "$HOME" ]; then
      DESKTOP_DIR="$HOME/Desktop"
      [ -d "$HOME/Escritorio" ] && DESKTOP_DIR="$HOME/Escritorio"
    fi
    if [ -d "$DESKTOP_DIR" ]; then
      cp "$DESKTOP_FILE" "$DESKTOP_DIR/xirc.desktop"
      chmod 755 "$DESKTOP_DIR/xirc.desktop"
      # GNOME/Ubuntu: mark the launcher as trusted so it opens with a double click
      command -v gio >/dev/null 2>&1 && gio set "$DESKTOP_DIR/xirc.desktop" metadata::trusted true >/dev/null 2>&1 || true
      echo "→ Icono creado en el escritorio: $DESKTOP_DIR/xirc.desktop"
    fi
  fi
fi

if [ "$(uname -s)" = "Darwin" ]; then
  APP="$HOME/Applications/xIRC.app"
  mkdir -p "$APP/Contents/MacOS" "$APP/Contents/Resources"
  cat > "$APP/Contents/MacOS/xirc" <<MACLAUNCH
#!/bin/sh
exec "$PREFIX/venv/bin/xirc-gui" "\$@"
MACLAUNCH
  chmod 755 "$APP/Contents/MacOS/xirc"
  cp "$HERE/packaging/icons/xirc.icns" "$APP/Contents/Resources/xirc.icns"
  cat > "$APP/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>CFBundleName</key><string>xIRC</string>
  <key>CFBundleIdentifier</key><string>org.xbnc.xirc</string>
  <key>CFBundleExecutable</key><string>xirc</string>
  <key>CFBundleIconFile</key><string>xirc</string>
  <key>CFBundleShortVersionString</key><string>1.0.0</string>
  <key>CFBundlePackageType</key><string>APPL</string>
  <key>NSHighResolutionCapable</key><true/>
</dict></plist>
PLIST
  echo "→ Aplicación creada: $APP (ábrela desde Launchpad o Finder)"
fi

echo
echo "✔ xIRC instalado. Ábrelo desde el menú de aplicaciones, el icono del escritorio o con:  $BIN_DIR/xirc"
case ":$PATH:" in *":$BIN_DIR:"*) ;; *) echo "  (añade $BIN_DIR a tu PATH para usar simplemente «xirc»)";; esac
