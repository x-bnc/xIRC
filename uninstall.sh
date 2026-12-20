#!/usr/bin/env sh
# Desinstala xIRC instalado con install.sh. La configuración y los registros se conservan.
set -eu
PREFIX="${XIRC_PREFIX:-$HOME/.local/share/xirc}"
BIN_DIR="${XIRC_BIN_DIR:-$HOME/.local/bin}"
rm -rf "$PREFIX/venv"
rm -f "$BIN_DIR/xirc" "$HOME/.local/share/applications/xirc.desktop"
for size in 16 24 32 48 64 128 256 512; do rm -f "$HOME/.local/share/icons/hicolor/${size}x${size}/apps/xirc.png"; done
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || true)"; [ -n "$DESKTOP_DIR" ] || DESKTOP_DIR="$HOME/Desktop"
rm -f "$DESKTOP_DIR/xirc.desktop"
rm -rf "$HOME/Applications/xIRC.app"
rmdir "$PREFIX" 2>/dev/null || true
echo "xIRC desinstalado. Tu configuración sigue en ~/.config/xirc y tus registros en ~/.local/share/xirc/logs."
