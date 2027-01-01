#!/usr/bin/env sh
# xIRC installer for Linux and macOS (current user, no root privileges).
# Creates an isolated virtual environment, installs xIRC and adds a launcher.
# Messages are in Spanish when the system language is Spanish, in English otherwise.
set -eu
DESKTOP_NOTE=""

# t "English text" "Spanish text"
case "${LC_ALL:-${LC_MESSAGES:-${LANG:-}}}" in es*) XIRC_ES=1 ;; *) XIRC_ES=0 ;; esac
t() { if [ "$XIRC_ES" = 1 ]; then printf '%s\n' "$2"; else printf '%s\n' "$1"; fi; }

PREFIX="${XIRC_PREFIX:-$HOME/.local/share/xirc}"
BIN_DIR="${XIRC_BIN_DIR:-$HOME/.local/bin}"
PYTHON="${PYTHON:-python3}"
HERE="$(cd "$(dirname "$0")" && pwd)"

# ---------------------------------------------------------------- progress bar
# The installer shows one bar with the step it is on; everything pip and the tools print goes to the log
# ($PREFIX/install.log), which is shown when a step fails. ./install.sh --verbose (or XIRC_VERBOSE=1) shows
# everything instead.
VERBOSE="${XIRC_VERBOSE:-0}"
for arg in "$@"; do
  case "$arg" in
    -v|--verbose) VERBOSE=1 ;;
    -h|--help) t "Usage: ./install.sh [--verbose]   (installs xIRC for the current user)" \
                 "Uso: ./install.sh [--verbose]   (instala xIRC para el usuario actual)"; exit 0 ;;
    *) t "Unknown option: $arg (use --verbose or --help)" "Opción desconocida: $arg (usa --verbose o --help)" >&2; exit 2 ;;
  esac
done
mkdir -p "$PREFIX"
LOG="$PREFIX/install.log"
: > "$LOG"
TTY=0; [ -t 1 ] && [ "$VERBOSE" != 1 ] && TTY=1
case "${LC_ALL:-${LC_CTYPE:-${LANG:-}}}" in *UTF-8*|*utf8*|*UTF8*|*utf-8*) FULL="█"; EMPTY="░" ;; *) FULL="#"; EMPTY="-" ;; esac
COLS="$(tput cols 2>/dev/null || echo 80)"; [ "$COLS" -gt 20 ] 2>/dev/null || COLS=80
WIDTH=30; [ "$COLS" -lt 70 ] && WIDTH=$((COLS - 40)); [ "$WIDTH" -lt 10 ] && WIDTH=10
SPIN="|/-\\"
if [ "$TTY" = 1 ]; then
  tput civis 2>/dev/null || true
  trap 'tput cnorm 2>/dev/null || true' EXIT
  trap 'printf "\n"; t "Installation cancelled." "Instalación cancelada."; exit 130' INT TERM
fi

# bar PERCENT "label" [spinner position]
bar() {
  [ "$TTY" = 1 ] || return 0
  filled=$(( $1 * WIDTH / 100 )); i=0; line=""
  while [ "$i" -lt "$WIDTH" ]; do
    if [ "$i" -lt "$filled" ]; then line="$line$FULL"; else line="$line$EMPTY"; fi
    i=$((i + 1))
  done
  spin=""; [ -n "${3:-}" ] && spin=" $(printf '%s' "$SPIN" | cut -c "$(( $3 % 4 + 1 ))")"
  label="$2"; max=$((COLS - WIDTH - 12)); [ "${#label}" -gt "$max" ] && label="$(printf '%s' "$label" | cut -c "1-$max")…"
  printf '\r[%s] %3d%%  %s%s\033[K' "$line" "$1" "$label" "$spin"
}

