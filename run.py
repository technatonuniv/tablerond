"""Start Tablerond: `python run.py --open`. Works from any folder and with `python -I` (isolated mode)."""
import sys
from pathlib import Path

# -I leaves the script's folder off sys.path; the package sits next to this file.
sys.path.insert(0, str(Path(__file__).resolve().parent))

from tablerond.__main__ import main  # noqa: E402

main()
