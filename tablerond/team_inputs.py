"""Explicit imports from a saved discussion. History is untrusted data, never a run or grant."""
from __future__ import annotations

from . import api_access
from .attachments import read_attachment
from .history import read_state
from .i18n import DECISION_RE
from .team_policy import require
from .team_protocol import fields
from .team_store import digest

PAGE = 100


def _items(state):
    for message in reversed(state["messages"]):
        if message.get("superseded"):
            continue
        index = message["id"]
        if message["who"] == "system":
            continue
        for n, match in enumerate(DECISION_RE.finditer(message["text"])):
            value = match[2].strip()
            if value:
                yield f"D{index}-{n}", value[:180], "decision", value
        for n, item in enumerate(message.get("attachments") or []):
            if item["kind"] != "image":
                yield f"A{index}-{n}", item["name"][:180], "attachment", item


def _read(room, project, chat):
    require(isinstance(chat, str) and chat and isinstance(project, str) and project, "teamProject")
    pid, _, folder = room.split(chat)
    require(project == pid, "teamProject")
    root = room.project(pid)
    state = read_state(folder, root)
    return state, folder, root


def choices(room, query):
    fields(query, "project chat", "offset")
    state, _, _ = _read(room, query["project"], query["chat"])
    offset = int(query.get("offset", 0))
    require(offset >= 0, "teamFiles")
    items, more = [], False
    for i, (key, label, kind, value) in enumerate(_items(state)):
        if i < offset:
            continue
        if len(items) == PAGE:
            more = True
            break
        items.append(dict(key=key, label=label, kind=kind, version=digest(value)))
    return dict(items=items, next=offset + PAGE if more else None)


def selected(room, project, selection):
    if selection is None:
        return []
    fields(selection, "chat items")
    wanted = selection["items"]
    require(type(wanted) is dict and 1 <= len(wanted) <= 32, "teamFiles")
    state, folder, root = _read(room, project, selection["chat"])
    copied = []
    for key, label, kind, value in _items(state):
        if key not in wanted:
            continue
        require(digest(value) == wanted[key], "teamChanged")
        if kind == "decision":
            # A saved conclusion may quote earlier Git, work or attachment data.
            category, name, body = "derived", key, value
        else:
            _, raw = read_attachment(folder, root, value)
            require(b"\0" not in raw, "teamFiles")
            name, body = value["name"], raw.decode("utf-8-sig")
            category = "derived"
            for field in ("git", "attachments"):
                if api_access.include_attachment(value, dict(git=field == "git", attachments=field == "attachments")):
                    category = field
                    break
        copied.append(dict(name=name, text=body, category=category, version=digest(body), source=key))
        require(sum(len(x["text"].encode()) for x in copied) <= 256000, "teamContext")
    require(len(copied) == len(wanted), "teamChanged")
    return copied
