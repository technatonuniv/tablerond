"""Source adapter for Codex local history (docs/CHAT_EXCHANGE.md §4.1).

Inputs, all read-only: `sessions/` and `archived_sessions/` (`rollout-*.jsonl` and `.jsonl.zst`), the
`state_*.sqlite` catalogue when its schema is compatible (projects, roots, sections, pins, archive state,
agent spawn edges) and `session_index.jsonl` as a title hint. A thread is identified by the `id` recorded in
its first `session_meta` record, so a session that moved or was recompressed keeps one identity.
Hidden reasoning, developer and system instructions and injected context are never decoded into messages.
"""
from __future__ import annotations

import dataclasses
import json
import os
from pathlib import Path
import re
import threading
from typing import Iterator

from . import config, library_files as lf
from .cli_paths import windows_value
from .library_sources import (Discovery, SourceAttachment, SourceChat, SourceMessage, SourceProject,
                              SourceRelation, SourceRoot, capabilities, check, fingerprint)

ROLLOUT = re.compile(r"rollout-.*?([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})\.jsonl(\.zst)?$")
THREAD_ID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
# User-role records that Codex injects as context rather than as something the person typed.
INJECTED = ("<environment_context>", "<user_instructions>", "# AGENTS.md instructions", "<INSTRUCTIONS>",
            "<turn_aborted>", "<user_shell_command>", "<skill>", "<subagent_notification>")
THREAD_COLUMNS = {"id", "rollout_path", "created_at", "updated_at", "cwd", "title", "archived"}
TOOL_LIMIT = 20_000


def resolve_home(explicit: str | Path | None = None) -> Path:
    """Explicit choice, then the process environment, then the persisted Windows user value, then ~/.codex."""
    for candidate in (explicit, os.environ.get("CODEX_HOME"), windows_value("CODEX_HOME") if config.IS_WIN else ""):
        path = lf.env_path(str(candidate)) if candidate else None
        if path:
            return path
    return Path.home() / ".codex"


