#!/usr/bin/env sh
# Builds xIRC: runs the tests and makes the wheel and the sdist in dist/.
# Reproducible build: SOURCE_DATE_EPOCH is fixed to the date of the last change.
set -eu
cd "$(dirname "$0")/.."
PY="${PYTHON:-python3}"
export SOURCE_DATE_EPOCH="${SOURCE_DATE_EPOCH:-$(date -d 2026-12-23 +%s 2>/dev/null || echo 1797980400)}"
export PYTHONHASHSEED=0
if [ "${SKIP_TESTS:-0}" != "1" ]; then
  QT_QPA_PLATFORM=offscreen "$PY" -m pytest -q
fi
rm -rf build dist src/*.egg-info
# shown in Help → What's new (English, plus the Spanish copy)
cp CHANGELOG.md src/xirc/resources/CHANGELOG.md
cp CHANGELOG.es.md src/xirc/resources/CHANGELOG.es.md
"$PY" -m pip wheel --no-deps --no-build-isolation -w dist . >/dev/null 2>&1 || "$PY" -m pip wheel --no-deps -w dist .
if "$PY" -c "import build" 2>/dev/null; then "$PY" -m build --sdist --no-isolation -o dist .; fi
ls -l dist
