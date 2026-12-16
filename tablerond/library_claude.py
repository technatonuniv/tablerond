"""Source adapter for Claude Code project transcripts (docs/CHAT_EXCHANGE.md §4.2).

Reads `<config>/projects/<dir>/<session>.jsonl` and sub-agent timelines under
`<session>/subagents/agent-<id>.jsonl` (with `agent-<id>.meta.json`), read-only. The directory name is a
shortened, sometimes hashed form of the working directory, so the project comes from the recorded `cwd`.
Messages form a tree through `parentUuid`: the visible timeline is the path to the latest leaf, and other
branches are kept as superseded alternatives. Thinking, hooks, request records and injected reminders
are never decoded into messages.
"""
from __future__ import annotations

import dataclasses
import json
import os
from pathlib import Path
import re
import threading
from typing import Iterator

from . import library_files as lf
from .library_sources import (Discovery, SourceAttachment, SourceChat, SourceMessage, SourceProject,
                              SourceRelation, SourceRoot, capabilities, check, fingerprint)

SESSION = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
AGENT = re.compile(r"agent-([A-Za-z0-9_-]{1,64})\.jsonl")
META_PREFIXES = ("<command-name>", "<command-message>", "<local-command-stdout>", "<local-command-stderr>",
                 "Caveat: The messages below were generated", "<system-reminder>", "<user-prompt-submit-hook>")
REMINDER = re.compile(r"<system-reminder>.*?</system-reminder>\s*", re.S)
VIA = {"fork": "fork_of", "compact": "continued_from", "clear": "continued_from", "resume": "continued_from",
       "launch": "continued_from", "subprocess": "derived_from"}
TOOL_LIMIT = 20_000


def resolve_config(explicit: str | Path | None = None) -> Path:
    for candidate in (explicit, os.environ.get("CLAUDE_CONFIG_DIR")):
        path = lf.env_path(str(candidate)) if candidate else None
        if path:
            return path
    return Path.home() / ".claude"


