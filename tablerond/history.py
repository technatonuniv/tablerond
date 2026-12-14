"""Project-supplied chat data. Apply structural checks before listing, searching or continuing a chat."""
from __future__ import annotations

import math
import re
from pathlib import Path

from . import safeio
from .config import BUILTIN, MAX_CHAT, chat_root

SEAT_ID = re.compile(r"[a-z][a-z0-9-]{1,23}(?:~[2-9])?")


def _require(condition) -> None:
    if not condition:
        raise ValueError("invalid saved chat")


def _number(value) -> bool:
    return type(value) in (int, float) and 0 <= value <= 2**53 and math.isfinite(value)


def _spend(counts) -> None:
    _require(isinstance(counts, dict))
    _require(_number(counts.setdefault("tokens", 0)) and _number(counts.setdefault("usd", 0)))


def _message(m, index: int) -> None:
    _require(isinstance(m, dict) and m.get("id") == index and type(m["id"]) is int)
    _require(isinstance(m.get("who"), str) and SEAT_ID.fullmatch(m["who"]))
    _require(isinstance(m.get("text"), str) and _number(m.get("t")) and m["t"] < 32_503_680_000)
    _require("args" not in m or isinstance(m["args"], dict))
    records = m.get("attachments") or []
    _require(isinstance(records, list) and len(records) <= 8)
    for record in records:
        _require(isinstance(record, dict) and isinstance(record.get("file"), str)
                 and isinstance(record.get("name"), str))
        _require(record.get("kind") in ("text", "file", "image", "page"))
        _require(len(record["name"]) <= 4096 and len(record["file"]) <= 4096)
        _require(isinstance(record.get("path", ""), str) and len(record.get("path", "")) <= 4096)


def read_state(folder: Path, project: Path) -> dict:
    _require(folder.parent == chat_root(project) and re.fullmatch(r"[\w-]{1,64}", folder.name))
    state = safeio.load_json(safeio.read_bytes(folder / "chat.json", MAX_CHAT, root=project))
    _require(isinstance(state, dict) and isinstance(state.get("messages"), list))
    _require(isinstance(state.get("title"), str))
    for field in ("created", "updated"):
        if field in state:
            _require(_number(state[field]) and state[field] < 32_503_680_000)
    for key in ("agents", "budget", "roles", "sessions", "seen", "usage"):
        _require(isinstance(state.get(key, {}), dict))
    for key in ("reset", "pins"):
        _require(isinstance(state.get(key, []), list))
    members = state.setdefault("members", list(BUILTIN))
    _require(isinstance(members, list) and 1 <= len(members) <= 8)
    _require(all(isinstance(m, str) and SEAT_ID.fullmatch(m) for m in members) and len(set(members)) == len(members))
    spent = state.setdefault("spent", {})
    _spend(spent)
    _require(isinstance(spent.get("by", {}), dict))
    for counts in spent.get("by", {}).values():
        _spend(counts)
    for index, m in enumerate(state["messages"]):
        _message(m, index)
    for count in state.get("seen", {}).values():
        _require(type(count) is int and 0 <= count <= len(state["messages"]))
    return state
