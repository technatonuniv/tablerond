"""One discussion: its state file, the turn loop (who speaks, in which mode, with what prompt) and the owner's
controls. One thread per running chat; several participants may answer at once.
"""
from __future__ import annotations

import json
import math
import secrets
import subprocess
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .config import BUILTIN, CFG, GENERIC_HISTORY_CHARS, MODES, SAFE_VALUE, write_json
from .i18n import AGREED_RE, EXTRA, OWNER_MARKS, PASS_RE, ROLES, ROLE_LABELS, RULES, has_owner_mark, tr
from .registry import agent_defaults, agent_name, all_agent_ids, base_of, custom_spec
from .procs import SEAT, kill_tree
from .usage import reserve_call, limit_of, limited
from .clis import refresh_auth
from .repo import COMMIT, git, git_head, not_chats
from .attachments import prepare_attachments, prompt_images, read_attachment, save_attachments, store_attachments
from .runners import SESSION_ID, participant
from .history import SEAT_ID, read_state, remember
from . import api_access, providers, safeio, work


# Session turns need every unseen message. Pause before expanding unbounded repeated attachments.
MAX_SESSION_CHARS = 8_000_000


def title_of(topic: str) -> str:
    for line in topic.splitlines():
        line = line.strip().lstrip("#").strip()
        if line:
            return line[:80] + ("…" if len(line) > 80 else "")
    return "Chat"


def clean_agents(raw, base: dict | None = None, members=None) -> dict:
    ids = list(members or all_agent_ids())
    out = json.loads(json.dumps(base or {}))
    for who in ids:
        out.setdefault(who, agent_defaults(base_of(who)))
    if isinstance(raw, dict):
        for who in ids:
            if providers.PROFILE_ID.fullmatch(base_of(who)) or not isinstance(raw.get(who), dict):
                continue
            for key in ("model", "effort"):
                if key in raw[who]:
                    value = str(raw[who][key] or "").strip()
                    if value == "" or SAFE_VALUE.fullmatch(value):
                        out[who][key] = value
    return out


def clean_members(raw, *, strict=False) -> list[str]:
    known = all_agent_ids()
    members = []
    for m in raw if isinstance(raw, list) else []:
        m = str(m)
        if SEAT_ID.fullmatch(m) and base_of(m) in known and m not in members:
            members.append(m)
    # A stale explicit selection must never silently reroute a prompt to the fallback CLIs.
    if strict and raw is not None:
        if not members or members != raw or len(members) > 8:
            raise ValueError("invalid or unavailable participants")
        for who in members:
            base = base_of(who)
            if providers.PROFILE_ID.fullmatch(base) and not providers.ready(providers.profile(base)):
                raise ValueError("API participant unavailable")
    return members[:8] or ["claude", "codex"]


def clean_roles(raw, members) -> dict:
    out = {}
    for who, role in (raw.items() if isinstance(raw, dict) else []):
        role = " ".join(str(role or "").split())[:300]
        if who in members and role:
            out[who] = role
    return out


def clean_budget(raw) -> dict:
    raw = raw if isinstance(raw, dict) else {}
    try:
        dollars = float(raw.get("usd") or 0)
        if not math.isfinite(dollars):
            raise ValueError("invalid dollar amount")
        return {"tokens": max(0, int(raw.get("tokens") or 0)), "usd": max(0.0, round(dollars, 6))}
    except (TypeError, ValueError, OverflowError):
        raise ValueError("bad budget")