class CodexAdapter:
    connector = "codex"

    def __init__(self, home: str | Path | None = None):
        self.home = resolve_home(home).resolve()
        info = self.home.stat()
        self.profile_ns = fingerprint("codex", os.path.normcase(str(self.home)), info.st_dev, info.st_ino)
        self._files: dict[str, Path] = {}
        self._meta: dict[Path, dict] = {}

    # -- capabilities ------------------------------------------------------------------------------

    def probe(self) -> dict:
        version = None
        try:
            data = json.loads((self.home / "version.json").read_text(encoding="utf-8"))
            version = data.get("latest_version") if isinstance(data, dict) else None
        except (OSError, ValueError):
            pass
        formats = ["rollout jsonl"] + (["rollout jsonl.zst"] if lf.decoder_available() else [])
        state = self._state_path()
        if state:
            formats.append(state.name)
        return {"version": version, "formats": formats, "capabilities": capabilities(
            list=True, read_text=True, hierarchy=True if state else "state database not found or incompatible",
            attachments="image and file descriptors only", refresh=True,
            open_existing=True, fork=True, continue_new=True)}

    def _state_path(self) -> Path | None:
        candidates = sorted(self.home.glob("state_*.sqlite"),
                            key=lambda p: int(re.sub(r"\D", "", p.stem) or 0), reverse=True)
        return candidates[0] if candidates else None

    # -- discovery -------------------------------------------------------------------------------

    def _session_files(self, found: Discovery, cancel) -> dict[str, list[tuple[Path, bool]]]:
        by_id: dict[str, list[tuple[Path, bool]]] = {}
        for folder, archived in (("sessions", False), ("archived_sessions", True)):
            base = self.home / folder
            if not base.is_dir():
                continue
            for path in base.rglob("rollout-*"):
                check(cancel)
                match = ROLLOUT.search(path.name)
                if not match or path.is_symlink() or not path.is_file():
                    continue
                if lf.compressed(path) and not lf.decoder_available():
                    found.problems.append({"location": path.name, "reason": "needs a Zstandard decoder"})
                    found.complete = False
                    continue
                try:
                    meta = next(lf.records(path, limit=1), {})
                except (OSError, ValueError, RuntimeError) as exc:
                    found.problems.append({"location": path.name, "reason": f"unreadable: {exc}"})
                    found.complete = False
                    continue
                payload = meta.get("payload") if meta.get("type") == "session_meta" else meta
                recorded = payload.get("id") if isinstance(payload, dict) else None
                if not (isinstance(recorded, str) and THREAD_ID.fullmatch(recorded)):
                    # The file name alone proves nothing; old files without session_meta use the name.
                    recorded = match.group(1) if meta.get("type") not in ("session_meta",) else None
                if recorded is None:
                    found.problems.append({"location": path.name, "reason": "no thread identity"})
                    continue
                by_id.setdefault(recorded, []).append((path, archived))
                if isinstance(payload, dict) and meta.get("type") == "session_meta":
                    self._meta[path] = payload
        return by_id

    @staticmethod
    def _choose(variants: list[tuple[Path, bool]]) -> tuple[Path, bool, int]:
        """One file per logical thread. Identical plain and compressed copies count once; otherwise the
        longer history wins, because a recompressed copy can lag behind a file that is still growing."""
        if len(variants) == 1:
            return variants[0][0], variants[0][1], 1
        scored = []
        for path, archived in variants:
            try:
                digest, size = _content_digest(path)
            except (OSError, ValueError, RuntimeError):
                continue
            scored.append((size, not lf.compressed(path), path, archived, digest))
        if not scored:
            return variants[0][0], variants[0][1], len(variants)
        scored.sort(reverse=True)
        return scored[0][2], scored[0][3], len({s[4] for s in scored})

    def _state(self, found: Discovery):
        path = self._state_path()
        if not path:
            return None
        try:
            conn = lf.read_only_db(path)
        except sqlite3_errors() as exc:
            found.problems.append({"location": path.name, "reason": f"state database unavailable: {exc}"})
            return None
        try:
            cols = lf.columns(conn, "threads")
            if not THREAD_COLUMNS <= cols:
                found.problems.append({"location": path.name, "reason": "unsupported state schema"})
                return None
            optional = [c for c in ("is_pinned", "thread_section_id", "section_position", "agent_nickname",
                                    "agent_role", "agent_path", "model", "git_branch", "git_sha", "tokens_used",
                                    "source", "attached_thread_parent_id", "cli_version", "originator",
                                    "first_user_message") if c in cols]
            rows = conn.execute("SELECT id, rollout_path, created_at, updated_at, cwd, title, archived"
                                + "".join(f", {c}" for c in optional) + " FROM threads").fetchall()
            threads = {r[0]: dict(zip(["id", "rollout_path", "created_at", "updated_at", "cwd", "title",
                                       "archived", *optional], r)) for r in rows}
            tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
            sections = dict(conn.execute("SELECT id, name FROM thread_sections")) if "thread_sections" in tables else {}
            projects, roots = {}, []
            if {"projects", "project_roots"} <= tables:
                projects = {r[0]: r[1] for r in conn.execute("SELECT id, name FROM projects ORDER BY position")}
                roots = conn.execute("SELECT project_id, position, path FROM project_roots ORDER BY project_id, "
                                     "position").fetchall()
            edges = conn.execute("SELECT parent_thread_id, child_thread_id FROM thread_spawn_edges").fetchall() \
                if "thread_spawn_edges" in tables else []
            return {"threads": threads, "sections": sections, "projects": projects, "roots": roots, "edges": edges}
        except sqlite3_errors() as exc:
            found.problems.append({"location": path.name, "reason": f"state database unreadable: {exc}"})
            return None
        finally:
            conn.close()

    def _titles(self) -> dict[str, str]:
        path = self.home / "session_index.jsonl"
        out = {}
        if path.is_file():
            try:
                for record in lf.records(path):
                    if isinstance(record.get("id"), str) and isinstance(record.get("thread_name"), str):
                        out[record["id"]] = record["thread_name"]
            except (OSError, ValueError):
                pass
        return out

    def discover(self, cancel: threading.Event | None = None) -> Discovery:
        found = Discovery()
        files = self._session_files(found, cancel)
        state = self._state(found) or {"threads": {}, "sections": {}, "projects": {}, "roots": [], "edges": []}
        titles = self._titles()
        # Projects from the catalogue: each owns its recorded roots in their original order.
        roots_by_project: dict[str, list[str]] = {}
        for pid, _, path in state["roots"]:
            roots_by_project.setdefault(pid, []).append(path)
        projects: dict[str, SourceProject] = {}
        root_index: list[tuple[str, str]] = []
        for pid, name in state["projects"].items():
            paths = roots_by_project.get(pid, [])
            projects[pid] = SourceProject(f"project:{pid}", name or (Path(paths[0]).name if paths else pid),
                                          tuple(SourceRoot(p, os.path.normcase(p)) for p in paths))
            root_index += [(os.path.normcase(p).rstrip("\\/"), pid) for p in paths]
        root_index.sort(key=lambda r: len(r[0]), reverse=True)

        def project_for(cwd: str | None) -> str | None:
            if not cwd:
                return None
            norm = os.path.normcase(cwd).rstrip("\\/")
            for root, pid in root_index:  # the deepest recorded root that contains the working directory
                if norm == root or norm.startswith(root + os.sep) or norm.startswith(root + "/"):
                    return projects[pid].native_id
            key = f"cwd:{norm}"
            if key not in projects:
                projects[key] = SourceProject(key, Path(cwd).name or cwd, (SourceRoot(cwd, norm),))
            return key

        ids = set(files) | set(state["threads"])
        for position, thread_id in enumerate(sorted(ids)):
            check(cancel)
            row = state["threads"].get(thread_id, {})
            variants = files.get(thread_id)
            path, archived, distinct = (self._choose(variants) if variants else (None, bool(row.get("archived")), 0))
            meta = {}
            if path is not None:
                self._files[thread_id] = path
                meta = self._meta.get(path, {})
            cwd = row.get("cwd") or meta.get("cwd")
            source = _json(row.get("source"))
            spawn = ((source or {}).get("subagent") or {}).get("thread_spawn") if isinstance(source, dict) else None
            agent = bool(row.get("agent_nickname") or spawn)
            section = state["sections"].get(row.get("thread_section_id"))
            title = row.get("title") or titles.get(thread_id) or (row.get("first_user_message") or "")[:80] \
                or thread_id
            revision = ""
            if path is not None:
                size, mtime, ino = lf.stamp(path)
                # Fast metadata check; a full rescan (`_content_digest`) verifies content when needed.
                revision = fingerprint(path.name, size, mtime, ino)
            found.chats.append(SourceChat(
                thread_id, project_for(cwd), title[:200], kind="agent" if agent else "conversation",
                created=lf.iso_time(row.get("created_at")) or lf.iso_time(meta.get("timestamp")),
                last_activity=lf.iso_time(row.get("updated_at")),
                availability="readable" if path is not None else "metadata",
                archived=bool(row.get("archived")) or archived, pinned=bool(row.get("is_pinned")),
                section=(section,) if section else (), position=int(row.get("section_position") or position),
                revision=revision, location=thread_id,
                details={k: v for k, v in {
                    "cwd": cwd, "model": row.get("model"), "branch": row.get("git_branch"), "commit": row.get("git_sha"),
                    "tokens": row.get("tokens_used"), "cli_version": row.get("cli_version") or meta.get("cli_version"),
                    "originator": row.get("originator") or meta.get("originator"),
                    "agent": row.get("agent_nickname"), "agent_role": row.get("agent_role"),
                    "variants": distinct if distinct > 1 else None,
                    "compressed": lf.compressed(path) if path else None}.items() if v is not None}))
            parent = (spawn or {}).get("parent_thread_id")
            if isinstance(parent, str):
                found.relations.append(SourceRelation("agent_of", thread_id, parent,
                                                      evidence={"field": "threads.source.subagent"}))
            attached = row.get("attached_thread_parent_id")
            if isinstance(attached, str):
                found.relations.append(SourceRelation("derived_from", thread_id, attached,
                                                      evidence={"field": "attached_thread_parent_id"}))
        known_agents = {(r.chat, r.target) for r in found.relations if r.kind == "agent_of"}
        for parent, child in state["edges"]:
            if (child, parent) not in known_agents and child in ids:
                found.relations.append(SourceRelation("agent_of", child, parent,
                                                      evidence={"field": "thread_spawn_edges"}))
        found.projects = list(projects.values())
        return found

    # -- reading ---------------------------------------------------------------------------------

    def _path(self, thread_id: str) -> Path:
        if not THREAD_ID.fullmatch(thread_id):
            raise ValueError("bad thread id")
        path = self._files.get(thread_id)
        if path is None:
            files = self._session_files(Discovery(), None)
            if thread_id not in files:
                raise LookupError("no readable session for this thread")
            path = self._choose(files[thread_id])[0]
            self._files[thread_id] = path
        return path

    def read(self, chat: SourceChat, cancel: threading.Event | None = None) -> Iterator[SourceMessage]:
        yield from decode(self._path(chat.native_id), cancel)


