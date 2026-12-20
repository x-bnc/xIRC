#!/usr/bin/env sh
# Compila xIRC: ejecuta las pruebas y genera rueda (wheel) y sdist en dist/.
# Compilación reproducible: fija SOURCE_DATE_EPOCH a la fecha del último cambio.
set -eu
cd "$(dirname "$0")/.."
PY="${PYTHON:-python3}"
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(date -d 2026-12-18 +%s 2>/dev/null || echo 1797552000)}"
export PYTHONHASHSEED=0
if [ "${SKIP_TESTS:-0}" != "1" ]; then
  QT_QPA_PLATFORM=offscreen "$PY" -m pytest -q
fi
rm -rf build dist src/*.egg-info
cp CHANGELOG.md src/xirc/resources/CHANGELOG.md   # shown in Help → What's new
"$PY" -m pip wheel --no-deps --no-build-isolation -w dist . >/dev/null 2>&1 || "$PY" -m pip wheel --no-deps -w dist .
if "$PY" -c "import build" 2>/dev/null; then "$PY" -m build --sdist --no-isolation -o dist .; fi
ls -l dist
