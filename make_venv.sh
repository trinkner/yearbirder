#!/bin/bash
# Build a Python environment for Yearbirder from requirements.txt.
#
#   ./make_venv.sh              builds ./venv
#   ./make_venv.sh venv-new     builds ./venv-new (e.g. to trial an upgrade)
#
# Refuses to overwrite an existing folder: move or delete it first, so a
# working environment is never destroyed by accident.  Never rename an
# environment folder afterwards; its scripts record their own full path.
# Rebuild it under the new name with this script instead.
set -euo pipefail

cd "$(dirname "$0")"
TARGET="${1:-venv}"
PYTHON="/Library/Frameworks/Python.framework/Versions/3.14/bin/python3"
REQUIRED_MINOR="3.14"

if [ -e "$TARGET" ]; then
    echo "ERROR: '$TARGET' already exists. Move or delete it first." >&2
    exit 1
fi
if [ ! -x "$PYTHON" ]; then
    echo "ERROR: python.org Python $REQUIRED_MINOR not found at $PYTHON" >&2
    echo "       Install it from https://www.python.org/downloads/macos/" >&2
    exit 1
fi
echo "=== Using $("$PYTHON" --version) from python.org"

echo "=== Creating $TARGET"
"$PYTHON" -m venv "$TARGET"
PY="$TARGET/bin/python"

# Always 'python -m pip', never the bin/pip launcher: when pip upgrades itself
# the launcher can be left pointing at a half-replaced pip.
echo "=== Upgrading pip"
"$PY" -m pip install --upgrade --disable-pip-version-check pip
# A pip self-upgrade inside Dropbox once left old and new pip files mixed
# (2026-12-18).  Verify pip still runs; if not, reinstall it from scratch.
if ! "$PY" -m pip --version >/dev/null 2>&1; then
    echo "    pip was left broken by its self-upgrade; reinstalling it"
    SP=$("$PY" -c "import sysconfig; print(sysconfig.get_paths()['purelib'])")
    rm -rf "$SP"/pip "$SP"/pip-*.dist-info
    "$PY" -m ensurepip
    "$PY" -m pip install --upgrade --disable-pip-version-check pip
fi

echo "=== Installing requirements.txt"
"$PY" -m pip install --disable-pip-version-check -r requirements.txt

echo "=== Checking consistency"
"$PY" -m pip check

echo "=== Checking that the key libraries load"
QT_QPA_PLATFORM=offscreen "$PY" - <<'PYEOF'
import sys
import PySide6
from PySide6 import QtWebEngineCore, QtWebEngineWidgets, QtWebChannel, QtMultimedia
from PySide6.QtWebEngineCore import qWebEngineChromiumSecurityPatchVersion
import matplotlib
matplotlib.use("QtAgg")
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
import matplotlib.mlab, numpy, soundfile, soxr, folium, piexif, natsort, certifi
import mutagen.wave, mutagen.id3
print(f"    Python {sys.version.split()[0]}, PySide6 {PySide6.__version__}, "
      f"Chromium security patch {qWebEngineChromiumSecurityPatchVersion()}")
print(f"    matplotlib {matplotlib.__version__}, numpy {numpy.__version__}, "
      f"libsndfile {soundfile.__libsndfile_version__}")
PYEOF

echo
echo "Done. To use it:   source $(pwd)/$TARGET/bin/activate"