# step FROM TO "label" command...: runs the command with its output in the log, moving the bar from FROM to TO
step() {
  from=$1; to=$2; label=$3; shift 3
  if [ "$VERBOSE" = 1 ]; then                # everything on screen (and in the log), as before
    printf '→ %s\n' "$label"
    { if "$@" 2>&1; then echo 0; else echo "$?"; fi > "$LOG.rc"; } | tee -a "$LOG"
    rc=$(cat "$LOG.rc"); rm -f "$LOG.rc"
    if [ "$rc" -ne 0 ]; then
      t "✖ Failed: $label (exit code $rc). Full log: $LOG" "✖ Ha fallado: $label (código $rc). Registro completo: $LOG" >&2
      exit "$rc"
    fi
    return 0
  fi
  [ "$TTY" = 1 ] || printf '→ %s\n' "$label"
  printf '\n== %s\n' "$label" >> "$LOG"
  "$@" >> "$LOG" 2>&1 &
  pid=$!
  n=0; pct=$from
  while kill -0 "$pid" 2>/dev/null; do
    if [ "$PIP_PROGRESS" = 1 ]; then          # pip: advance with each package it fetches
      got=$(grep -c '^Collecting ' "$LOG" 2>/dev/null || true)
      span=$((to - from)); est=$((EXPECTED > got + 1 ? EXPECTED : got + 1))
      pct=$((from + span * got * 9 / (est * 10)))
      grep -q '^Installing collected packages' "$LOG" 2>/dev/null && pct=$((to - span / 10))
    fi
    bar "$pct" "$label" "$n"
    n=$((n + 1)); sleep 0.15
  done
  if wait "$pid"; then rc=0; else rc=$?; fi
  if [ "$rc" -ne 0 ]; then
    [ "$TTY" = 1 ] && printf '\n'
    t "✖ Failed: $label (exit code $rc). Last lines of $LOG:" "✖ Ha fallado: $label (código $rc). Últimas líneas de $LOG:" >&2
    tail -n 20 "$LOG" >&2
    exit "$rc"
  fi
  bar "$to" "$label"
}
PIP_PROGRESS=0; EXPECTED=1
PIP="$PREFIX/venv/bin/python -m pip --disable-pip-version-check --no-color"
INSTALL="install --progress-bar off"

[ "$TTY" = 1 ] && t "Installing xIRC v$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$HERE/src/xirc/__init__.py" 2>/dev/null)" \
                    "Instalando xIRC v$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$HERE/src/xirc/__init__.py" 2>/dev/null)"

if ! command -v "$PYTHON" >/dev/null 2>&1; then
  t "Error: $PYTHON not found. Install Python 3.10 or later." "Error: no se encuentra $PYTHON. Instala Python 3.10 o superior." >&2
  exit 1
fi
"$PYTHON" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' || {
  t "Error: xIRC needs Python 3.10 or later." "Error: xIRC necesita Python 3.10 o superior." >&2; exit 1; }
"$PYTHON" -c 'import venv' 2>/dev/null || {
  t "Error: the venv module is missing (on Debian/Ubuntu: sudo apt install python3-venv)." "Error: falta el módulo venv (en Debian/Ubuntu: sudo apt install python3-venv)." >&2; exit 1; }

mkdir -p "$BIN_DIR"
step 0 8 "$(t "Creating the environment" "Creando el entorno")" "$PYTHON" -m venv "$PREFIX/venv"
# shellcheck disable=SC2086
step 8 14 "$(t "Updating pip" "Actualizando pip")" $PIP $INSTALL --upgrade pip

WHEEL="$(ls "$HERE"/dist/xirc-*.whl 2>/dev/null | head -n 1 || true)"
# about two packages come with each one listed (PySide6, keyring…): enough to move the bar evenly
EXPECTED=$(( $(grep -c '^[A-Za-z]' "$HERE/requirements.txt") * 3 ))
PIP_PROGRESS=1
# shellcheck disable=SC2086
step 14 82 "$(t "Installing dependencies" "Instalando dependencias")" $PIP $INSTALL -r "$HERE/requirements.txt"
PIP_PROGRESS=0
if [ -n "$WHEEL" ]; then
  # shellcheck disable=SC2086
  step 82 90 "$(t "Installing xIRC" "Instalando xIRC")" $PIP $INSTALL --no-deps --force-reinstall "$WHEEL"
else
  # shellcheck disable=SC2086
  step 82 90 "$(t "Installing xIRC from the source code" "Instalando xIRC desde el código fuente")" \
    $PIP $INSTALL --no-deps --force-reinstall "$HERE"
fi
bar 92 "$(t "Creating the launcher and menu entry" "Creando el lanzador y el menú")"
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
      DESKTOP_NOTE="$(t "Desktop icon: $DESKTOP_DIR/xirc.desktop" "Icono en el escritorio: $DESKTOP_DIR/xirc.desktop")"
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
  DESKTOP_NOTE="$(t "Application: $APP (open it from Launchpad or Finder)" "Aplicación: $APP (ábrela desde Launchpad o Finder)")"
fi

bar 100 "$(t "Done" "Listo")"
[ "$TTY" = 1 ] && printf '\n'
echo
[ -n "${DESKTOP_NOTE:-}" ] && printf '  %s\n' "$DESKTOP_NOTE"
t "✔ xIRC installed. Open it from the applications menu, the desktop icon or with:  $BIN_DIR/xirc" "✔ xIRC instalado. Ábrelo desde el menú de aplicaciones, el icono del escritorio o con:  $BIN_DIR/xirc"
case ":$PATH:" in *":$BIN_DIR:"*) ;; *) t "  (add $BIN_DIR to your PATH to use just \"xirc\")" "  (añade $BIN_DIR a tu PATH para usar simplemente «xirc»)";; esac
