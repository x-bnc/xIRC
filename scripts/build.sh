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
# The wheel and the sdist, each in a clean temporary environment with the setuptools and wheel that
# pyproject.toml asks for (they are not installed with every Python: 3.12 has neither). Needs the "build" package
# (requirements-dev.txt); any error stops here.
if ! "$PY" -c "import build" 2>/dev/null; then
  echo "error: the 'build' package is missing: $PY -m pip install -r requirements-dev.txt" >&2
  exit 1
fi
"$PY" -m build --sdist --wheel -o dist .
ls -l dist
