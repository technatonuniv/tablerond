"""All projects and their chats. Running chats live in memory, saved ones are read from disk on demand; a
stopped chat is continued by loading it again.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from .config import CFG, save_settings
from .i18n import RULES
from .repo import git_changes, git_head
from . import work
from .chat import Chat, clean_members


def project_id(path: str | Path) -> str:
    return hashlib.sha1(os.path.normcase(str(Path(path).resolve())).encode("utf-8")).hexdigest()[:10]


class Room:
    """All projects and their chats; chats that run live here, the rest are read from disk on demand."""

    def __init__(self):
        self.lock = threading.RLock()
        self.rev_lock = threading.Lock()  # separate: chats bump it while holding their own lock
        self.chats: dict[str, Chat] = {}
        self.rev = 0
        self.summaries: dict[str, tuple[float, dict]] = {}
        self.copies: dict[str, tuple[float, Chat]] = {}

    def touch(self) -> None:
        with self.rev_lock:
            self.rev += 1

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

    def remove_project(self, pid: str) -> None:
        with self.lock:
            CFG["projects"] = [p for p in CFG.get("projects", []) if project_id(p) != pid]
            save_settings()
        self.touch()

    def chats_dir(self, pid: str) -> Path:
        return self.project(pid) / CFG.get("chat_dir", ".tablerond")

    def chat_folders(self, pid: str) -> list[Path]:
        try:
            return [d for d in self.chats_dir(pid).iterdir() if d.is_dir() and not d.name.startswith(".")]
        except OSError:
            return []

    def summary(self, pid: str, folder: Path) -> dict | None:
        key = f"{pid}/{folder.name}"
        live = self.chats.get(key)
        path = folder / "chat.json"
        try:
            mtime = path.stat().st_mtime
        except OSError:
            return None
        cached = self.summaries.get(key)
        if not cached or cached[0] != mtime:
            try:
                state = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None
            spent = state.get("spent") or {}
            cached = (mtime, {"id": folder.name, "key": key, "title": state.get("title") or folder.name,
                              "updated": state.get("updated") or mtime, "count": len(state.get("messages", [])),
                              "mode": state.get("mode", "discuss"), "usd": spent.get("usd") or 0,
                              "tokens": spent.get("tokens") or 0, "forked": bool(state.get("forked_from"))})
            self.summaries[key] = cached
        return dict(cached[1], status=live.status() if live else "idle", busy=list(live.busy) if live else [])

    def tree(self) -> dict:
        out = []
        for p in self.projects():
            chats = [s for s in (self.summary(p["id"], f) for f in self.chat_folders(p["id"])) if s]
            chats.sort(key=lambda c: c["updated"], reverse=True)
            out.append(dict(p, exists=Path(p["path"]).is_dir(), chats=chats))
        return {"rev": self.rev, "projects": out}

    def search(self, query: str, pid: str | None = None, limit: int = 60) -> list[dict]:
        words = [w for w in query.lower().split() if w][:8]
        if not words:
            return []
        hits = []
        for p in self.projects():
            if pid and p["id"] != pid:
                continue
            for folder in self.chat_folders(p["id"]):
                try:
                    state = json.loads((folder / "chat.json").read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                for m in state.get("messages", []):
                    low = m.get("text", "").lower()
                    if all(w in low for w in words):
                        at = low.find(words[0])
                        snippet = m["text"][max(0, at - 60):at + 140].replace("\n", " ")
                        hits.append({"key": f"{p['id']}/{folder.name}", "title": state.get("title"), "project": p["name"],
                                     "id": m["id"], "who": m["who"], "t": m.get("t"), "snippet": snippet})
        hits.sort(key=lambda h: h["t"] or 0, reverse=True)
        return hits[:limit]

    # --- chats -------------------------------------------------------------------------------------------
    def split(self, key: str) -> tuple[str, str, Path]:
        pid, _, cid = str(key).partition("/")
        if not re.fullmatch(r"[0-9a-f]{10}", pid) or not re.fullmatch(r"[\w\-]{1,64}", cid):
            raise KeyError("bad chat key")
        folder = self.chats_dir(pid) / cid
        return pid, cid, folder

    def free_folder(self, pid: str) -> Path:
        root = self.chats_dir(pid)
        base = name = time.strftime("%Y%m%d-%H%M%S")
        n = 1
        while (root / name).exists():  # a new chat never reuses a saved one
            n += 1
            name = f"{base}-{n}"
        return root / name

    def new_chat(self, pid: str, topic: str, *, lang: str = "en", first: str = "claude", max_run: int | None = None,
                 agents=None, members=None, mode: str = "discuss", web: bool = False, brief: bool = False,
                 attachments=None, roles=None, budget=None, changes=None) -> Chat:
        project = self.project(pid)
        members = clean_members(members)
        if mode in ("discuss", "blind") and len(members) < 2:
            raise ValueError("a discussion needs at least two participants")
        attachments = list(attachments or [])
        if isinstance(changes, dict):  # "discuss changes": the diff goes in as a text attachment
            attachments.insert(0, {"kind": "text", "name": "changes.diff",
                                   "content": git_changes(project, str(changes.get("base") or ""),
                                                          str(changes.get("head") or ""))})
        with self.lock:
            folder = self.free_folder(pid)
            chat = Chat.create(folder, project, topic, lang=lang if lang in RULES else "en", first=first,
                               max_run=max(1, min(100, int(max_run or CFG.get("max_run", 10)))),
                               agents=agents, members=members, mode=mode, web=web, brief=brief,
                               attachments=attachments, roles=roles, budget=budget, on_change=self.touch)
            self.chats[f"{pid}/{folder.name}"] = chat
            chat.start()
        self.touch()
        return chat

    def fork(self, key: str, mid: int) -> str:
        """A new chat with the history up to message `mid`: try another direction without losing this one."""
        pid, _, _ = self.split(key)
        src = self.peek(key)
        with src.lock:
            state = json.loads(json.dumps(src.state))
        if not 0 <= mid < len(state["messages"]):
            raise ValueError("no such message")
        with self.lock:
            folder = self.free_folder(pid)
            folder.mkdir(parents=True)
            messages = [m for m in state["messages"][:mid + 1]]
            for m in messages:
                for a in m.get("attachments") or []:
                    source = src.dir / a["file"]
                    if source.is_file():
                        (folder / "attachments").mkdir(exist_ok=True)
                        shutil.copy2(source, folder / a["file"])
            now = time.time()
            label = "ветка" if state.get("lang") == "ru" else "fork"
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

    def rename(self, key: str, title: str) -> None:
        with self.lock:
            chat = self.chats.get(key)
        if not chat:
            pid, _, folder = self.split(key)
            chat = Chat.load(folder, self.project(pid))
        chat.update(title=title)
        self.touch()

    def delete(self, key: str) -> None:
        """Move the chat folder to <chat_dir>/.trash: nothing is lost, the list gets shorter."""
        pid, cid, folder = self.split(key)
        self.stop(key)
        state = self.peek(key).state
        if (state.get("work") or {}).get("status") in ("running", "ready"):  # never leave a worktree behind
            try:
                work.drop(self.project(pid), state["work"])
            except (ValueError, OSError, subprocess.SubprocessError):
                pass
        with self.lock:
            chat = self.chats.pop(key, None)
            if chat and chat.thread:
                chat.thread.join(5)
            trash = folder.parent / ".trash"
            trash.mkdir(exist_ok=True)
            target, n = trash / cid, 1
            while target.exists():
                n += 1
                target = trash / f"{cid}-{n}"
            for attempt in range(10):  # Windows: a just-killed process may hold the folder for a moment
                try:
                    shutil.move(str(folder), str(target))
                    break
                except OSError:
                    if attempt == 9:
                        raise
                    time.sleep(0.3)
            self.copies.pop(key, None)
            self.summaries.pop(key, None)
        self.touch()

    def peek(self, key: str) -> Chat:
        """The live chat or a read-only copy from disk."""
        with self.lock:
            chat = self.chats.get(key)
            if chat:
                return chat
        pid, _, folder = self.split(key)
        mtime = (folder / "chat.json").stat().st_mtime
        cached = self.copies.get(key)
        if cached and cached[0] == mtime:
            return cached[1]
        chat = Chat.load(folder, self.project(pid))
        self.copies[key] = (mtime, chat)
        return chat

    def active(self, key: str) -> Chat:
        """A chat that runs: a stopped or saved one is loaded again (paused) and continues its sessions."""
        with self.lock:
            chat = self.chats.get(key)
            if chat and not chat.stopped and chat.thread and chat.thread.is_alive():
                return chat
            pid, _, folder = self.split(key)
            chat = Chat.load(folder, self.project(pid), self.touch)
            self.copies.pop(key, None)
            self.chats[key] = chat
            chat.start()
            chat.system("resumed")
            chat.note_changes()
            return chat

    def say(self, key: str, text: str, attachments=None) -> None:
        self.active(key).owner_says(text, attachments)

    def stop(self, key: str) -> None:
        with self.lock:
            chat = self.chats.get(key)
        if chat:
            chat.stop()

    def stop_all(self) -> None:
        for chat in list(self.chats.values()):
            chat.stop()
