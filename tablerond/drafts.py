"""Private drafts belong to this installation, not to whichever page next uses the loopback port."""
from __future__ import annotations

import hashlib
import json
import re
import threading

from . import config, safeio

_LOCK = threading.RLock()
_KEY = re.compile(r"(?:new(?:/[0-9a-f]{10})?|[0-9a-f]{10}/[\w-]{1,64})")


def load() -> dict:
    with _LOCK:
        try:
            values = json.loads(safeio.read_bytes(config.storage() / "drafts.json", config.MAX_CHAT))
        except FileNotFoundError:
            return {}
        if not isinstance(values, dict):
            raise ValueError("invalid drafts file")
        return values


def save(data: dict) -> dict:
    """An old browser draft must survive a failed migration, including a conflict with another profile."""
    key, text = data.get("key"), data.get("text")
    if not isinstance(key, str) or not _KEY.fullmatch(key) or not isinstance(text, str):
        raise ValueError("invalid draft")
    with _LOCK, safeio.data_lock(config.storage() / "drafts.lock"):
        values = load()
        if data.get("migrate") and key in values and values[key] != text:
            # Preserve both profiles' drafts privately without inserting foreign text in the current editor.
            digest = hashlib.sha256((key + "\0" + text).encode()).hexdigest()
            path = config.storage() / ("draft-recovered-" + digest + ".json")
            config.write_json(path, {"key": key, "text": text})
            return {"saved": True, "recovered": True}
        if text:
            values[key] = text
        else:
            values.pop(key, None)
        safeio.directory(config.storage(), create=True)
        config.write_json(config.storage() / "drafts.json", values)
        return {"saved": True}
