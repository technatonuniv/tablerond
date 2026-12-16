"""All projects and their chats. Running chats live in memory, saved ones are read from disk on demand; a
stopped chat is continued by loading it again.
"""
from __future__ import annotations

import json
import os
import re
import threading
import time
import weakref
from functools import wraps
from pathlib import Path

from .config import CFG, chat_root, project_id, save_settings
from .attachments import prepare_attachments, read_attachment, store_attachments
from .i18n import RULES
from .languages import pack
from .repo import git_changes, git_head
from . import providers, safeio
from .chat import Chat, clean_members
from .history import read_state


def per_chat(fn):
    """Keep the live instance and any saved copy consistent without serializing unrelated chats."""
    @wraps(fn)
    def locked(self, key, *args, **kwargs):
        with self.chat_lock(key):
            return fn(self, key, *args, **kwargs)
    return locked


class Room:
    """All projects and their chats; chats that run live here, the rest are read from disk on demand."""

    def __init__(self):
        self.lock = threading.RLock()
        self.rev_lock = threading.Lock()  # separate: chats bump it while holding their own lock
        # The desktop client waits on this instead of polling; HTTP clients still poll /api/poll.
        self.changed = threading.Condition(self.rev_lock)
        self._guards = weakref.WeakValueDictionary()
        self._epochs: dict[str, int] = {}
        self.chats: dict[str, Chat] = {}
        self.rev = 0
        self.summaries: dict[str, tuple[int, dict]] = {}
        self.copies: dict[str, tuple[int, Chat]] = {}

    def chat_lock(self, key: str):
        with self.lock:
            return self._guards.setdefault(key, threading.RLock())

    def touch(self) -> None:
        with self.rev_lock:
            self.rev += 1
            self.changed.notify_all()

    def wait_change(self, rev: int, timeout: float) -> int:
        """Block until the revision differs from `rev` or the timeout passes; return the current one."""
        with self.changed:
            self.changed.wait_for(lambda: self.rev != rev, timeout)
            return self.rev

    # --- projects ----------------------------------------------------------------------------------------
    def projects(self) -> list[dict]:
        return [{"id": project_id(p), "path": p, "name": Path(p).name or p} for p in CFG.get("projects", [])]

    def project(self, pid: str) -> Path:
        for p in self.projects():
            if p["id"] == pid:
                return Path(p["path"])
        raise KeyError("unknown project")

    def add_project(self, path: str) -> dict:
        folder = Path(os.path.expandvars(os.path.expanduser(path.strip().strip('"')))).resolve()
        if not folder.is_dir():
            raise ValueError("not a folder")
        with self.lock:
            paths = CFG.setdefault("projects", [])
            if project_id(folder) not in [project_id(p) for p in paths]:
                paths.insert(0, str(folder))
                save_settings()
        self.touch()
        return {"id": project_id(folder), "path": str(folder), "name": folder.name}

    def _registration(self, pid):
        with self.lock:
            return self.project(pid), self._epochs.get(pid, 0)

    def _check_registration(self, pid, registration):
        if self._registration(pid) != registration:
            raise KeyError("project registration changed")

    def remove_project(self, pid: str) -> None:
        with self.lock:
            project = self.project(pid)
            self._epochs[pid] = self._epochs.get(pid, 0) + 1
            # Revoke active grants before the persisted access rules can revert to their defaults.
            for cache in (self.chats, self.copies, self.summaries):
                for key in list(cache):
                    if key.startswith(pid + "/"):
                        value = cache.pop(key)
                        if cache is self.chats:
                            value.stop(record=False)
                        elif cache is self.copies:
                            value[1].stop(record=False)
            providers.forget_project(project)
            CFG["projects"] = [p for p in CFG.get("projects", []) if project_id(p) != pid]
            save_settings()
        self.touch()

    def chats_dir(self, pid: str) -> Path:
        return chat_root(self.project(pid))

    def chat_folders(self, pid: str) -> list[Path]:
        try:
            root = safeio.directory(self.chats_dir(pid), root=self.project(pid))
            return [d for d in root.iterdir() if re.fullmatch(r"[\w-]{1,64}", d.name)]
        except (OSError, ValueError):
            return []

    def summary(self, pid: str, folder: Path) -> dict | None:
        key = f"{pid}/{folder.name}"
        live = self.chats.get(key)
        path = folder / "chat.json"
        try:
            registration = self._registration(pid)
            safeio.directory(folder, root=registration[0])
            mtime = safeio.regular(path).st_mtime_ns
        except (KeyError, OSError, ValueError):
            return None
        cached = self.summaries.get(key)
        if not cached or cached[0] != mtime:
            try:
                state = read_state(folder, registration[0])
            except (OSError, ValueError):
                return None
            spent = state["spent"]
            updated = state.get("updated", mtime / 1e9)
            cached = (mtime, {"id": folder.name, "key": key, "title": state.get("title") or folder.name,
                              "updated": updated, "count": len(state.get("messages", [])),
                              "mode": state.get("mode", "discuss"), "usd": spent.get("usd") or 0,
                              "tokens": spent.get("tokens") or 0, "forked": bool(state.get("forked_from"))})
            with self.lock:
                if self._epochs.get(pid, 0) != registration[1]:
                    return None
                self.summaries[key] = cached
        return dict(cached[1], status=live.status() if live else "idle", busy=list(live.busy) if live else [],
                    waiting=bool(live and live.api_reviews.pending))

    def tree(self) -> dict:
        out = []
        for p in self.projects():
            chats = [s for s in (self.summary(p["id"], f) for f in self.chat_folders(p["id"])) if s]
            chats.sort(key=lambda c: c["updated"], reverse=True)
            out.append(dict(p, exists=Path(p["path"]).is_dir(), chats=chats))
        return {"rev": self.rev, "projects": out}

    def search(self, query: str, pid: str | None = None, limit: int = 60) -> list[dict]:
        words = [w for w in query.lower().split() if w][:8]
        if not words or limit <= 0:
            return []
        hits = []
        for p in self.projects():
            if pid and p["id"] != pid:
                continue
            for folder in self.chat_folders(p["id"]):
                try:
                    state = read_state(folder, self.project(p["id"]))
                except (OSError, ValueError):
                    continue
                for m in state.get("messages", []):
                    low = m.get("text", "").lower()
                    if all(w in low for w in words):
                        at = low.find(words[0])
                        snippet = m["text"][max(0, at - 60):at + 140].replace("\n", " ")
                        hits.append({"key": f"{p['id']}/{folder.name}", "title": state.get("title"), "project": p["name"],
                                     "id": m["id"], "who": m["who"], "t": m.get("t"), "snippet": snippet})
                        if len(hits) >= 2 * limit:
                            hits.sort(key=lambda h: h["t"] or 0, reverse=True)
                            del hits[limit:]
        hits.sort(key=lambda h: h["t"] or 0, reverse=True)
        return hits[:limit]

    # --- chats -------------------------------------------------------------------------------------------
    def split(self, key: str) -> tuple[str, str, Path]:
        pid, _, cid = str(key).partition("/")
        if not re.fullmatch(r"[0-9a-f]{10}", pid) or not re.fullmatch(r"[\w\-]{1,64}", cid):
            raise KeyError("bad chat key")
        folder = safeio.directory(self.chats_dir(pid) / safeio.component(cid), root=self.project(pid))
        return pid, cid, folder

    def free_folder(self, pid: str) -> Path:
        root = safeio.directory(self.chats_dir(pid), root=self.project(pid), create=True)
        base = time.strftime("%Y%m%d-%H%M%S")
        n = 1
        while True:
            folder = root / (base if n == 1 else f"{base}-{n}")
            try:
                folder.mkdir(mode=0o700)
                return folder
            except FileExistsError:
                n += 1

    @staticmethod
    def check_files(pid: str, attachments) -> None:
        for record in attachments or ():
            if isinstance(record, dict) and record.get("kind") == "file" and record.get("project") != pid:
                raise ValueError("choose a file from the current project")

    def new_chat(self, pid: str, topic: str, *, lang: str = "en", first: str = "claude", max_run: int | None = None,
                 agents=None, members=None, mode: str = "discuss", web: bool = False, brief: bool = False,
                 attachments=None, roles=None, budget=None, changes=None, api_consent=None) -> Chat:
        registration = self._registration(pid)
        project = registration[0]
        members = clean_members(members, strict=True)
        if mode in ("discuss", "blind") and len(members) < 2:
            raise ValueError("a discussion needs at least two participants")
        attachments = list(attachments or [])
        if isinstance(changes, dict):  # "discuss changes": the diff goes in as a text attachment
            attachments.insert(0, {"kind": "text", "name": "changes.diff",
                                   "content": git_changes(project, str(changes.get("base") or ""),
                                                          str(changes.get("head") or ""))})
        self.check_files(pid, attachments)
        # Web requests and validation must not block other chats or reserve a folder on network failure.
        prepared = prepare_attachments(attachments, project)
        with self.lock:
            self._check_registration(pid, registration)
            folder = self.free_folder(pid)
        chat = Chat.create(folder, project, topic, lang=lang if lang in RULES else "en", first=first,
                           max_run=max(1, min(100, int(max_run or CFG.get("max_run", 10)))),
                           agents=agents, members=members, mode=mode, web=web, brief=brief,
                           prepared=prepared, roles=roles, budget=budget, on_change=self.touch, api_consent=api_consent)
        with self.lock:
            self._check_registration(pid, registration)
            self.chats[f"{pid}/{folder.name}"] = chat
            chat.start()
        self.touch()
        return chat

    def fork(self, key: str, mid: int) -> str:
        """A new chat with the history up to message `mid`: try another direction without losing this one."""
        pid, _, _ = self.split(key)
        registration = self._registration(pid)
        src = self.peek(key)
        with src.lock:
            state = json.loads(json.dumps(src.state))
        if not 0 <= mid < len(state["messages"]):
            raise ValueError("no such message")
        with self.lock:
            self._check_registration(pid, registration)
            folder = self.free_folder(pid)
            messages = state["messages"][:mid + 1]
            copied = set()
            for m in messages:
                for a in m.get("attachments") or []:
                    if a["file"] not in copied:
                        _, data = read_attachment(src.dir, src.project, a)
                        store_attachments(folder, [(a, data)], src.project)
                        copied.add(a["file"])
            now = time.time()
            label = pack(src.lang)["ui"]["labelFork"]
            state.update(id=folder.name, title=f"{state['title']} ({label})"[:120], created=now, updated=now,
                         messages=messages, sessions={}, seen={w: 0 for w in state["members"]}, usage={}, queue=[],
                         pins=[p for p in state.get("pins", []) if p <= mid], reset=[], ask_round=False,
                         spent={"tokens": 0, "usd": 0.0, "by": {}}, forked_from={"chat": key, "id": mid},
                         phase="discuss", git_head=git_head(src.project), work=None)
            chat = Chat(folder, src.project, state, self.touch)
            chat.save()
            chat.system("forked", title=src.state["title"], n=mid + 1)
            new_key = f"{pid}/{folder.name}"
            self.chats[new_key] = chat
            chat.start()  # paused: the user writes how to go on
        self.touch()
        return new_key

    def continue_from(self, pid: str, title: str, history: list[dict], provenance: dict, *, lang: str = "en",
                      first: str = "claude", members=None, mode: str = "discuss", roles=None, budget=None,
                      agents=None, max_run: int | None = None) -> str:
        """A new paused chat that carries a reviewed history segment from the library (docs/CHAT_EXCHANGE.md §7)."""
        registration = self._registration(pid)
        members = clean_members(members, strict=True)
        if mode in ("discuss", "blind") and len(members) < 2:
            raise ValueError("a discussion needs at least two participants")
        with self.lock:
            self._check_registration(pid, registration)
            folder = self.free_folder(pid)
            chat = Chat.imported(folder, registration[0], title, history, provenance,
                                 lang=lang if lang in RULES else "en", first=first,
                                 max_run=max(1, min(100, int(max_run or CFG.get("max_run", 10)))),
                                 agents=agents, members=members, mode=mode, roles=roles, budget=budget,
                                 on_change=self.touch)
            key = f"{pid}/{folder.name}"
            self.chats[key] = chat
            chat.start()  # paused: the owner asks the next question
        self.touch()
        return key

    @per_chat
    def edit(self, key: str, operation) -> None:
        pid = key.partition("/")[0]
        registration = self._registration(pid)
        chat = self.peek(key)
        operation(chat)
        with self.lock:
            self._check_registration(pid, registration)
            if key not in self.chats:
                self.copies[key] = (safeio.regular(chat.json_path).st_mtime_ns, chat)
        self.touch()

    def rename(self, key: str, title: str) -> None:
        self.edit(key, lambda c: c.update(title=title))

    def resolve_work(self, key: str, action: str, digest: str) -> None:
        self.edit(key, lambda c: c.resolve_work(action, digest))

    @per_chat
    def delete(self, key: str, digest: str = "") -> None:
        """Only drop a verified, reviewed copy. Old or unverified work is left alone."""
        pid, cid, folder = self.split(key)
        chat = self.peek(key)
        if (chat.state.get("work") or {}).get("status") == "ready":
            chat.resolve_work("drop", digest)
        self.stop(key)
        if chat.thread:
            chat.thread.join(5)
            if chat.thread.is_alive():
                raise ValueError("chat is still stopping")
        with self.lock:
            self.chats.pop(key, None)
            trash = safeio.directory(folder.parent / ".trash", root=self.project(pid), create=True)
            target, n = trash / cid, 1
            while os.path.lexists(target):
                n += 1
                target = trash / f"{cid}-{n}"
            for attempt in range(10):  # Windows: a just-killed process may hold the folder for a moment
                try:
                    safeio.directory(folder, root=self.project(pid))
                    folder.rename(target)
                    break
                except OSError:
                    if attempt == 9:
                        raise
                    time.sleep(0.3)
            self.copies.pop(key, None)
            self.summaries.pop(key, None)
        self.touch()

    @per_chat
    def peek(self, key: str) -> Chat:
        """The live chat or a read-only copy from disk."""
        with self.lock:
            pid = key.partition("/")[0]
            registration = self._registration(pid)
            chat = self.chats.get(key)
            if chat:
                return chat
            pid, _, folder = self.split(key)
            mtime = safeio.regular(folder / "chat.json").st_mtime_ns
            cached = self.copies.get(key)
            if cached and cached[0] == mtime:
                return cached[1]
        chat = Chat.load(folder, registration[0])
        with self.lock:
            self._check_registration(pid, registration)
            self.copies[key] = (mtime, chat)
        return chat

    @per_chat
    def active(self, key: str) -> Chat:
        """A chat that runs: a stopped or saved one is loaded again (paused) and continues its sessions."""
        pid = key.partition("/")[0]
        registration = self._registration(pid)
        chat = self.peek(key)
        if chat.thread and chat.thread.is_alive():
            if not chat.stopped:
                return chat
            chat.thread.join(5)
            if chat.thread.is_alive():
                raise ValueError("chat is still stopping")
        if chat.stopped or chat.thread:
            pid, _, folder = self.split(key)
            chat = Chat.load(folder, self.project(pid), self.touch)
        chat.on_change = self.touch
        with self.lock:
            self._check_registration(pid, registration)
            self.copies.pop(key, None)
            self.chats[key] = chat
        chat.system("resumed")
        chat.note_changes()
        chat.start()
        return chat

    def say(self, key: str, text: str, attachments=None) -> None:
        self.check_files(self.split(key)[0], attachments)
        chat = self.active(key)
        prepared = prepare_attachments(attachments, chat.project)
        with self.chat_lock(key):
            if self.chats.get(key) is not chat or chat.stopped:
                raise ValueError("chat changed during attachment preparation")
            chat.owner_says(text, prepared=prepared)

    @per_chat
    def stop(self, key: str) -> None:
        with self.lock:
            chat = self.chats.get(key)
        if chat:
            chat.stop()

    def stop_all(self) -> None:
        for chat in list(self.chats.values()):
            chat.stop()