class Chat:
    """One discussion: its state file, its turn loop and the running agent processes."""

    def __init__(self, folder: Path, project: Path, state: dict, on_change=None):
        self.dir, self.project, self.state = folder, project, state
        self.json_path, self.md_path = folder / "chat.json", folder / "transcript.md"
        self.lock = threading.Condition()
        self.on_change = on_change or (lambda: None)
        self.paused = True
        self.stopped = False
        self.busy: list[str] = []
        self.live: dict[str, dict] = {}
        self.extras: dict[str, dict] = {}
        self.run = 0
        self.passes = 0
        self.procs: dict[str, subprocess.Popen] = {}
        self.summary_by: str | None = None
        self.verdict_by: str | None = None
        self.work_by: str | None = None  # work mode: the seat that makes the changes next
        self.api_allowed: dict[str, str] = {}
        self.api_reviews = api_access.Approvals()
        self.api_reserved = 0  # pending USD reservations in providers.UNIT
        self._grant: object | None = None  # issued once for an explicit, in-process work request
        self._review: work.Review | None = None
        self._discard = secrets.token_hex(16)
        self.pause_after_summary = False
        self.thread: threading.Thread | None = None
        for key, value in (("members", ["claude", "codex"]), ("mode", "discuss"), ("phase", "discuss"),
                           ("web", False), ("brief", False), ("queue", []), ("pins", []), ("usage", {}),
                           ("seen", {}), ("sessions", {}), ("agents", {}), ("roles", {}), ("reset", []),
                           ("budget", {"tokens": 0, "usd": 0}), ("spent", {"tokens": 0, "usd": 0.0, "by": {}})):
            state.setdefault(key, json.loads(json.dumps(value)))
        # Presentation fallback only. Never resolve a profile, model or permission from project data.
        saved = state.get("api_names")
        state["api_names"] = {k: v[:40] for k, v in saved.items()
                              if providers.PROFILE_ID.fullmatch(k) and isinstance(v, str)} if isinstance(saved, dict) else {}
        for ident in self.api_ids():
            if p := providers.profile(ident):
                state["api_names"][ident] = p["name"]
        for who in state["members"]:
            state["seen"].setdefault(who, 0)
        # A saved job is history, never a new command. Only owner actions on this instance populate the queue.
        state["queue"] = []
        w = state.get("work")
        if w and isinstance(w, dict) and w.get("status") in ("running", "ready", "interrupted", "error"):
            w.pop("review", None)
            try:
                work.registered(project, folder.name, w)
            except (OSError, KeyError, TypeError, ValueError):
                w["status"] = "unverified"
            else:
                w["status"] = "interrupted"  # force a fresh comparison after a restart
        elif w is not None and not isinstance(w, dict):
            state["work"] = None

    @property
    def proc(self) -> subprocess.Popen | None:  # the first running process (kept for simple callers)
        return next(iter(self.procs.values()), None)

    @property
    def lang(self) -> str:
        lang = self.state.get("lang")
        return lang if isinstance(lang, str) and lang in RULES else "en"

    @property
    def members(self) -> list[str]:
        return self.state["members"]

    @classmethod
    def create(cls, folder: Path, project: Path, topic: str, *, lang: str, first: str, max_run: int,
               agents: dict, members=None, mode: str = "discuss", web: bool = False, brief: bool = False,
               attachments=None, roles=None, budget=None, on_change=None, prepared=None, api_consent=None) -> "Chat":
        state = cls._initial(folder, project, title_of(topic), lang=lang, first=first, max_run=max_run, agents=agents,
                             members=members, mode=mode, web=web, brief=brief, roles=roles, budget=budget)
        mode = state["mode"]
        chat = cls(folder, project, state, on_change)
        chat.paused = False
        if not CFG.get("demo"):
            chat.allow_api(sorted(chat.pending_api()), api_consent)
        if prepared is None:
            prepared = prepare_attachments(attachments, project)
        files = store_attachments(folder, prepared, project)
        chat.add("owner", topic, attachments=files)
        if mode == "ask":
            state["ask_round"] = True
        return chat

    @staticmethod
    def _initial(folder: Path, project: Path, title: str, *, lang: str, first: str, max_run: int, agents: dict,
                 members, mode: str, web: bool, brief: bool, roles, budget) -> dict:
        members = clean_members(members, strict=True)
        if first in members:  # the first speaker leads the order
            members = members[members.index(first):] + members[:members.index(first)]
        now = time.time()
        mode = mode if mode in MODES else "discuss"
        safeio.directory(folder, root=project, create=True)
        return {"format": 4, "id": folder.name, "title": title, "created": now, "updated": now,
                "lang": lang, "first": members[0], "next": members[0], "max_run": max_run,
                "members": members, "mode": mode, "phase": "blind" if mode == "blind" else "discuss",
                "web": bool(web), "brief": bool(brief), "agents": clean_agents(agents, members=members),
                "roles": clean_roles(roles, members), "budget": clean_budget(budget),
                "spent": {"tokens": 0, "usd": 0.0, "by": {}}, "git_head": git_head(project),
                "sessions": {}, "seen": {a: 0 for a in members}, "usage": {}, "messages": [], "queue": [], "pins": [],
                "reset": []}

    @classmethod
    def imported(cls, folder: Path, project: Path, title: str, history: list[dict], provenance: dict, *, lang: str,
                 first: str, max_run: int, agents: dict, members=None, mode: str = "discuss", roles=None, budget=None,
                 on_change=None) -> "Chat":
        """A paused chat that starts with a labelled, immutable history segment from the library. Historical
        speakers are shown but never become participants; nothing runs before the owner sends a message, and
        the chat inherits no sessions, web access, queue, approvals or work grants."""
        state = cls._initial(folder, project, title[:120], lang=lang, first=first, max_run=max_run, agents=agents,
                             members=members, mode=mode, web=False, brief=False, roles=roles, budget=budget)
        now = time.time()
        for item in history:
            state["messages"].append({"id": len(state["messages"]), "who": "history", "text": item["text"],
                                      "t": item["t"] if isinstance(item.get("t"), (int, float)) and
                                      0 <= item["t"] < 32_503_680_000 else now, "history": item["history"]})
        state["imported"] = provenance
        chat = cls(folder, project, state, on_change)  # paused until the owner writes
        chat.save()
        chat.system("imported", n=len(history), chats=len(provenance.get("threads") or []))
        return chat

    @classmethod
    def load(cls, folder: Path, project: Path, on_change=None) -> "Chat":
        state = read_state(folder, project, continuation=True)
        state["id"] = folder.name
        state["lang"] = state["lang"] if isinstance(state.get("lang"), str) and state["lang"] in RULES else "en"
        members = state["members"]
        state["agents"] = clean_agents(state.get("agents"), members=members)
        state["roles"] = clean_roles(state.get("roles"), members)
        state["budget"] = clean_budget(state.get("budget"))
        state["max_run"] = max(1, min(100, int(state.get("max_run") or CFG.get("max_run", 10))))
        state["next"] = state.get("next") if state.get("next") in members else members[0]
        state["sessions"] = {m: s for m, s in (state.get("sessions") or {}).items()
                             if m in members and isinstance(s, str) and SESSION_ID.fullmatch(s)}
        if not COMMIT.fullmatch(str(state.get("git_head") or "")):
            state["git_head"] = None
        return cls(folder, project, state, on_change)

    def api_ids(self) -> set[str]:
        return {base_of(m) for m in self.members if providers.PROFILE_ID.fullmatch(base_of(m))}

    def pending_api(self) -> dict:
        if CFG.get("demo") or not self.api_ids():
            return {}
        pending = {}
        for ident in self.api_ids():
            rule = providers.rule(self.project, ident)
            if rule["level"] == "chat" and self.api_allowed.get(ident) != rule["revision"]:
                pending[ident] = rule["revision"]
        return pending

    def allow_api(self, ids, consent=None) -> None:
        with self.lock:
            if self.stopped:
                raise ValueError("apiReviewExpired")
            pending = self.pending_api()
            if (not isinstance(ids, list) or not all(isinstance(s, str) for s in ids)
                    or set(ids) != pending.keys() or not all(providers.ready(providers.profile(s)) for s in ids)
                    or (consent is not None and consent != pending)):
                raise ValueError("apiProfileChanged")
            self.api_allowed.update(pending)
        self.on_change()

    def start(self) -> None:
        self.thread = threading.Thread(target=self.loop, daemon=True, name=f"chat-{self.dir.name}")
        self.thread.start()

    # --- state -----------------------------------------------------------------------------------------
    def add(self, who: str, text: str, key: str | None = None, args: dict | None = None, **extra) -> dict:
        with self.lock:
            msgs = self.state["messages"]
            msg = {"id": len(msgs), "who": who, "text": text.strip(), "t": time.time()}
            if key:
                msg["key"], msg["args"] = key, args or {}
            msg.update({k: v for k, v in extra.items() if v})
            msgs.append(msg)
            self.save()
            self.lock.notify_all()
        self.on_change()
        return msg

    def system(self, key: str, **args) -> None:
        self.add("system", tr(self.lang, key, **args), key, args)

    def role_text(self, who: str) -> str:
        role = self.state.get("roles", {}).get(who, "")
        preset = ROLES.get(role)
        return preset[self.lang if self.lang in preset else "en"] if preset else role

    def name(self, who: str) -> str:
        if who == "history":
            return tr(self.lang, "historySpeaker")
        name = agent_name(who, self.lang)
        base, _, seat = who.partition("~")
        if not providers.profile(base) and base in self.state["api_names"]:
            name = self.state["api_names"][base] + (f" {seat}" if seat else "")
        role = self.state.get("roles", {}).get(who, "")
        if role:
            label = ROLE_LABELS.get(role, {}).get(self.lang) or ROLE_LABELS.get(role, {}).get("en") or role[:24]
            name += f" · {label}"
        return name

    def save(self) -> None:
        self.state["updated"] = time.time()
        raw = write_json(self.json_path, self.state, root=self.project)
        remember(self.dir, self.project, raw)
        lines = [f"# {self.state['title']}", "", f"_{tr(self.lang, 'project')}: {self.project.name}_", ""]
        for m in self.state["messages"]:
            stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(m["t"]))
            mark = " (superseded)" if m.get("superseded") else f" ({m['kind']})" if m.get("kind") in ("summary", "verdict") else ""
            speaker = self.name(m["who"])
            if m["who"] == "history" and (m.get("history") or {}).get("author"):
                speaker += f" · {m['history']['author']}"
            lines += [f"## {speaker} — {stamp}{mark}", "", m["text"], ""]
            for a in m.get("attachments") or []:
                lines += [f"- {tr(self.lang, 'attachment')}: [{a.get('path') or a['name']}]({a['file']})", ""]
        safeio.write_bytes(self.md_path, "\n".join(lines).encode("utf-8"), root=self.project)

    def status(self) -> str:
        if self.stopped or not (self.thread and self.thread.is_alive()):
            return "idle"
        if self.busy:
            return "busy"
        if self.summary_by or self.verdict_by or self.work_by or self.state.get("queue"):
            return "running"
        if self.paused or self.run >= self.max_run:
            return "paused"
        if self.state["mode"] == "ask" and not self.state.get("ask_round"):
            return "paused"
        return "running"

    @property
    def max_run(self) -> int:
        return int(self.state.get("max_run") or CFG.get("max_run", 10))

    def set_usage(self, who: str, usage: dict) -> None:
        with self.lock:
            self.state["usage"][who] = {k: v for k, v in usage.items() if v is not None}

    def add_spend(self, who: str, tokens: int = 0, usd: float = 0.0) -> None:
        with self.lock:
            spent = self.state["spent"]
            spent["tokens"] = int(spent.get("tokens", 0)) + int(tokens or 0)
            spent["usd"] = round(float(spent.get("usd", 0)) + float(usd or 0), 12)
            mine = spent.setdefault("by", {}).setdefault(who, {"tokens": 0, "usd": 0.0})
            mine["tokens"] += int(tokens or 0)
            mine["usd"] = round(mine["usd"] + float(usd or 0), 12)

    def over_budget(self) -> str:
        budget, spent = self.state.get("budget") or {}, self.state["spent"]
        if budget.get("usd") and spent.get("usd", 0) >= budget["usd"]:
            precision = 6 if budget["usd"] != round(budget["usd"], 2) else 2
            return f"${spent['usd']:.{precision}f} / ${budget['usd']:.{precision}f}"
        if budget.get("tokens") and spent.get("tokens", 0) >= budget["tokens"]:
            return f"{spent['tokens']:,} / {budget['tokens']:,} tokens"
        return ""

    def note_changes(self) -> None:
        """Tell the participants what was committed in the project since the chat last looked."""
        head, old = git_head(self.project), self.state.get("git_head")
        if head and isinstance(old, str) and COMMIT.fullmatch(old) and head != old:
            log = (git(self.project, "log", "--oneline", "-n", "30", f"{old}..{head}", *not_chats(self.project)) or "").strip()
            stat = (git(self.project, "diff", "--no-ext-diff", "--no-textconv", "--stat",
                        f"{old}..{head}", *not_chats(self.project)) or "").strip()
            if log or stat:
                self.system("changes_since", log=log[:4000], stat=stat[-4000:])
        if head:
            self.state["git_head"] = head

    # --- owner controls --------------------------------------------------------------------------------
    def addressed(self, text: str) -> list[str]:
        names = {who: {who.lower(), who.replace("~", "-").lower(), agent_name(who, self.lang).lower().replace(" ", "-"),
                       self.name(who).lower()} for who in self.members}
        found = []
        for token in re.findall(r"(?<![\w@])@([\w-]+)", text[:400]):
            for who, keys in names.items():
                if token.lower() in keys and who not in found:
                    found.append(who)
        return found

    def owner_says(self, text: str, attachments=None, *, prepared=None) -> None:
        if prepared is None:
            prepared = prepare_attachments(attachments, self.project)
        safeio.directory(self.dir, root=self.project)
        files = store_attachments(self.dir, prepared, self.project)
        targets = self.addressed(text)
        self.note_changes()
        self.add("owner", text, attachments=files, addressed=targets)
        with self.lock:
            self.run, self.passes = 0, 0
            if targets:  # only the addressed answer, then the chat waits for the user
                self.state["queue"] += [{"who": w, "kind": "turn"} for w in targets]
                self.paused = True
            else:
                self.paused = False
                if self.state["mode"] == "ask":
                    self.state["ask_round"] = True
            self.save()
            self.lock.notify_all()
        self.on_change()

    def set_paused(self, value: bool) -> None:
        with self.lock:
            self.paused = value
            if not value:
                self.run, self.passes = 0, 0
            self.lock.notify_all()
        self.on_change()

    def ask(self, who: str) -> None:
        if who not in self.members:
            raise ValueError("not a participant of this chat")
        with self.lock:
            # A second click (or a second client) while the same turn still waits must not buy a second reply.
            if {"who": who, "kind": "turn"} in self.state["queue"]:
                return
            self.state["queue"].append({"who": who, "kind": "turn"})
            self.save()
            self.lock.notify_all()
        self.on_change()

    def redo(self, mid: int) -> None:
        with self.lock:
            msgs = self.state["messages"]
            if not 0 <= mid < len(msgs) or msgs[mid]["who"] not in self.members or msgs[mid].get("superseded"):
                raise ValueError("this message cannot be answered again")
            msgs[mid]["superseded"] = True
            self.state["queue"].append({"who": msgs[mid]["who"], "kind": "redo"})
            self.save()
            self.lock.notify_all()
        self.on_change()

    def summarize(self, who: str | None = None, pause_after: bool = True) -> None:
        with self.lock:
            self.summary_by = who if who in self.members else self.members[0]
            self.pause_after_summary = pause_after
            self.lock.notify_all()
        self.on_change()

    def judge(self, who: str, consent=None) -> None:
        """A verdict by an arbiter: any available participant, also one who did not take part."""
        if base_of(who) not in all_agent_ids():
            raise ValueError("unknown participant")
        with self.lock:
            if self.stopped:
                raise ValueError("apiReviewExpired")
            if p := providers.profile(base_of(who)):
                rule = providers.rule(self.project, p["id"])
                if rule["level"] == "chat" and not CFG.get("demo"):
                    if consent is not None and consent != rule["revision"] and self.api_allowed.get(p["id"]) != rule["revision"]:
                        raise ValueError("apiProfileChanged")
                    self.api_allowed[p["id"]] = rule["revision"]
                self.state["api_names"][p["id"]] = p["name"]
            self.verdict_by = who
            self.lock.notify_all()
        self.on_change()

    def toggle_pin(self, mid: int) -> None:
        with self.lock:
            pins = self.state["pins"]
            if mid in pins:
                pins.remove(mid)
            elif 0 <= mid < len(self.state["messages"]):
                pins.append(mid)
            self.save()
        self.on_change()

    def update(self, agents=None, max_run=None, mode=None, web=None, brief=None, budget=None, roles=None,
               title=None) -> None:
        with self.lock:
            if agents is not None:
                self.state["agents"] = clean_agents(agents, self.state.get("agents"), self.members)
            if max_run:
                self.state["max_run"] = max(1, min(100, int(max_run)))
            if mode in MODES and mode != self.state["mode"]:
                self.state["mode"] = mode
                self.state["phase"] = "discuss"
                self.state["ask_round"] = False
            if web is not None:
                self.state["web"] = bool(web)
            if brief is not None:
                self.state["brief"] = bool(brief)
            if budget is not None:
                self.state["budget"] = clean_budget(budget)
            if roles is not None:
                self.state["roles"] = clean_roles(roles, self.members)
            if title is not None:
                title = " ".join(str(title).split())[:120]
                if not title:
                    raise ValueError("empty title")
                self.state["title"] = title
            self.save()
            self.lock.notify_all()
        self.on_change()

    def stop(self, *, record=True) -> None:
        with self.lock:
            if self.stopped:
                return
            self.stopped = True
            self.api_allowed.clear()
            self.api_reviews.pending.clear()
            procs = list(self.procs.values())
            self._grant = self.work_by = None
            if (self.state.get("work") or {}).get("status") == "running":
                self.state["work"]["status"] = "interrupted"
            self.lock.notify_all()
        for proc in procs:
            kill_tree(proc)
        if record:
            self.system("stopped")

    # --- turns -----------------------------------------------------------------------------------------
    def has_work(self) -> bool:
        priority = self.summary_by or self.verdict_by or self.work_by or self.state["queue"]
        if self.paused and not priority:
            return False
        spent = self.over_budget()
        if spent:
            self.paused = True
            self.cancel_pending()
            self.system("budget", spent=spent)
            return False
        if priority:
            return True
        if self.state["mode"] == "ask":
            return bool(self.state.get("ask_round"))
        if self.run >= self.max_run:
            self.paused = True
            self.system("auto_pause", n=self.max_run)
            return False
        return True

    def cancel_pending(self) -> None:
        self.summary_by = self.verdict_by = None
        self.state["queue"].clear()
        if self.work_by:
            self.state["work"]["status"] = "interrupted"
            self._grant = self.work_by = None

    def plan(self) -> list[dict]:
        """Reserve daily calls before running any seat, including summaries, multiple seats and manual turns."""
        if self.over_budget():
            return []
        turns = self._plan()
        allowed = []
        for t in turns:
            base = base_of(t["who"])
            # API calls reserve count and money together immediately before dispatch.
            if (providers.PROFILE_ID.fullmatch(base) and not CFG.get("demo")) or reserve_call(base):
                allowed.append(t)
            else:
                if t["kind"] == "work":
                    self.state["work"]["status"] = "interrupted"
                    self._grant = None
                self.system("limit", who=self.name(t["who"]), n=limit_of(base))
        if turns and not allowed:
            self.paused = True
        return allowed

    def _plan(self) -> list[dict]:
        upto = len(self.state["messages"])
        if self.work_by:
            who, self.work_by = self.work_by, None
            return [self.turn(who, "work", upto, grant=self._grant)]
        if self.verdict_by:
            who, self.verdict_by = self.verdict_by, None
            return [self.turn(who, "verdict", upto)]
        if self.summary_by:
            who, self.summary_by = self.summary_by, None
            return [self.turn(who, "summary", upto)]
        if self.state["queue"]:
            item = self.state["queue"].pop(0)
            if item.get("who") not in self.members or item.get("kind") not in ("turn", "redo"):
                return []
            return [self.turn(item["who"], item["kind"], upto)]
        mode = self.state["mode"]
        if mode == "ask" or (mode == "blind" and self.state.get("phase") == "blind"):
            self.state["ask_round"] = False
            if mode == "blind":
                self.state["phase"] = "discuss"
            ready = [w for w in self.members if not self.skip_limited(w)]
            if not ready:
                self.paused = True
                self.system("all_limited")
            return [self.turn(w, "independent", upto) for w in ready]
        for _ in range(len(self.members)):
            who = self.state["next"] if self.state["next"] in self.members else self.members[0]
            if not self.skip_limited(who):
                return [self.turn(who, "turn", upto)]
            self.state["next"] = self.after(who)
        self.paused = True
        self.system("all_limited")
        return []

    def skip_limited(self, who: str) -> bool:
        if providers.PROFILE_ID.fullmatch(base_of(who)) and not CFG.get("demo"):
            p = providers.profile(base_of(who))
            if p and p["date"] == time.strftime("%Y-%m-%d") and p["calls"] >= p["daily"]:
                self.system("limit", who=self.name(who), n=p["daily"])
                return True
            return False
        if limited(base_of(who)):
            self.system("limit", who=self.name(who), n=limit_of(base_of(who)))
            return True
        return False

    def after(self, who: str) -> str:
        members = self.members
        return members[(members.index(who) + 1) % len(members)] if who in members else members[0]

    def stateful(self, who: str) -> bool:
        """Whether the participant keeps a session, so a turn carries only what it has not seen."""
        base = base_of(who)
        if base in BUILTIN:
            return True
        spec = custom_spec(base)
        return bool(spec and spec.get("resume_args") and spec.get("session_field"))

    def turn(self, who: str, kind: str, upto: int, *, grant=None) -> dict:
        if kind == "work" and (grant is None or grant is not self._grant):
            raise ValueError("work requires explicit approval")
        access = None
        ident = base_of(who)
        if providers.PROFILE_ID.fullmatch(ident):
            access = providers.rule(self.project, ident)
            if not CFG.get("demo") and access["level"] == "chat" and self.api_allowed.get(ident) != access["revision"]:
                raise ValueError(tr(self.lang, "apiApproval"))
        msgs = self.state["messages"][:upto]
        reset = who in self.state["reset"]
        outsider = who not in self.members  # an arbiter from outside the discussion
        if reset:  # its context was nearly full: a fresh session with the chat so far
            self.state["reset"].remove(who)
            self.state["sessions"].pop(who, None)
            self.state["seen"][who] = 0
        if outsider:
            self.state["sessions"].pop(who, None)
        # a work turn runs in another folder with its own fresh session, so it gets the whole chat
        stateless = reset or outsider or kind == "work" or not self.stateful(who)
        seen = 0 if stateless else self.state["seen"].get(who, 0)
        if stateless:
            base = list(msgs)
        else:
            base = [m for m in msgs[seen:] if m["who"] != who]
        base = [m for m in base if not m.get("superseded")]
        # independent answers never see the others; a summary, verdict or work turn sees everything
        if kind == "independent" or (self.state["mode"] == "ask" and kind in ("turn", "redo")):
            base = [m for m in base if m["who"] not in self.members or m["who"] == who]
        images = []
        prompt = self.prompt(who, base, kind, stateless=stateless, reset=reset,
                             first=stateless or seen == 0, images=images, access=access)
        return {"who": who, "kind": kind, "upto": upto, "prompt": prompt, "images": images,
                "grant": grant, "access": access}

    def render(self, m: dict, images: list | None = None, *, text_only=False, access=None) -> str:
        if m["who"] == "history":  # reference material from the library, labelled with its original speaker
            origin = m.get("history") or {}
            label = " · ".join(str(x) for x in (self.name("history"), origin.get("author"), origin.get("source")) if x)
            return f"[{label}]\n{m['text']}"
        parts = [f"[{self.name(m['who'])}]\n{m['text']}"]
        if m["who"] == "system":
            return parts[0]
        for a in m.get("attachments") or []:
            if text_only and a.get("kind") == "image":
                parts.append(tr(self.lang, "apiImage"))
                continue
            if access and not api_access.include_attachment(a, access):
                continue
            try:
                path, data = read_attachment(self.dir, self.project, a)
            except FileNotFoundError:
                parts.append("(missing)")
                continue
            if a.get("kind") == "image":
                parts.append(tr(self.lang, "image", path=path))
                if images is not None:
                    images.append(str(path))
            else:
                content = data.decode("utf-8", "replace")
                label = tr(self.lang, {"page": "page", "file": "file"}.get(a.get("kind"), "attachment"))
                parts.append(f"{label}: {a.get('path') or a['name']}\n```\n{content}\n```")
        return "\n\n".join(parts)

    def _history(self, fresh: list[dict], stateless: bool, api: bool, access, images) -> str:
        # Work backwards so discarded messages never open files or add CLI image arguments.
        remaining = GENERIC_HISTORY_CHARS if stateless else MAX_SESSION_CHARS
        chunks, image_groups = [], []
        truncated = False
        for message in reversed(fresh):
            if api_access.local_only(message):
                continue
            if remaining == 0:
                truncated = True
                break
            if len(message["text"]) > remaining:
                if not stateless:
                    raise ValueError(tr(self.lang, "historyTooLong"))
                message = dict(message, text=message["text"][-remaining:])
            paths = []
            piece = self.render(message, paths, text_only=api, access=access)
            if chunks:
                piece += "\n\n"
            if len(piece) > remaining:
                truncated = True
                piece = piece[-remaining:]
                paths = [path for path in paths if path in piece]
            chunks.append(piece)
            if paths:
                image_groups.append(paths)
            remaining -= len(piece)
        if truncated and not stateless:
            raise ValueError(tr(self.lang, "historyTooLong"))
        if images is not None:
            for paths in reversed(image_groups):
                images.extend(paths)
        return ("…\n" if truncated else "") + "".join(reversed(chunks))

    def prompt(self, who: str, fresh: list[dict], kind: str = "turn", *, stateless: bool = False,
               reset: bool = False, first: bool = True, images: list | None = None, access=None) -> str:
        lang, name = self.lang, self.name(who)
        api = bool(providers.PROFILE_ID.fullmatch(base_of(who)))
        extra = EXTRA.get(lang, EXTRA["en"])
        head = ""
        if first:  # the first turn of a participant (every turn without a session) carries the rules
            names = ", ".join(self.name(w) for w in self.members)
            head = RULES[lang if lang in RULES else "en"].format(
                mark=OWNER_MARKS.get(lang, OWNER_MARKS["en"]), members=names,
                access=tr(lang, "apiContext" if api else "cliContext"))
            head += "\n\n" + tr(lang, "you_are", who=name)
            if self.role_text(who):
                head += "\n" + tr(lang, "role", role=self.role_text(who))
            head += "\n\n"
        notes = []
        if kind == "independent":
            notes.append(extra["ask" if self.state["mode"] == "ask" else "blind"])
        elif self.state["mode"] == "blind" and self.state["seen"].get(who, 0) <= self._blind_end() and kind == "turn":
            notes.append(extra["after_blind"])
        if self.state.get("brief") and kind not in ("summary", "verdict", "work"):
            notes.append(extra["brief"])
        if self.state.get("web") and not api:
            notes.append(extra["web"])
        if reset:
            notes.append(extra["reset"])
        if kind in ("redo", "summary", "verdict", "work"):
            notes.append(extra[kind])
        if kind == "work" and (self.state.get("work") or {}).get("note"):
            notes.append(self.state["work"]["note"])
        if api:
            access = access or providers.rule(self.project, base_of(who))
            fresh = [m for m in fresh if api_access.include_message(m, access)]
        body = self._history(fresh, stateless, api, access, images) or tr(lang, "none")
        header = tr(lang, "history" if stateless else "header")
        tail = "\n\n" + "\n".join(notes) if notes else ""
        return head + header + "\n\n" + body + tail + "\n\n" + tr(lang, "your_turn", who=name)

    def _blind_end(self) -> int:
        """Index after the blind round: the first message that is not the topic or a blind answer."""
        msgs = self.state["messages"]
        i = 1
        while i < len(msgs) and msgs[i]["who"] in self.members and msgs[i].get("kind") == "blind":
            i += 1
        return i

    def call(self, t: dict) -> tuple[dict, str | None, str | None]:
        who = t["who"]
        SEAT.who, SEAT.workdir = who, None
        try:
            if t["kind"] == "work":
                with self.lock:
                    if self.stopped or self._grant is None or t.get("grant") is not self._grant or who not in self.members:
                        raise ValueError("no approved work request")
                    self._grant = None
                    SEAT.workdir = work.authorize(self.project, self.dir.name, self.state["work"], who)
            if t.get("access"):
                def current():
                    ident = base_of(who)
                    return (providers.ready(providers.profile(ident)) and
                            providers.rule(self.project, ident) == t["access"])
                self.api_reviews.wait(self, t, current)
            with prompt_images(self.dir, self.project, t["images"], t["prompt"]) as (prompt, images):
                if self.stopped:
                    raise RuntimeError("stopped")
                self.extras[who] = {"images": images, "access": t.get("access")}
                return t, participant(who)(self, prompt), None
        except Exception as error:  # keep the chat alive; the user decides what to do
            return t, None, str(error)[:800]
        finally:
            self.extras.pop(who, None)
            SEAT.who = SEAT.workdir = None

    def loop(self) -> None:
        while True:
            try:
                if self._step():
                    return
            except OSError as exc:
                # A failed save (a full disk, a locked file) anywhere in a step, in a reply or in a status
                # message such as the automatic pause, pauses the chat with a reason instead of ending its
                # thread and leaving it looking idle.
                with self.lock:
                    self.busy, self.live = [], {}
                    self.paused = True
                    self.cancel_pending()
                    try:
                        self.system("failed", who="Tablerond", error=str(exc)[:400])
                    except OSError:
                        pass  # the message stays in memory and is shown; the next save writes it
                self.on_change()

    def _step(self) -> bool:
        """One round: wait for work, run the planned turns, apply the replies. True when the chat stopped."""
        with self.lock:
            while not self.stopped and not self.has_work():
                self.lock.wait()
            if self.stopped:
                return True
            try:
                turns = self.plan()
            except (ValueError, KeyError, TypeError, OSError) as exc:
                self.paused = True
                self.cancel_pending()
                if (self.state.get("work") or {}).get("status") == "running":
                    self.state["work"]["status"] = "interrupted"
                    self._grant = None
                self.system("failed", who="Tablerond", error=str(exc)[:400])
                return False
            if not turns:
                return False
            self.busy = [t["who"] for t in turns]
            self.live = {t["who"]: {"text": "", "activity": [], "t": time.time(), "kind": t["kind"]} for t in turns}
        self.on_change()
        if len(turns) == 1:
            results = [self.call(turns[0])]
        else:
            with ThreadPoolExecutor(max_workers=len(turns)) as pool:
                results = list(pool.map(self.call, turns))
        with self.lock:
            self.busy, self.live = [], {}
            if self.stopped:
                return True
            self.apply(results)
        return False

    def apply(self, results: list) -> None:
        failed = False
        for t, reply, error in results:
            who = t["who"]
            if error is not None:
                failed = True
                self.system("failed", who=self.name(who), error=error)
                if t["kind"] == "work":  # it may have changed files before failing: let the user decide
                    self.finish_work(who, None)
                # an expired sign-in is the usual cause: show the real state next to the participant
                threading.Thread(target=refresh_auth, args=(base_of(who), self.on_change), daemon=True).start()
                continue
            if t["kind"] == "work":  # its own session in its own folder: the discussion state stays as it was
                self.finish_work(who, reply or "")
                continue
            with self.lock:
                self.state["seen"][who] = t["upto"]
                if t["kind"] not in ("summary", "verdict"):
                    self.run += 1
                if t["kind"] in ("turn", "redo"):
                    self.state["next"] = self.after(who)
            kind = {"summary": "summary", "verdict": "verdict",
                    "independent": "blind" if self.state["mode"] == "blind" else "answer"}.get(t["kind"])
            self.add(who, reply or "", kind=kind)
            if t["kind"] in ("summary", "verdict"):
                try:
                    safeio.write_bytes(self.dir / f"{t['kind']}.md",
                                       f"# {self.state['title']}\n\n{reply}\n".encode("utf-8"), root=self.project)
                except (ValueError, OSError) as exc:
                    failed = True
                    self.system("save_error", error=str(exc)[:400])
            usage = self.state["usage"].get(who) or {}
            limit = float(CFG.get("context_reset", 0.8) or 0)
            if (limit and who in self.members and usage.get("used") and usage.get("window")
                    and usage["used"] / usage["window"] >= limit and who not in self.state["reset"]):
                with self.lock:
                    self.state["reset"].append(who)
                self.system("context_reset", who=self.name(who))
        with self.lock:
            replies = [(t, r) for t, r, e in results if e is None]
            if failed or any(has_owner_mark(r or "") for _, r in replies):
                self.paused = True
            if any(t["kind"] in ("verdict", "work") for t, _ in replies):
                self.paused = True
            if any(t["kind"] == "summary" for t, _ in replies) and self.pause_after_summary:
                self.paused = True
            if replies and all(PASS_RE.match((r or "").strip()) for _, r in replies):
                self.passes += len(replies)
            elif replies:
                self.passes = 0
            if self.passes >= len(self.members) and self.state["mode"] != "ask":
                self.passes = 0
                self.paused = True
                self.system("no_progress")
            if self.state["mode"] != "ask" and not self.paused and self.everyone_agreed():
                self.system("agreed")
                self.summary_by, self.pause_after_summary = self.members[0], True
            self.save()
            self.lock.notify_all()
        self.on_change()

    # --- work mode (optional; see work.py for the safety model) ---------------------------------------
    def start_work(self, who: str, note: str = "") -> None:
        with self.lock:
            if not work.enabled():
                raise ValueError("work mode is off: turn it on in the settings first")
            if who not in self.members or not work.can_work(who):
                raise ValueError("only Claude or Codex taking part in this chat can make changes")
            if self.stopped or self.work_by or (self.state.get("work") or {}).get("status") in (
                    "running", "ready", "interrupted", "error"):
                raise ValueError("this chat already has pending changes or is stopped")
            if self.over_budget() or limited(base_of(who)):
                raise ValueError("budget or daily limit reached")
            info = work.create(self.project, self.dir.name, who)
            info["note"] = " ".join(str(note or "").split())[:2000]
            self.state["work"] = info
            self._discard = secrets.token_hex(16)
            self._review = None
            self.system("work_started", who=self.name(who), branch=info["branch"])
            self._grant = object()
            self.work_by = who
            self.lock.notify_all()

    def work_view(self) -> dict | None:
        info = self.state.get("work")
        if not info:
            return None
        out = {k: info.get(k) for k in ("status", "branch", "by", "stat", "error")}
        if self._review and info.get("status") == "ready":
            out["review"] = self._review.digest
        elif info.get("status") in ("error", "interrupted"):
            out["discard"] = self._discard
        return out

    def reviewed_patch(self, digest: str) -> bytes:
        with self.lock:
            if not self._review or self._review.digest != digest:
                raise ValueError("preview has expired")
            return self._review.patch

    def _work_error(self, error: Exception) -> None:
        self._review = None
        self._discard = secrets.token_hex(16)
        self.state["work"].update(status="error", error=str(error)[:400])
        self.paused = True
        self.system("work_error", error=self.state["work"]["error"])

    def finish_work(self, who: str, reply: str | None) -> None:
        with self.lock:
            if self.stopped:
                return
            self._preview(who, reply)

    def _preview(self, who: str, reply: str | None) -> None:
        w = self.state["work"]
        self._review = None
        try:
            comparison = work.review(self.project, self.dir.name, w)
            if not comparison.patch:
                work.resolve(self.project, self.dir.name, w, "drop", comparison, self.state["title"])
                w["status"] = "empty"
                if reply:
                    self.add(who, reply, kind="work")
                self.system("work_empty", who=self.name(who))
                return
            files = save_attachments(self.dir, [{"kind": "text", "name": "work.diff",
                                                 "content": comparison.excerpt()}], self.project)
            w["stat"] = comparison.stat[-3000:]
            w.pop("error", None)
            self.add(who, reply or (tr(self.lang, "attachment") + ": work.diff"), kind="work", attachments=files)
            self._review = comparison
            w["status"] = "ready"
            self.system("work_ready", branch=w["branch"], stat=w["stat"])
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            self._work_error(exc)

    def resolve_work(self, action: str, digest: str = "") -> None:
        """Review tokens live only in memory. Loading a chat can never authorize an acceptance."""
        with self.lock:
            w = self.state.get("work") or {}
            if w.get("status") not in ("ready", "error", "interrupted") or self.work_by or self.busy:
                raise ValueError("no changes are waiting for a decision")
            if action == "refresh":
                self._preview(w["by"], None)
                return
            if action not in ("keep", "apply", "drop"):
                raise ValueError("unknown action")
            if w["status"] == "ready":
                if self._review is None or self._review.digest != digest:
                    raise ValueError("preview has expired")
            elif action != "drop" or digest != self._discard:
                raise ValueError("refresh the comparison first")
            warning = ""
            try:
                if self._review:
                    work.resolve(self.project, self.dir.name, w, action, self._review, self.state["title"])
                else:
                    work.drop(self.project, self.dir.name, w)
            except work.CleanupError as exc:
                warning = str(exc)[:400]
            except (OSError, ValueError, subprocess.SubprocessError) as exc:
                self._work_error(exc)
                raise ValueError(str(exc)) from exc
            self._review = None
            w["status"] = {"keep": "kept", "apply": "applied", "drop": "dropped"}[action]
            if warning:
                self.system("work_cleanup", branch=w["branch"], error=warning)
            else:
                self.system(f"work_{w['status']}", branch=w["branch"])

    def everyone_agreed(self) -> bool:
        """Every participant's latest reply since the user's last message ends with AGREED."""
        latest: dict[str, dict] = {}
        for m in reversed(self.state["messages"]):
            if m["who"] == "owner" or m.get("kind") in ("summary", "verdict"):
                break
            if m["who"] in self.members and not m.get("superseded"):
                latest.setdefault(m["who"], m)
        return len(latest) == len(self.members) and all(AGREED_RE.search(m["text"]) for m in latest.values())

    def view(self, since: int) -> dict:
        with self.lock:
            people = list(dict.fromkeys(self.members + [m["who"] for m in self.state["messages"]
                                                         if m["who"] not in ("owner", "system")]))
            return {"title": self.state["title"], "lang": self.lang, "status": self.status(),
                    "busy": list(self.busy), "next": self.state["next"], "run": self.run, "max_run": self.max_run,
                    "api_pending": sorted(self.pending_api()), "api_requests": self.api_reviews.view(),
                    "api_approved": dict(self.api_allowed),
                    "members": list(self.members), "mode": self.state["mode"], "phase": self.state.get("phase"),
                    "web": self.state.get("web"), "brief": self.state.get("brief"), "pins": list(self.state["pins"]),
                    "names": {w: self.name(w) for w in people}, "roles": dict(self.state.get("roles", {})),
                    "agents": self.state.get("agents", {}), "usage": self.state.get("usage", {}),
                    "budget": self.state.get("budget"), "spent": self.state.get("spent"),
                    "live": json.loads(json.dumps(self.live)), "summary": (self.dir / "summary.md").exists(),
                    "verdict": (self.dir / "verdict.md").exists(), "verdict_pending": bool(self.verdict_by),
                    "summary_pending": bool(self.summary_by), "queue": [q["who"] for q in self.state["queue"]],
                    "forked_from": self.state.get("forked_from"), "work": self.work_view(),
                    "work_pending": bool(self.work_by),
                    "total": len(self.state["messages"]), "messages": self.state["messages"][since:],
                    "dir": str(self.dir), "created": self.state.get("created")}
