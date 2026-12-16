#!/bin/sh
# macOS / Linux: open Tablerond in the browser (starts its server if needed). Pass --project DIR, --port N, --demo.
cd "$(dirname "$0")" || exit 1
# Take the first interpreter that is 3.14 or later; python3 may still be an older system Python.
PY=
for name in python3.14 python3 python; do
  cand=$(command -v "$name") || continue
  if "$cand" -I -c 'import sys; sys.exit(sys.version_info < (3, 14))' 2>/dev/null; then PY=$cand; break; fi
done
[ -n "$PY" ] || { echo "Python 3.14+ is required: https://www.python.org/downloads/"; exit 1; }
exec "$PY" -I run.py --open "$@"
