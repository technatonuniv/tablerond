"""One discussion: its state file, the turn loop (who speaks, in which mode, with what prompt) and the owner's
controls. One thread per running chat; several participants may answer at once.
"""
from __future__ import annotations

import json
import os
import subprocess
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .config import BUILTIN, CFG, GENERIC_HISTORY_CHARS, MAX_TEXT_ATTACHMENT, MODES, SAFE_VALUE, write_json
from .i18n import AGREED_RE, EXTRA, OWNER_MARKS, PASS_RE, ROLES, ROLE_LABELS, RULES, has_owner_mark, tr
from .registry import agent_defaults, agent_name, all_agent_ids, base_of, custom_spec
from .procs import SEAT, kill_tree
from .usage import count_call, limit_of, limited
from .clis import refresh_auth
from .repo import git, git_head, not_chats
from .attachments import save_attachments
from .runners import AGENTS, ask_generic
from . import work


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
            if not isinstance(raw.get(who), dict):
                continue
            for key in ("model", "effort"):
                if key in raw[who]:
                    value = str(raw[who][key] or "").strip()
                    if value == "" or SAFE_VALUE.match(value):
                        out[who][key] = value
    return out


def clean_members(raw) -> list[str]:
    known = all_agent_ids()
    members = []
    for m in raw if isinstance(raw, list) else []:
        m = str(m)
        base, _, n = m.partition("~")
        if base in known and (not n or (n.isdigit() and 2 <= int(n) <= 9)) and m not in members:
            members.append(m)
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
        return {"tokens": max(0, int(raw.get("tokens") or 0)), "usd": max(0.0, round(float(raw.get("usd") or 0), 2))}
    except (TypeError, ValueError):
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
        self.pause_after_summary = False
        self.thread: threading.Thread | None = None
        for key, value in (("members", ["claude", "codex"]), ("mode", "discuss"), ("phase", "discuss"),
                           ("web", False), ("brief", False), ("queue", []), ("pins", []), ("usage", {}),
                           ("seen", {}), ("sessions", {}), ("agents", {}), ("roles", {}), ("reset", []),
                           ("budget", {"tokens": 0, "usd": 0}), ("spent", {"tokens": 0, "usd": 0.0, "by": {}})):
            state.setdefault(key, json.loads(json.dumps(value)))
        for who in state["members"]:
            state["seen"].setdefault(who, 0)
        if (state.get("work") or {}).get("status") == "running":  # cut short by a stop or a restart
            state["work"]["status"] = "ready"

    @property
    def proc(self) -> subprocess.Popen | None:  # the first running process (kept for simple callers)
        return next(iter(self.procs.values()), None)

    @property
    def lang(self) -> str:
        return self.state.get("lang", "en")

    @property
    def members(self) -> list[str]:
        return self.state["members"]

    @classmethod
    def create(cls, folder: Path, project: Path, topic: str, *, lang: str, first: str, max_run: int,
               agents: dict, members=None, mode: str = "discuss", web: bool = False, brief: bool = False,
               attachments=None, roles=None, budget=None, on_change=None) -> "Chat":
        members = clean_members(members)
        if first in members:  # the first speaker leads the order
            members = members[members.index(first):] + members[:members.index(first)]
        now = time.time()
        mode = mode if mode in MODES else "discuss"
        folder.mkdir(parents=True, exist_ok=True)
        state = {"format": 3, "id": folder.name, "title": title_of(topic), "created": now, "updated": now,
                 "lang": lang, "first": members[0], "next": members[0], "max_run": max_run,
                 "members": members, "mode": mode, "phase": "blind" if mode == "blind" else "discuss",
                 "web": bool(web), "brief": bool(brief), "agents": clean_agents(agents, members=members),
                 "roles": clean_roles(roles, members), "budget": clean_budget(budget),
                 "spent": {"tokens": 0, "usd": 0.0, "by": {}}, "git_head": git_head(project),
                 "sessions": {}, "seen": {a: 0 for a in members}, "usage": {}, "messages": [], "queue": [], "pins": [],
                 "reset": []}
        chat = cls(folder, project, state, on_change)
        chat.paused = False
        files = save_attachments(folder, attachments, project)
        chat.add("owner", topic, attachments=files)
        if mode == "ask":
            state["ask_round"] = True
        return chat

    @classmethod
    def load(cls, folder: Path, project: Path, on_change=None) -> "Chat":
        state = json.loads((folder / "chat.json").read_text(encoding="utf-8"))
        return cls(folder, project, state, on_change)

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
        name = agent_name(who, self.lang)
        role = self.state.get("roles", {}).get(who, "")
        if role:
            label = ROLE_LABELS.get(role, {}).get(self.lang) or ROLE_LABELS.get(role, {}).get("en") or role[:24]
            name += f" · {label}"
        return name

    def save(self) -> None:
        self.state["updated"] = time.time()
        write_json(self.json_path, self.state)
        lines = [f"# {self.state['title']}", "", f"_{tr(self.lang, 'project')}: {self.project.name}_", ""]
        for m in self.state["messages"]:
            stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(m["t"]))
            mark = " (superseded)" if m.get("superseded") else f" ({m['kind']})" if m.get("kind") in ("summary", "verdict") else ""
            lines += [f"## {self.name(m['who'])} — {stamp}{mark}", "", m["text"], ""]
            for a in m.get("attachments") or []:
                lines += [f"- {tr(self.lang, 'attachment')}: [{a.get('path') or a['name']}]({a['file']})", ""]
        tmp = self.md_path.with_name(self.md_path.name + ".tmp")
        tmp.write_text("\n".join(lines), encoding="utf-8", newline="\n")
        os.replace(tmp, self.md_path)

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
            spent["usd"] = round(float(spent.get("usd", 0)) + float(usd or 0), 4)
            mine = spent.setdefault("by", {}).setdefault(who, {"tokens": 0, "usd": 0.0})
            mine["tokens"] += int(tokens or 0)
            mine["usd"] = round(mine["usd"] + float(usd or 0), 4)

    def over_budget(self) -> str:
        budget, spent = self.state.get("budget") or {}, self.state["spent"]
        if budget.get("usd") and spent.get("usd", 0) >= budget["usd"]:
            return f"${spent['usd']:.2f} / ${budget['usd']:.2f}"
        if budget.get("tokens") and spent.get("tokens", 0) >= budget["tokens"]:
            return f"{spent['tokens']:,} / {budget['tokens']:,} tokens"
        return ""

    def note_changes(self) -> None:
        """Tell the participants what was committed in the project since the chat last looked."""
        head, old = git_head(self.project), self.state.get("git_head")
        if head and old and head != old:
            log = (git(self.project, "log", "--oneline", "-n", "30", f"{old}..{head}") or "").strip()
            stat = (git(self.project, "diff", "--stat", f"{old}..{head}", *not_chats()) or "").strip()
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

    def owner_says(self, text: str, attachments=None) -> None:
        files = save_attachments(self.dir, attachments, self.project)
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

    def judge(self, who: str) -> None:
        """A verdict by an arbiter: any available participant, also one who did not take part."""
        if base_of(who) not in all_agent_ids():
            raise ValueError("unknown participant")
        with self.lock:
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

    def stop(self) -> None:
        with self.lock:
            if self.stopped:
                return
            self.stopped = True
            procs = list(self.procs.values())
            if (self.state.get("work") or {}).get("status") == "running":
                self.state["work"]["status"] = "ready"  # stopped mid-way: the user decides on what is there
            self.lock.notify_all()
        for proc in procs:
            kill_tree(proc)
        self.system("stopped")

    # --- turns -----------------------------------------------------------------------------------------
    def has_work(self) -> bool:
        if self.summary_by or self.verdict_by or self.work_by or self.state["queue"]:
            return True
        if self.paused:
            return False
        spent = self.over_budget()
        if spent:
            self.paused = True
            self.system("budget", spent=spent)  # the lock is re-entrant
            return False
        if self.state["mode"] == "ask":
            return bool(self.state.get("ask_round"))
        if self.run >= self.max_run:
            self.paused = True
            self.system("auto_pause", n=self.max_run)
            return False
        return True

    def plan(self) -> list[dict]:
        """The next turn(s), chosen under the lock. Several turns run at the same time."""
        upto = len(self.state["messages"])
        if self.work_by:
            who, self.work_by = self.work_by, None
            return [self.turn(who, "work", upto)]
        if self.verdict_by:
            who, self.verdict_by = self.verdict_by, None
            return [self.turn(who, "verdict", upto)]
        if self.summary_by:
            who, self.summary_by = self.summary_by, None
            return [self.turn(who, "summary", upto)]
        if self.state["queue"]:
            item = self.state["queue"].pop(0)
            if item.get("who") not in self.members:
                return []
            return [self.turn(item["who"], item.get("kind", "turn"), upto)]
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

    def turn(self, who: str, kind: str, upto: int) -> dict:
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
        images = [str((self.dir / a["file"]).resolve()) for m in base for a in m.get("attachments") or []
                  if a.get("kind") == "image"]
        prompt = self.prompt(who, base, kind, stateless=stateless, reset=reset, first=stateless or seen == 0)
        workdir = (self.state.get("work") or {}).get("path") if kind == "work" else None
        return {"who": who, "kind": kind, "upto": upto, "prompt": prompt, "images": images, "workdir": workdir}

    def render(self, m: dict) -> str:
        parts = [f"[{self.name(m['who'])}]\n{m['text']}"]
        for a in m.get("attachments") or []:
            path = (self.dir / a["file"]).resolve()
            if a.get("kind") == "image":
                parts.append(tr(self.lang, "image", path=path))
            else:
                try:
                    content = path.read_text(encoding="utf-8", errors="replace")[:MAX_TEXT_ATTACHMENT]
                except OSError:
                    content = "(missing)"
                label = tr(self.lang, {"page": "page", "file": "file"}.get(a.get("kind"), "attachment"))
                parts.append(f"{label}: {a.get('path') or a['name']}\n```\n{content}\n```")
        return "\n\n".join(parts)

    def prompt(self, who: str, fresh: list[dict], kind: str = "turn", *, stateless: bool = False,
               reset: bool = False, first: bool = True) -> str:
        lang, name = self.lang, self.name(who)
        extra = EXTRA.get(lang, EXTRA["en"])
        head = ""
        if first:  # the first turn of a participant (every turn without a session) carries the rules
            names = ", ".join(self.name(w) for w in self.members)
            head = RULES[lang if lang in RULES else "en"].format(
                mark=OWNER_MARKS.get(lang, OWNER_MARKS["en"]), members=names)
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
        if self.state.get("web"):
            notes.append(extra["web"])
        if reset:
            notes.append(extra["reset"])
        if kind in ("redo", "summary", "verdict", "work"):
            notes.append(extra[kind])
        if kind == "work" and (self.state.get("work") or {}).get("note"):
            notes.append(self.state["work"]["note"])
        body = "\n\n".join(self.render(m) for m in fresh) or tr(lang, "none")
        if stateless and len(body) > GENERIC_HISTORY_CHARS:
            body = "…\n" + body[-GENERIC_HISTORY_CHARS:]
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
        base = base_of(who)
        self.extras[who] = {"images": t["images"]}
        count_call(base)
        SEAT.who, SEAT.workdir = who, t.get("workdir")
        try:
            fn = AGENTS.get(base) or (lambda chat, prompt, w=who: ask_generic(chat, prompt, w))
            return t, fn(self, t["prompt"]), None
        except Exception as error:  # keep the chat alive; the user decides what to do
            return t, None, str(error)[:800]
        finally:
            SEAT.who = SEAT.workdir = None

    def loop(self) -> None:
        while True:
            with self.lock:
                while not self.stopped and not self.has_work():
                    self.lock.wait()
                if self.stopped:
                    return
                turns = self.plan()
                if not turns:
                    continue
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
                    return
            self.apply(results)

    def apply(self, results: list) -> None:
        failed = False
        for t, reply, error in results:
            who = t["who"]
            if error is not None:
                failed = True
                self.system("failed", who=self.name(who), error=error)
                if t["kind"] == "work":  # it may have changed files before failing: let the user decide
                    files = self.work_result(who)
                    if files:
                        self.add(who, tr(self.lang, "attachment") + ": work.diff", kind="work", attachments=files)
                        self.work_ready()
                # an expired sign-in is the usual cause: show the real state next to the participant
                threading.Thread(target=refresh_auth, args=(base_of(who), self.on_change), daemon=True).start()
                continue
            if t["kind"] == "work":  # its own session in its own folder: the discussion state stays as it was
                files = self.work_result(who)
                self.add(who, reply or "", kind="work", attachments=files)
                if files:
                    self.work_ready()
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
                (self.dir / f"{t['kind']}.md").write_text(f"# {self.state['title']}\n\n{reply}\n", encoding="utf-8",
                                                          newline="\n")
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
        if not work.enabled():
            raise ValueError("work mode is off: turn it on in the settings first")
        if who not in self.members or not work.can_work(who):
            raise ValueError("only Claude or Codex taking part in this chat can make changes")
        with self.lock:
            if (self.state.get("work") or {}).get("status") in ("running", "ready") or self.work_by:
                raise ValueError("this chat already has changes waiting: keep, apply or drop them first")
        info = work.create(self.project, self.dir.name)
        info.update(by=who, note=" ".join(str(note or "").split())[:2000])
        with self.lock:
            self.state["work"] = info
            self.work_by = who
            self.lock.notify_all()
        self.system("work_started", who=self.name(who), branch=info["branch"])

    def work_result(self, who: str) -> list[dict]:
        """After a work turn: the diff becomes an attachment; with no change at all the branch is removed."""
        w = self.state["work"]
        try:
            stat, text = work.diff(w)
        except (OSError, subprocess.SubprocessError):
            stat, text = "", ""
        if not text.strip():
            try:
                work.drop(self.project, w)
            except (ValueError, OSError, subprocess.SubprocessError):
                pass
            w["status"] = "empty"
            self.system("work_empty", who=self.name(who))
            return []
        w["stat"] = stat[-3000:]
        return save_attachments(self.dir, [{"kind": "text", "name": "work.diff", "content": work.shown(text)}])

    def work_ready(self) -> None:
        """Only now, after the reply with the diff is in the chat, may the user keep, apply or drop the changes."""
        w = self.state["work"]
        with self.lock:
            w["status"] = "ready"
        self.system("work_ready", branch=w["branch"], stat=w["stat"])

    def resolve_work(self, action: str) -> None:
        """The user's decision on the changes: keep the branch, apply them to the working folder, or drop them."""
        with self.lock:
            w = self.state.get("work") or {}
            if w.get("status") != "ready" or self.work_by or any(b == w.get("by") for b in self.busy):
                raise ValueError("no changes are waiting for a decision")
        if action == "keep":
            work.keep(self.project, w, work.safe_branch_message(self.state["title"]))
        elif action == "apply":
            work.apply(self.project, w)
        elif action == "drop":
            work.drop(self.project, w)
        else:
            raise ValueError("unknown action")
        w["status"] = {"keep": "kept", "apply": "applied", "drop": "dropped"}[action]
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
                    "members": list(self.members), "mode": self.state["mode"], "phase": self.state.get("phase"),
                    "web": self.state.get("web"), "brief": self.state.get("brief"), "pins": list(self.state["pins"]),
                    "names": {w: self.name(w) for w in people}, "roles": dict(self.state.get("roles", {})),
                    "agents": self.state.get("agents", {}), "usage": self.state.get("usage", {}),
                    "budget": self.state.get("budget"), "spent": self.state.get("spent"),
                    "live": json.loads(json.dumps(self.live)), "summary": (self.dir / "summary.md").exists(),
                    "verdict": (self.dir / "verdict.md").exists(), "verdict_pending": bool(self.verdict_by),
                    "summary_pending": bool(self.summary_by), "queue": [q["who"] for q in self.state["queue"]],
                    "forked_from": self.state.get("forked_from"), "work": self.state.get("work"),
                    "work_pending": bool(self.work_by),
                    "total": len(self.state["messages"]), "messages": self.state["messages"][since:],
                    "dir": str(self.dir), "created": self.state.get("created")}
