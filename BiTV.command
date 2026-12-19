#!/bin/bash
set -euo pipefail
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

if ! command -v python3.12 >/dev/null 2>&1 && ! command -v python3 >/dev/null 2>&1; then
  osascript -e 'display alert "BiTV" message "צריך להתקין Python 3.12 כדי להפעיל את האפליקציה."'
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
