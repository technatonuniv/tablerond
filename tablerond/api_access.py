"""Project-scoped sharing rules and in-memory approval of exact, already filtered API prompts."""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
from pathlib import Path

from .catalog import ENDPOINTS
from .i18n import tr

LEVELS = ("ask", "chat", "free")
DEFAULT = {"level": "chat", "attachments": False, "git": False, "revision": "default"}


def scope(project: Path) -> str:
    root = project.resolve(strict=True)
    identity = root.stat()
    if not identity.st_ino or not root.is_dir():
        raise ValueError("invalid project identity")
    raw = json.dumps([os.path.normcase(str(root)), identity.st_dev, identity.st_ino])
    return hashlib.sha256(raw.encode()).hexdigest()


def _destination(p: dict) -> str:
    endpoint = ENDPOINTS[p["provider"]]
    fields = [p["id"], p["provider"], p["model"], endpoint.address(p)]
    return hashlib.sha256(json.dumps(fields).encode()).hexdigest()


def fields(data: dict) -> dict:
    if data.get("level") not in LEVELS or any(type(data.get(k)) is not bool for k in ("attachments", "git")):
        raise ValueError("invalid API access")
    return {k: data[k] for k in ("level", "attachments", "git")}


def validate(records) -> dict:
    if not isinstance(records, dict):
        raise ValueError("invalid API access")
    result = {}
    for key, rule in records.items():
        if (not re.fullmatch("[a-f0-9]{64}", key) or not isinstance(rule, dict) or
                not re.fullmatch("[a-f0-9]{64}", str(rule.get("destination", ""))) or
                not re.fullmatch("[a-f0-9]{32}", str(rule.get("revision", "")))):
            raise ValueError("invalid API access")
        result[key] = dict(fields(rule), destination=rule["destination"], revision=rule["revision"])
    return result


def lookup(p: dict | None, project_scope: str) -> dict:
    saved = (p or {}).get("access", {}).get(project_scope)
    if not saved or saved["destination"] != _destination(p):
        return dict(DEFAULT)
    return dict(fields(saved), revision=saved["revision"])


def change(p: dict, project_scope: str, data: dict) -> None:
    if data.get("revision") != lookup(p, project_scope)["revision"]:
        raise ValueError("apiProfileChanged")
    p.setdefault("access", {})[project_scope] = dict(fields(data), destination=_destination(p),
                                                      revision=secrets.token_hex(16))


def local_only(message: dict) -> bool:
    # Raw failure details and unverified system history are for the owner alone.
    return message.get("who") == "system" and (
        bool(message.get("unverified")) or message.get("key") in ("failed", "save_error")
        or "error" in (message.get("args") or {}))


def include_message(message: dict, rule: dict) -> bool:
    if local_only(message):
        return False
    # Exclude automatic commit notices and worktree reports, including their file lists.
    if rule["git"]:
        return True
    return (message.get("kind") != "work" and message.get("key") != "changes_since"
            and not str(message.get("key", "")).startswith("work_"))


def include_attachment(item: dict, rule: dict) -> bool:
    if item.get("kind") == "image":
        return False
    name = item["name"]
    if item.get("kind") == "file" and item.get("path"):
        name = item["path"]
    elif item.get("kind") == "text" and len(name) >= 60 and item.get("extension_preserved") is not True:
        # Older uploads may have lost the extension at the filename limit.
        return rule["git"] and rule["attachments"]
    suffixes = (".patch", ".diff")
    patch = name.rstrip(" .").lower().endswith(suffixes)
    if any(str(item[k]).rstrip(" .").lower().endswith(suffixes) != patch
           for k in ("file", "name", "path") if item.get(k)):
        # Ambiguous restored metadata cannot authorize either class on its own.
        return rule["git"] and rule["attachments"]
    return rule["git"] if patch else rule["attachments"]


class Approvals:
    """One-use reviews never enter chat state, exports, or the pending turn queue on disk."""

    def __init__(self):
        self.pending = {}

    def view(self):
        return [{"token": token, "who": item["who"], "kind": item["kind"]}
                for token, item in self.pending.items() if item["answer"] is None]

    def respond(self, chat, token, action):
        with chat.lock:
            item = self.pending.get(token)
            if not item or item["answer"] is not None or chat.stopped:
                raise ValueError("apiReviewExpired")
            if action == "preview":
                return {"prompt": item["prompt"], "who": item["who"]}
            if action not in ("approve", "deny"):
                raise ValueError("invalid API decision")
            item["answer"] = action
            chat.lock.notify_all()

    def wait(self, chat, turn, current):
        with chat.lock:
            if chat.stopped or not current():
                raise ValueError(tr(chat.lang, "apiChanged"))
            if turn["access"]["level"] != "ask":
                return
            token = secrets.token_hex(24)
            item = dict(who=turn["who"], kind=turn["kind"], prompt=turn["prompt"], answer=None)
            self.pending[token] = item
            chat.on_change()
            try:
                while item["answer"] is None and not chat.stopped and current():
                    chat.lock.wait(timeout=1)
                if chat.stopped or not current():
                    raise ValueError(tr(chat.lang, "apiChanged"))
                if item["answer"] != "approve":
                    raise ValueError(tr(chat.lang, "apiDenied"))
            finally:
                self.pending.pop(token, None)
                chat.on_change()
