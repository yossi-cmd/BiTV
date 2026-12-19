#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"
export BITV_ROOT="$ROOT"

if [ -x "$ROOT/runtime/python/bin/python3" ]; then
  export PATH="$ROOT/runtime/python/bin:$ROOT/runtime/node/bin:$PATH"
  cd "$ROOT/apps/desktop"
  exec "$ROOT/runtime/python/bin/python3" -m bitv_desktop
fi

if [ -d "$ROOT/dist/BiTV.app" ]; then
  open "$ROOT/dist/BiTV.app"
  exit 0
fi

if ! command -v python3.12 >/dev/null 2>&1 && ! command -v python3 >/dev/null 2>&1; then
  osascript -e 'display alert "BiTV" message "פתח את BiTV.app מתוך התיקייה dist. האפליקציה הארוזה לא צריכה התקנה מוקדמת."'
  exit 1
fi

PYTHON_BIN="$(command -v python3.12 || command -v python3)"
VENV="$ROOT/apps/desktop/.venv"

if [ ! -x "$VENV/bin/python" ]; then
  "$PYTHON_BIN" -m venv "$VENV"
fi

"$VENV/bin/python" -m pip install -q -r "$ROOT/apps/desktop/requirements.txt"
cd "$ROOT/apps/desktop"
export PYTHONPATH="$ROOT/apps/desktop"
exec "$VENV/bin/python" -m bitv_desktop