class ClaudeAdapter:
    connector = "claude"

    def __init__(self, config_dir: str | Path | None = None):
        self.root = resolve_config(config_dir).resolve()
        self.projects_dir = self.root / "projects"
        info = self.root.stat()
        self.profile_ns = fingerprint("claude", os.path.normcase(str(self.root)), info.st_dev, info.st_ino)
        self._files: dict[str, Path] = {}

    def probe(self) -> dict:
        return {"version": None, "formats": ["project session jsonl", "subagent jsonl"],
                "capabilities": capabilities(list=True, read_text=True, hierarchy=True,
                                             attachments="image descriptors only", refresh=True,
                                             open_existing=True, fork=True, continue_new=True)}

    # -- discovery -------------------------------------------------------------------------------

    def discover(self, cancel: threading.Event | None = None) -> Discovery:
        found = Discovery()
        projects: dict[str, SourceProject] = {}
        if not self.projects_dir.is_dir():
            found.problems.append({"location": "projects", "reason": "no projects folder"})
            found.complete = False
            return found
        for folder in sorted(p for p in self.projects_dir.iterdir() if p.is_dir() and not p.is_symlink()):
            for path in sorted(folder.glob("*.jsonl")):
                check(cancel)
                if not SESSION.fullmatch(path.stem):
                    continue
                chat = self._session(path, folder, found)
                if chat is None:
                    continue
                cwd = chat.details.get("cwd")
                key = f"cwd:{os.path.normcase(cwd)}" if cwd else f"dir:{folder.name}"
                if key not in projects:
                    roots = (SourceRoot(cwd, os.path.normcase(cwd)),) if cwd else ()
                    projects[key] = SourceProject(key, Path(cwd).name if cwd else folder.name, roots)
                found.chats.append(dataclasses.replace(chat, project=key))
                if chat.details.get("inline_sidechain"):
                    # Older versions kept sub-agent turns inline; they become their own child timeline.
                    native = f"{path.stem}#sidechain"
                    found.chats.append(SourceChat(native, key, f"{chat.title} · agent", kind="agent",
                                                  scope=path.stem, created=chat.created,
                                                  last_activity=chat.last_activity, revision=chat.revision,
                                                  location=native))
                    found.relations.append(SourceRelation("agent_of", native, path.stem, chat_scope=path.stem,
                                                          evidence={"field": "isSidechain"}))
                for agent in sorted((folder / path.stem / "subagents").glob("agent-*.jsonl")):
                    check(cancel)
                    sub = self._agent(agent, path.stem, key, found)
                    if sub:
                        found.chats.append(sub)
        found.projects = list(projects.values())
        return found

    def _scan(self, path: Path) -> dict:
        """One pass over a session for display metadata; message text is not kept."""
        info = {"title": None, "agent_name": None, "cwd": None, "branch": None, "first": None, "last": None,
                "model": None, "version": None, "prompt": None, "derived": [], "turns": 0, "gaps": 0,
                "sidechain": 0}
        for record in lf.records(path):
            if record.get("__invalid__") or record.get("__oversized__"):
                info["gaps"] += 1
                continue
            kind = record.get("type")
            if kind == "custom-title" and isinstance(record.get("customTitle"), str):
                info["title"] = record["customTitle"]
            elif kind == "summary" and isinstance(record.get("summary"), str) and not info["title"]:
                info["summary"] = record["summary"]
            elif kind == "agent-name" and isinstance(record.get("agentName"), str):
                info["agent_name"] = record["agentName"]
            elif kind == "derived-from" and isinstance(record.get("sessions"), list):
                info["derived"] += [s for s in record["sessions"] if isinstance(s, dict)]
            elif kind == "relocated" and isinstance(record.get("relocatedCwd"), str):
                info["cwd"] = record["relocatedCwd"]
            elif kind in ("user", "assistant"):
                if record.get("isSidechain") and "subagents" not in path.parts:
                    info["sidechain"] += 1
                    continue
                t = lf.iso_time(record.get("timestamp"))
                info["first"] = info["first"] or t
                info["last"] = t or info["last"]
                info["cwd"] = info["cwd"] or record.get("cwd")
                info["branch"] = record.get("gitBranch") or info["branch"]
                info["version"] = record.get("version") or info["version"]
                message = record.get("message") if isinstance(record.get("message"), dict) else {}
                info["model"] = message.get("model") or info["model"]
                if kind == "user" and info["prompt"] is None and not record.get("isMeta"):
                    text = _user_text(message.get("content"))
                    if text:
                        info["prompt"] = text[:80]
                info["turns"] += 1
        return info

    def _revision(self, path: Path) -> str:
        size, mtime, ino = lf.stamp(path)
        return fingerprint(path.name, size, mtime, ino)

    def _session(self, path: Path, folder: Path, found: Discovery) -> SourceChat | None:
        try:
            info = self._scan(path)
        except (OSError, ValueError) as exc:
            found.problems.append({"location": f"{folder.name}/{path.name}", "reason": f"unreadable: {exc}"})
            return SourceChat(path.stem, None, path.stem, availability="unavailable", location=str(path),
                              details={"problem": str(exc)})
        self._files[path.stem] = path
        for origin in info["derived"]:
            target = origin.get("id")
            if isinstance(target, str) and SESSION.fullmatch(target) and target != path.stem:
                found.relations.append(SourceRelation(VIA.get(origin.get("via"), "related_to"), path.stem, target,
                                                      evidence={"field": "derived-from", "via": origin.get("via")}))
        title = info["title"] or info.get("summary") or info["agent_name"] or info["prompt"] or path.stem
        return SourceChat(
            path.stem, None, title[:200], created=info["first"], last_activity=info["last"],
            availability="readable" if info["turns"] else "metadata", revision=self._revision(path),
            location=path.stem, details={k: v for k, v in {
                "cwd": info["cwd"], "branch": info["branch"], "model": info["model"], "cli_version": info["version"],
                "messages": info["turns"], "gaps": info["gaps"] or None,
                "inline_sidechain": info["sidechain"] or None, "directory": folder.name}.items() if v is not None})

    def _agent(self, path: Path, session: str, project: str, found: Discovery) -> SourceChat | None:
        match = AGENT.fullmatch(path.name)
        if not match:
            return None
        agent_id = match.group(1)
        meta = {}
        meta_path = path.with_name(f"agent-{agent_id}.meta.json")
        if meta_path.is_file():
            try:
                meta = json.loads(meta_path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                meta = {}
        try:
            info = self._scan(path)
        except (OSError, ValueError) as exc:
            found.problems.append({"location": path.name, "reason": f"unreadable: {exc}"})
            return None
        native = f"agent-{agent_id}"
        self._files[f"{session}/{native}"] = path
        anchor = meta.get("toolUseId") if isinstance(meta.get("toolUseId"), str) else None
        found.relations.append(SourceRelation("agent_of", native, session, chat_scope=session, anchor=anchor,
                                              evidence={"field": "subagents", "agent_type": meta.get("agentType")}))
        title = meta.get("description") or info["prompt"] or native
        return SourceChat(native, project, str(title)[:200], kind="agent", scope=session, created=info["first"],
                          last_activity=info["last"], availability="readable" if info["turns"] else "metadata",
                          revision=self._revision(path), location=f"{session}/{native}",
                          details={k: v for k, v in {"agent_type": meta.get("agentType"), "model": info["model"],
                                                     "messages": info["turns"]}.items() if v is not None})

    # -- reading ---------------------------------------------------------------------------------

    def _path(self, chat: SourceChat) -> Path:
        location = chat.location.removesuffix("#sidechain")
        path = self._files.get(location)
        if path is None:
            session, _, agent = location.partition("/")
            if not SESSION.fullmatch(session) or (agent and not re.fullmatch(r"agent-[A-Za-z0-9_-]{1,64}", agent)):
                raise ValueError("bad session locator")
            for folder in self.projects_dir.iterdir():
                candidate = folder / f"{session}.jsonl" if not agent else folder / session / "subagents" / f"{agent}.jsonl"
                if candidate.is_file() and not candidate.is_symlink():
                    path = candidate
                    break
        if path is None:
            raise LookupError("no readable session")
        return path

    def read(self, chat: SourceChat, cancel: threading.Event | None = None) -> Iterator[SourceMessage]:
        inline = chat.location.endswith("#sidechain")
        yield from decode(self._path(chat), cancel, sidechain=chat.kind == "agent", only_sidechain=inline)


def _user_text(content) -> str:
    if isinstance(content, str):
        text = content
    elif isinstance(content, list):
        text = "\n".join(p.get("text", "") for p in content if isinstance(p, dict) and p.get("type") == "text")
    else:
        return ""
    stripped = text.lstrip()
    if stripped.startswith(META_PREFIXES):
        return ""
    return REMINDER.sub("", text).strip()


def decode(path: Path, cancel: threading.Event | None = None, *, sidechain: bool = False,
           only_sidechain: bool = False) -> Iterator[SourceMessage]:
    """Visible timeline of one session or sub-agent file.

    Assistant replies arrive as one record per content block sharing `message.id`; their visible text is
    joined. Off the path to the latest leaf is not enough to be an alternative, because parallel tool calls
    also fork the chain: a visible message is superseded only when a sibling message on the kept path
    replaced it (an edit or a regenerated reply).
    """
    entries: list[dict] = []   # {"uuid", "parent", "role", "kind", "text", "t", "author", "files", "mid", "usage"}
    by_uuid: dict[str, int] = {}
    gaps = 0
    for record in lf.records(path):
        check(cancel)
        if record.get("__invalid__") or record.get("__oversized__"):
            gaps += 1
            continue
        kind = record.get("type")
        uuid = record.get("uuid") if isinstance(record.get("uuid"), str) else None
        # A compaction boundary restarts parentUuid; logicalParentUuid keeps the chain across it.
        parent = next((record[k] for k in ("parentUuid", "logicalParentUuid") if isinstance(record.get(k), str)), None)
        if kind not in ("user", "assistant") or (record.get("isSidechain") and not sidechain) \
                or (only_sidechain and not record.get("isSidechain")):
            if uuid and uuid not in by_uuid:  # system, attachment and hook records are links in the chain
                by_uuid[uuid] = len(entries)
                entries.append({"uuid": uuid, "parent": parent, "hidden": True})
            continue
        message = record.get("message") if isinstance(record.get("message"), dict) else {}
        t = lf.iso_time(record.get("timestamp"))
        content = message.get("content")
        parts = content if isinstance(content, list) else [{"type": "text", "text": content}] \
            if isinstance(content, str) else []
        produced = []
        for part in parts:
            if not isinstance(part, dict):
                continue
            ptype = part.get("type")
            if ptype == "text" and isinstance(part.get("text"), str):
                if kind == "user":
                    if record.get("isMeta"):
                        continue
                    text = _user_text(part["text"])
                    if text:
                        produced.append(("message", "user", text, ()))
                elif part["text"].strip():
                    produced.append(("message", "assistant", part["text"], ()))
            elif ptype == "image":
                source = part.get("source") if isinstance(part.get("source"), dict) else {}
                produced.append(("message", kind, "", (SourceAttachment(
                    "image", "embedded" if source.get("type") == "base64" else "remote",
                    media=source.get("media_type") or "image"),)))
            elif ptype == "tool_use":
                text = f"{part.get('name')}\n{json.dumps(part.get('input'), ensure_ascii=False)}"
                produced.append(("tool_call", "tool", lf.bounded(text, TOOL_LIMIT), ()))
            elif ptype == "tool_result":
                body = part.get("content")
                text = body if isinstance(body, str) else lf.text_of(body)
                produced.append(("tool_result", "tool", lf.bounded(text, TOOL_LIMIT), ()))
            # thinking, redacted_thinking and other internal parts are never decoded
        if not produced:
            if uuid:  # keep the chain intact for branch detection even when nothing is visible
                by_uuid[uuid] = len(entries)
                entries.append({"uuid": uuid, "parent": parent, "hidden": True})
            continue
        for n, (mkind, role, text, files) in enumerate(produced):
            entry = {"uuid": uuid if n == 0 else f"{uuid}#{n}", "parent": parent, "role": role, "kind": mkind,
                     "text": text, "t": t, "files": files, "mid": message.get("id"), "model": message.get("model"),
                     "usage": message.get("usage") if isinstance(message.get("usage"), dict) else None}
            if uuid and n == 0:
                by_uuid[uuid] = len(entries)
            entries.append(entry)
    # The latest leaf decides the visible branch; everything else is an alternative.
    on_path: set[int] = set()
    last = next((i for i in range(len(entries) - 1, -1, -1) if not entries[i].get("hidden")), None)
    index = last
    while index is not None and index not in on_path:
        on_path.add(index)
        parent = entries[index]["parent"]
        index = by_uuid.get(parent) if parent else None
    has_tree = any(e.get("parent") for e in entries)
    kept_records = {str(entries[j]["uuid"]).split("#")[0] for j in on_path}
    kept_message_parents = {e.get("parent") for e in entries if e.get("kind") == "message"
                            and str(e.get("uuid")).split("#")[0] in kept_records}
    dropped: set[str] = set()  # records on an abandoned branch; their descendants follow them
    for entry in entries:
        record = str(entry.get("uuid")).split("#")[0]
        if not has_tree or record in kept_records:
            continue
        if entry.get("parent") in dropped or (entry.get("kind") == "message"
                                              and entry.get("parent") in kept_message_parents):
            dropped.add(record)
    seq = 0
    previous = None
    for i, entry in enumerate(entries):
        if entry.get("hidden"):
            continue
        branch_kept = str(entry["uuid"]).split("#")[0] not in dropped
        # Consecutive blocks of one assistant message become one message.
        if (previous is not None and entry["kind"] == "message" and entry["role"] == "assistant"
                and previous["kind"] == "message" and previous["role"] == "assistant" and entry["mid"]
                and entry["mid"] == previous["mid"] and previous["superseded"] == (not branch_kept)):
            previous["text"] = previous["text"] + "\n" + entry["text"] if entry["text"] else previous["text"]
            previous["files"] += entry["files"]
            continue
        if previous is not None:
            yield _message(previous)
            seq += 1
        previous = {**entry, "seq": seq, "superseded": not branch_kept}
    if previous is not None:
        yield _message(previous)
        seq += 1
    if gaps:
        yield SourceMessage(f"gap-{gaps}", seq, f"{gaps} unreadable records were skipped", author="system",
                            role="system", kind="gap", state="unknown")


def _message(entry: dict) -> SourceMessage:
    role = entry["role"]
    author = "owner" if role == "user" else f"claude:{entry.get('model') or ''}" if role == "assistant" else "tool"
    return SourceMessage(entry["uuid"] or f"seq-{entry['seq']}", entry["seq"], entry["text"], author=author,
                         role=role, kind=entry["kind"], t=entry["t"], parent=entry["parent"],
                         superseded=entry["superseded"], attachments=tuple(entry["files"]), usage=entry["usage"])
