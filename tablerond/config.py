"""Settings, paths and limits shared by every module. Settings are portable: data/settings.json next to
the program unless TABLEROND_HOME or --data says otherwise; nothing is written to the user profile.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import threading
from pathlib import Path

from . import safeio

VERSION = "0.10.0"
# The program folder (one level above this package): web/ and the portable data/ live there.
HOME = Path(__file__).resolve().parent.parent
BUNDLED = bool(getattr(sys, "frozen", False))
PORTABLE = HOME
if BUNDLED:
    exe = Path(sys.executable).resolve()
    PORTABLE = exe.parent
    if sys.platform == "darwin" and exe.parent.name == "MacOS" and exe.parents[1].name == "Contents":
        HOME = exe.parents[1] / "Resources"
        PORTABLE = exe.parents[3]
    elif sys.platform.startswith("linux") and os.environ.get("APPIMAGE"):
        PORTABLE = Path(os.environ["APPIMAGE"]).resolve().parent
WEB = HOME / "web"
IS_WIN = os.name == "nt"
BUILTIN = ("claude", "codex")
AGENT_IDS = BUILTIN  # kept for compatibility: the built-in participants
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MODES = ("discuss", "blind", "ask")
DEFAULTS: dict = {
    "port": 8765,
    "max_run": 10,
    "turn_timeout_minutes": 25,
    "context_reset": 0.8,
    "work_mode": False,  # Only isolated copies are editable after an explicit owner grant.
    "chat_dir": ".tablerond",
    "first": "claude",
    "mode": "discuss",
    "members": ["claude", "codex"],
    "web": False,
    "brief": False,
    "projects": [],
    "claude": {"exe": "", "model": "opus", "effort": "high"},
    "codex": {"exe": "", "model": "", "effort": "high"},
    "custom_agents": [],
    "custom_defaults": {},
    "daily_limits": {},
}


CFG: dict = {}
SETTINGS_PATH: Path | None = None
SETTINGS_LOCK = threading.RLock()
SAFE_VALUE = re.compile(r"^[A-Za-z0-9][\w.\-\[\]:/@]{0,79}$")  # model / effort values passed to a CLI
SAFE_ID = re.compile(r"^[a-z][a-z0-9-]{1,23}$")
MAX_TEXT_ATTACHMENT = 300_000
MAX_IMAGE = 5_000_000
MAX_CHAT = 128 * 1024 * 1024
GENERIC_HISTORY_CHARS = 60_000


def data_dir(override: str | None = None) -> Path:
    return Path(override or os.environ.get("TABLEROND_HOME") or PORTABLE / "data").expanduser().resolve()


def storage() -> Path:
    return SETTINGS_PATH.parent if SETTINGS_PATH else PORTABLE / "data"


def project_id(path: str | Path) -> str:
    """Short key of a registered project in chat keys and URLs (not an identity: it follows the path)."""
    return hashlib.sha1(os.path.normcase(str(Path(path).resolve())).encode("utf-8")).hexdigest()[:10]


def chat_root(project: Path) -> Path:
    relative = Path(CFG.get("chat_dir") or ".tablerond")
    if relative.anchor or not relative.parts:
        raise ValueError("invalid chat directory")
    for part in relative.parts:
        if safeio.component(part).casefold() == ".git":
            raise ValueError("invalid chat directory")
    return project / relative


def load_settings(path: Path) -> dict:
    """Defaults, overridden by the settings file (dict sections merge per key)."""
    cfg = json.loads(json.dumps(DEFAULTS))
    if path.exists():
        try:
            user = json.loads(safeio.read_bytes(path, 4_000_000).decode("utf-8-sig"))
        except (OSError, ValueError):
            user = {}
        for key, value in user.items():
            if isinstance(value, dict) and isinstance(cfg.get(key), dict):
                cfg[key].update(value)
            else:
                cfg[key] = value
    return cfg


def save_settings() -> None:
    if not SETTINGS_PATH:
        return
    with SETTINGS_LOCK:
        safeio.directory(SETTINGS_PATH.parent, create=True)
        keep = {k: CFG[k] for k in DEFAULTS if k in CFG}
        write_json(SETTINGS_PATH, keep)


def write_json(path: Path, data, *, root: Path | None = None) -> bytes:
    """Atomically save JSON and return the exact bytes written for callers that bind a revision."""
    encoded = json.dumps(data, ensure_ascii=False, indent=1, allow_nan=False).encode("utf-8")
    if len(encoded) > MAX_CHAT:
        raise ValueError("data file too large")
    safeio.write_bytes(path, encoded, root=root)
    return encoded