def sqlite3_errors():
    import sqlite3
    return (sqlite3.Error, OSError)


def _json(value):
    if isinstance(value, str) and value.startswith("{"):
        try:
            return json.loads(value)
        except ValueError:
            return None
    return value if isinstance(value, dict) else None


def _content_digest(path: Path) -> tuple[str, int]:
    import hashlib
    digest, size = hashlib.sha256(), 0
    for line in lf.lines(path):
        if line is None:
            continue
        digest.update(line + b"\n")
        size += len(line) + 1
    return digest.hexdigest(), size


def _visible(role: str, text: str) -> bool:
    if role == "user":
        stripped = text.lstrip()
        return bool(stripped) and not stripped.startswith(INJECTED)
    return bool(text.strip())


def _parts(content) -> tuple[str, tuple[SourceAttachment, ...]]:
    texts, files = [], []
    if isinstance(content, list):
        for part in content:
            if not isinstance(part, dict):
                continue
            kind = part.get("type")
            if kind in ("input_text", "output_text", "text") and isinstance(part.get("text"), str):
                texts.append(part["text"])
            elif kind in ("input_image", "image"):
                url = part.get("image_url")
                embedded = isinstance(url, str) and url.startswith("data:")
                files.append(SourceAttachment("image", "embedded" if embedded else "remote" if url else "missing",
                                              media="image", source=None if embedded else url))
    else:
        texts.append(lf.text_of(content))
    return "\n".join(texts), tuple(files)


