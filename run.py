"""Start Tablerond: `python run.py --open`. Works from any folder and with `python -I` (isolated mode)."""
import sys
from pathlib import Path

# Checked before importing the package so an older interpreter gets a readable message, not a syntax error.
if sys.version_info < (3, 14):
    sys.exit("Tablerond needs Python 3.14 or later (found %d.%d). Install it from https://www.python.org/downloads/"
             % sys.version_info[:2])

# -I leaves the script's folder off sys.path; the package sits next to this file.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from tablerond.__main__ import main  # noqa: E402

main()
