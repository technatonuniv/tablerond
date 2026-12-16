"""Source adapter for Tablerond's own project chats (docs/CHAT_EXCHANGE.md §4.5).

Reads `<project>/<chat_dir>/<chat>/chat.json` through the same validation as the chat list and never
writes to a project: the chat folder and keys stay as they are, and native chats keep their own controls.
Unreadable chats stay visible as unavailable entries instead of disappearing.
"""
from __future__ import annotations

import os
from pathlib import Path
import re
import threading
from typing import Iterator

from . import api_access, config, safeio
from .attachments import attachment_path
from .history import read_raw_state, read_state
from .library_sources import (Discovery, SourceAttachment, SourceChat, SourceMessage, SourceProject,
                              SourceRelation, SourceRoot, capabilities, check, fingerprint)

CHAT_NAME = re.compile(r"[\w-]{1,64}")
ROLES = {"owner": "user", "system": "system", "history": "history"}
MEDIA = {"text": "text/plain", "image": "image", "file": "file", "page": "text/html"}


class NativeAdapter:
    connector = "tablerond"

    def __init__(self, projects: list[str | Path]):
        """`projects` are the folders the owner selected, normally the registered projects."""
        self.projects = [Path(p) for p in projects]
        storage = config.storage()
        storage.mkdir(parents=True, exist_ok=True)
        # The data root identity separates two installations that share project folders.
        self.profile_ns = fingerprint("tablerond", api_access.scope(storage), bool(config.CFG.get("demo")))
        self._paths: dict[str, Path] = {}

    def probe(self) -> dict:
        return {"version": config.VERSION, "formats": ["chat.json 1-4"],
                "capabilities": capabilities(list=True, read_text=True, hierarchy=True, attachments=True,
                                             refresh=True, open_existing=True, fork=True, continue_new=True)}

    # -- discovery -------------------------------------------------------------------------------

    def discover(self, cancel: threading.Event | None = None) -> Discovery:
        found = Discovery()
        room_keys: dict[str, str] = {}  # project_id used in fork links → native project ID
        listed = []
        for path in self.projects:
            check(cancel)
            try:
                root = path.resolve(strict=True)
                native = api_access.scope(root)
                info = root.stat()
            except (OSError, ValueError) as exc:
                found.problems.append({"location": str(path), "reason": f"project folder unavailable: {exc}"})
                found.complete = False
                continue
            self._paths[native] = root
            room_keys[config.project_id(root)] = native
            found.projects.append(SourceProject(native, root.name or str(root), (
                SourceRoot(str(root), os.path.normcase(str(root)), str(info.st_dev), str(info.st_ino)),)))
            listed.append((native, root))
        for native, root in listed:
            try:
                base = safeio.directory(config.chat_root(root), root=root)
                folders = sorted(d for d in base.iterdir() if CHAT_NAME.fullmatch(d.name))
            except FileNotFoundError:
                continue  # a project without chats
            except (OSError, ValueError) as exc:
                found.problems.append({"location": root.name, "reason": f"chat folder unreadable: {exc}"})
                found.complete = False
                continue
            for position, folder in enumerate(folders):
                check(cancel)
                found.chats.append(self._chat(native, root, folder, position, room_keys, found))
        return found

    def _chat(self, native, root, folder, position, room_keys, found) -> SourceChat:
        try:
            raw, state = read_raw_state(folder, root)
        except FileNotFoundError:
            reason = "no chat.json"
        except (OSError, ValueError) as exc:
            reason = f"invalid saved chat: {exc}"
        else:
            messages = state["messages"]
            spent = state.get("spent") or {}
            forked = state.get("forked_from")
            if isinstance(forked, dict) and isinstance(forked.get("chat"), str):
                pid, _, cid = forked["chat"].partition("/")
                anchor = forked.get("id")
                found.relations.append(SourceRelation(
                    "fork_of", folder.name, cid, chat_scope=native, target_scope=room_keys.get(pid, ""),
                    anchor=str(anchor) if type(anchor) is int else None,
                    evidence={"field": "forked_from", "project_key": pid}))
            imported = state.get("imported")
            if isinstance(imported, dict) and isinstance(imported.get("threads"), list):
                # Continued from the library: link back to the library conversations it quotes.
                for thread in imported["threads"][:64]:
                    if isinstance(thread, dict) and isinstance(thread.get("conversation"), str):
                        found.relations.append(SourceRelation(
                            "derived_from", folder.name, thread["conversation"], chat_scope=native,
                            evidence={"field": "imported", "library_conversation": thread["conversation"],
                                      "revision": thread.get("revision")}))
            last = max((m["t"] for m in messages), default=state.get("updated"))
            return SourceChat(
                folder.name, native, state.get("title") or folder.name, kind="fork" if forked else "conversation",
                scope=native, created=state.get("created"), last_activity=state.get("updated", last),
                availability="readable", position=position, revision=fingerprint(raw), location=folder.name,
                details={"mode": state.get("mode"), "lang": state.get("lang"), "members": state.get("members"),
                         "messages": len(messages), "pins": state.get("pins", []),
                         "tokens": spent.get("tokens", 0), "usd": spent.get("usd", 0),
                         "work": bool(state.get("work"))})
        found.problems.append({"location": f"{root.name}/{folder.name}", "reason": reason})
        return SourceChat(folder.name, native, folder.name, scope=native, availability="unavailable",
                          position=position, location=folder.name, details={"problem": reason})

    # -- reading ---------------------------------------------------------------------------------

    def _chat_folder(self, chat: SourceChat) -> tuple[Path, Path]:
        root = self._paths.get(chat.scope)
        if root is None:  # reading on demand without a discovery in this process
            for path in self.projects:
                try:
                    resolved = path.resolve(strict=True)
                    self._paths[api_access.scope(resolved)] = resolved
                except (OSError, ValueError):
                    continue
            root = self._paths.get(chat.scope)
        if root is None:
            raise LookupError("the chat's project is not part of this connection")
        if not CHAT_NAME.fullmatch(chat.location):
            raise ValueError("bad chat locator")
        return config.chat_root(root) / chat.location, root

    def open_attachment(self, chat: SourceChat, source: str) -> Path:
        """The attachment's file inside its chat folder, under the same checks as downloads and prompts."""
        folder, root = self._chat_folder(chat)
        try:
            path = attachment_path(folder, source)
            safeio.directory(path.parent, root=root)
            safeio.regular(path)
        except (OSError, ValueError) as exc:
            raise LookupError("the attachment is not available") from exc
        return path

    def read(self, chat: SourceChat, cancel: threading.Event | None = None) -> Iterator[SourceMessage]:
        folder, root = self._chat_folder(chat)
        state = read_state(folder, root)
        for m in state["messages"]:
            check(cancel)
            who = m["who"]
            if who == "history":  # quoted library history keeps its original speaker as a label
                who = f"history:{(m.get('history') or {}).get('author') or 'unknown'}"[:120]
            yield SourceMessage(
                str(m["id"]), m["id"], m["text"], author=who, role=ROLES.get(m["who"], "assistant"),
                kind=m.get("kind") or "message", t=m["t"], t_precision="subsecond",
                superseded=bool(m.get("superseded")),
                attachments=tuple(self._attachment(folder, root, a) for a in m.get("attachments") or ()))

    @staticmethod
    def _attachment(folder: Path, root: Path, record: dict) -> SourceAttachment:
        name, file = record["name"], record["file"]
        status, size = "missing", None
        try:
            # The same boundary as downloads and prompts: one name inside the chat's attachments folder.
            path = attachment_path(folder, file)
            safeio.directory(path.parent, root=root)
            size = safeio.regular(path).st_size
            status = "local"
        except (OSError, ValueError):
            pass
        return SourceAttachment(name, status, media=MEDIA.get(record.get("kind")), size=size, source=file)