def decode(path: Path, cancel: threading.Event | None = None) -> Iterator[SourceMessage]:
    """Visible history of one rollout in source order.

    Newer rollouts carry each turn twice: as `response_item` and as an `event_msg` summary. When response
    items with user or assistant messages exist they are authoritative and the event copies are ignored;
    older rollouts that only have events are decoded from them. Equal text is never merged across turns.

    Every response item is always part of the result; event copies only when no dialog response exists.
    So until the first dialog response both are held in order, and from then on responses stream out as
    they are read: a 350 MiB rollout is decoded without being held in memory.
    """
    held: list[tuple[str, SourceMessage]] = []
    out: list[SourceMessage] = []  # ready to yield, drained after every record
    calls: dict[str, str] = {}
    model = None
    seq = 0
    order = 0
    gaps = 0
    dialog = False
    responses, events = "response", "event"

    def emit(message):
        nonlocal order
        out.append(dataclasses.replace(message, seq=order))
        order += 1

    def add(target, **fields):
        nonlocal seq, dialog
        message = SourceMessage(seq=seq, **fields)
        seq += 1
        if dialog:
            if target is responses:
                emit(message)
            return
        if target is responses and message.role in ("user", "assistant") and message.kind == "message":
            dialog = True  # responses are authoritative: drop held events, release held responses in order
            for kind, kept in held:
                if kind is responses:
                    emit(kept)
            held.clear()
            emit(message)
            return
        held.append((target, message))

    for index, record in enumerate(lf.records(path)):
        check(cancel)
        if out:
            yield from out
            out.clear()
        if record.get("__invalid__") or record.get("__oversized__"):
            gaps += 1
            continue
        kind = record.get("type")
        payload = record.get("payload") if isinstance(record.get("payload"), dict) else record
        t = lf.iso_time(record.get("timestamp"))
        native = str(payload.get("id") or record.get("ordinal") or f"line-{index}")
        if kind == "turn_context":
            model = payload.get("model") or model
            continue
        item_type = payload.get("type")
        if kind in ("response_item", None) and item_type == "message":
            role = payload.get("role")
            if role not in ("user", "assistant"):
                continue  # developer and system instructions stay out
            text, files = _parts(payload.get("content"))
            if _visible(role, text) or files:
                add(responses, native_id=native, text=text, author="owner" if role == "user" else f"codex:{model or ''}",
                    role=role, t=t, attachments=files)
        elif kind in ("response_item", None) and item_type == "agent_message":
            text = lf.text_of(payload.get("content"))
            if text.strip():
                add(responses, native_id=native, text=text, author=str(payload.get("author") or "agent"),
                    role="assistant", kind="agent_message", t=t)
        elif kind in ("response_item", None) and item_type in ("function_call", "custom_tool_call", "local_shell_call"):
            args = payload.get("arguments") if item_type == "function_call" else payload.get("input")
            text = f"{payload.get('name') or item_type}\n{args if isinstance(args, str) else json.dumps(args)}"
            calls[str(payload.get("call_id"))] = native
            add(responses, native_id=native, text=lf.bounded(text, TOOL_LIMIT), author="tool", role="tool",
                kind="tool_call", t=t)
        elif kind in ("response_item", None) and item_type in ("function_call_output", "custom_tool_call_output"):
            output = payload.get("output")
            text = output if isinstance(output, str) else json.dumps(output)
            parent = calls.get(str(payload.get("call_id")))
            add(responses, native_id=native, text=lf.bounded(text, TOOL_LIMIT), author="tool", role="tool",
                kind="tool_result", t=t, parent=parent)
        elif kind == "compacted":
            add(responses, native_id=native, text="", author="system", role="system", kind="compaction", t=t)
        elif kind == "event_msg" and item_type in ("user_message", "agent_message"):
            text = payload.get("message")
            if isinstance(text, str) and _visible("user" if item_type == "user_message" else "assistant", text):
                role = "user" if item_type == "user_message" else "assistant"
                add(events, native_id=f"event-{index}", text=text, role=role, t=t,
                    author="owner" if role == "user" else f"codex:{model or ''}")
    for _, message in held:  # no dialog response: events and the other responses, in source order
        emit(message)
    yield from out
    if gaps:
        yield SourceMessage(f"gap-{gaps}", order, f"{gaps} unreadable records were skipped", author="system",
                            role="system", kind="gap", state="unknown")
