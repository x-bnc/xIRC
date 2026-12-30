#!/usr/bin/env sh
# Uninstalls xIRC installed with install.sh.
#   ./uninstall.sh          removes the program; your settings, history and logs are kept
#   ./uninstall.sh --purge  also deletes your settings, chat history, logs and the passwords xIRC saved
#                           in the system's password store (it lists them and asks first)
set -eu
PREFIX="${XIRC_PREFIX:-$HOME/.local/share/xirc}"
BIN_DIR="${XIRC_BIN_DIR:-$HOME/.local/bin}"
case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in es*) ES=1 ;; *) ES=0 ;; esac
say() { if [ "$ES" = 1 ]; then echo "$2"; else echo "$1"; fi; }

PURGE=0
for arg in "$@"; do
  case "$arg" in
    --purge) PURGE=1 ;;
    -h|--help) sed -n '2,5p' "$0" | sed 's/^# \{0,1\}//'; exit 0 ;;
    *) say "Unknown option: $arg (use --purge or --help)" "Opción desconocida: $arg (usa --purge o --help)" >&2; exit 2 ;;
  esac
done

if [ "$PURGE" = 1 ]; then
  if [ -x "$PREFIX/venv/bin/xirc" ]; then
    # xirc --purge deletes the saved passwords from the keyring too, so it runs before the program is removed
    if ! "$PREFIX/venv/bin/xirc" --purge; then
      say "Nothing was uninstalled: your data was not deleted." "No se ha desinstalado nada: tus datos no se han borrado."
      exit 1
    fi
  else
    say "xIRC's environment is missing: deleting the folders; saved passwords may remain in the keyring." \
        "Falta el entorno de xIRC: se borran las carpetas; puede que queden contraseñas en el almacén del sistema."
    rm -rf "${XDG_CONFIG_HOME:-$HOME/.config}/xirc" "${XDG_STATE_HOME:-$HOME/.local/state}/xirc" \
           "$HOME/.local/share/xirc/logs" "$HOME/Library/Application Support/xirc" "$HOME/Library/Logs/xirc"
    if command -v secret-tool >/dev/null 2>&1; then secret-tool clear service xirc 2>/dev/null || true; fi
  fi
fi

rm -rf "$PREFIX/venv"
rm -f "$BIN_DIR/xirc" "$HOME/.local/share/applications/xirc.desktop"
for size in 16 24 32 48 64 128 256 512; do rm -f "$HOME/.local/share/icons/hicolor/${size}x${size}/apps/xirc.png"; done
DESKTOP_DIR="$(xdg-user-dir DESKTOP 2>/dev/null || true)"; [ -n "$DESKTOP_DIR" ] || DESKTOP_DIR="$HOME/Desktop"
rm -f "$DESKTOP_DIR/xirc.desktop"
rm -rf "$HOME/Applications/xIRC.app"
rmdir "$PREFIX" 2>/dev/null || true
if [ "$PURGE" = 1 ]; then
  say "xIRC uninstalled, with your settings, history, logs and saved passwords." \
      "xIRC desinstalado, junto con tu configuración, historial, registros y contraseñas guardadas."
else
  say "xIRC uninstalled. Your settings are still in ~/.config/xirc and your history and logs in ~/.local/share/xirc (./uninstall.sh --purge deletes them)." \
      "xIRC desinstalado. Tu configuración sigue en ~/.config/xirc y tu historial y registros en ~/.local/share/xirc (./uninstall.sh --purge los borra)."
fi
