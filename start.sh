#!/bin/sh
# macOS / Linux: open Tablerond in the browser (starts its server if needed). Pass --project DIR, --port N, --demo.
cd "$(dirname "$0")" || exit 1
PY=$(command -v python3 || command -v python) || { echo "Python 3.11+ is required"; exit 1; }
exec "$PY" -I tablerond.py --open "$@"
