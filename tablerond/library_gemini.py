"""Source adapters for Gemini CLI sessions and Gemini Apps Takeout exports (docs/CHAT_EXCHANGE.md §4.4).

Gemini CLI writes `<home>/.gemini/tmp/<project hash>/chats/session-*.jsonl` (legacy: one `.json` object).
A JSONL session is rebuilt the way the CLI rebuilds it: message lines keyed by `id` (a later line with the
same `id` replaces it), `$patch`, `$rewindTo` and `$set` records applied in order. The directory hash is the
SHA-256 of the project root, so a project is named only when a known root hashes to it; otherwise it stays
an unconfirmed hash. Thoughts are never decoded.

Gemini Apps history comes only from a Takeout export the owner selected (My Activity → Gemini Apps, JSON or
inert HTML). Activity has no conversation key, so every record lands in Unassigned activity with a stable
identity: a repeated export updates the same records. No account access, no browser, no fetching of links.
"""
from __future__ import annotations

from html.parser import HTMLParser
import hashlib
import json
import os
from pathlib import Path
import re
import threading
from typing import Iterator

from . import library_files as lf
from .library_sources import (Discovery, SourceAttachment, SourceChat, SourceMessage, SourceProject,
                              SourceRelation, SourceRoot, capabilities, check, fingerprint)

HASH = re.compile(r"[0-9a-f]{64}")
SESSION_FILE = re.compile(r"(session-[\w-]{1,80}|[\w-]{1,80})\.jsonl?$")
TOOL_LIMIT = 20_000
MAX_LEGACY = 128 * 1024 * 1024


def resolve_home(explicit: str | Path | None = None) -> Path:
    """The folder that contains `.gemini`: explicit choice, then GEMINI_CLI_HOME, then the user home."""
    for candidate in (explicit, os.environ.get("GEMINI_CLI_HOME")):
        path = lf.env_path(str(candidate)) if candidate else None
        if path:
            return path
    return Path.home()


def project_hash(root: str) -> str:
    return hashlib.sha256(root.encode("utf-8")).hexdigest()


def rebuild(path: Path) -> tuple[dict, list[dict], int]:
    """Metadata, ordered messages and the number of unreadable lines of one session file."""
    if path.suffix == ".json":
        data = json.loads(path.read_bytes()[:MAX_LEGACY + 1])
        if not isinstance(data, dict) or not isinstance(data.get("messages"), list):
            raise ValueError("not a Gemini conversation record")
        return ({k: v for k, v in data.items() if k != "messages"},
                [m for m in data["messages"] if isinstance(m, dict) and isinstance(m.get("id"), str)], 0)
    meta: dict = {}
    messages: dict[str, dict] = {}
    gaps = 0
    for record in lf.records(path):
        if record.get("__invalid__") or record.get("__oversized__"):
            gaps += 1
            continue
        if isinstance(record.get("$rewindTo"), str):
            ids = list(messages)
            if record["$rewindTo"] in messages:
                for mid in ids[ids.index(record["$rewindTo"]):]:
                    del messages[mid]
        elif isinstance(record.get("$patch"), dict):
            patch = record["$patch"]
            for update in patch.get("updates") or ([patch] if isinstance(patch.get("id"), str) else []):
                target = messages.get(update.get("id")) if isinstance(update, dict) else None
                if target is None:
                    continue
                if "content" in update:
                    target["content"] = update["content"]
                for call in update.get("toolCalls") or []:
                    for existing in target.get("toolCalls") or []:
                        if isinstance(call, dict) and existing.get("id") == call.get("id") and "result" in call:
                            existing["result"] = call["result"]
            for mid in patch.get("removeIds") or []:
                messages.pop(mid, None)
            order = [m for m in patch.get("orderIds") or [] if m in messages]
            if order:
                rest = [m for m in messages if m not in order]
                messages = {m: messages[m] for m in order + rest}
        elif isinstance(record.get("id"), str):
            messages[record["id"]] = record  # a later line with the same id replaces it in place
        elif isinstance(record.get("$set"), dict):
            meta.update({k: v for k, v in record["$set"].items() if k != "messages"})
            legacy = record["$set"].get("messages")
            if isinstance(legacy, list):  # deprecated full-history checkpoint
                messages = {m["id"]: m for m in legacy if isinstance(m, dict) and isinstance(m.get("id"), str)}
        elif isinstance(record.get("sessionId"), str) and isinstance(record.get("projectHash"), str):
            meta.update(record)
    if not meta.get("sessionId"):
        raise ValueError("no session header")
    return meta, list(messages.values()), gaps


class GeminiCliAdapter:
    connector = "gemini_cli"

    def __init__(self, home: str | Path | None = None, known_roots: list[str] | None = None):
        """`known_roots` are project folders already known to the owner; a root confirms a project hash."""
        self.home = resolve_home(home).resolve()
        self.base = self.home / ".gemini"
        info = self.home.stat()
        self.profile_ns = fingerprint("gemini_cli", os.path.normcase(str(self.home)), info.st_dev, info.st_ino)
        self.known = {project_hash(r): r for r in known_roots or []}
        self._files: dict[str, Path] = {}

    def probe(self) -> dict:
        return {"version": None, "formats": ["session jsonl", "legacy session json"],
                "capabilities": capabilities(list=True, read_text=True, hierarchy="sub-agent sessions only",
                                             attachments="not recorded", refresh=True, open_existing=True,
                                             fork="not supported by this client", continue_new=True)}

    def discover(self, cancel: threading.Event | None = None) -> Discovery:
        found = Discovery()
        tmp = self.base / "tmp"
        if not tmp.is_dir():
            found.problems.append({"location": ".gemini/tmp", "reason": "no sessions folder"})
            return found
        projects: dict[str, SourceProject] = {}
        for folder in sorted(p for p in tmp.iterdir() if p.is_dir() and not p.is_symlink()):
            chats = folder / "chats"
            if not chats.is_dir():
                continue
            files = [(p, None) for p in sorted(chats.glob("*.json*"))]
            files += [(p, p.parent.name) for sub in sorted(chats.iterdir()) if sub.is_dir()
                      for p in sorted(sub.glob("*.jsonl"))]
            for path, parent in files:
                check(cancel)
                if not SESSION_FILE.fullmatch(path.name) or path.is_symlink():
                    continue
                try:
                    meta, messages, gaps = rebuild(path)
                except (OSError, ValueError) as exc:
                    found.problems.append({"location": f"{folder.name[:12]}/{path.name}", "reason": str(exc)})
                    continue
                key = self._project(folder.name, meta, projects)
                sid = str(meta["sessionId"])
                self._files[sid] = path
                sub = meta.get("subagentMetadata") if isinstance(meta.get("subagentMetadata"), dict) else {}
                parent_id = sub.get("parentSessionId") or parent
                first_user = next((_text(m) for m in messages if m.get("type") == "user"), "")
                size, mtime, ino = lf.stamp(path)
                found.chats.append(SourceChat(
                    sid, key, str(meta.get("summary") or sub.get("agentName") or first_user[:80] or sid)[:200],
                    kind="agent" if meta.get("kind") == "subagent" or parent else "conversation",
                    created=lf.iso_time(meta.get("startTime")), last_activity=lf.iso_time(meta.get("lastUpdated")),
                    availability="readable" if messages else "metadata",
                    revision=fingerprint(path.name, size, mtime, ino), location=sid,
                    details={k: v for k, v in {"messages": len(messages), "gaps": gaps or None,
                                               "project_hash": meta.get("projectHash"),
                                               "agent": sub.get("agentName"), "model": sub.get("model"),
                                               "legacy": path.suffix == ".json" or None}.items() if v is not None}))
                if isinstance(parent_id, str) and parent_id:
                    found.relations.append(SourceRelation("agent_of", sid, parent_id,
                                                          anchor=sub.get("parentCallId"),
                                                          evidence={"field": "subagentMetadata"}))
        found.projects = list(projects.values())
        return found

    def _project(self, folder_hash: str, meta: dict, projects: dict) -> str:
        recorded = meta.get("projectHash") if isinstance(meta.get("projectHash"), str) else folder_hash
        candidates = dict(self.known)
        for directory in meta.get("directories") or []:
            if isinstance(directory, str):
                candidates.setdefault(project_hash(directory), directory)
        root = candidates.get(recorded)
        key = f"cwd:{os.path.normcase(root)}" if root else f"hash:{recorded}"
        if key not in projects:
            projects[key] = SourceProject(key, Path(root).name if root else f"Gemini project {recorded[:8]}",
                                          (SourceRoot(root, os.path.normcase(root)),) if root else ())
        return key

    def read(self, chat: SourceChat, cancel: threading.Event | None = None) -> Iterator[SourceMessage]:
        path = self._files.get(chat.native_id)
        if path is None:
            self.discover(cancel)
            path = self._files.get(chat.native_id)
        if path is None:
            raise LookupError("no readable session")
        _, messages, gaps = rebuild(path)
        seq = 0
        for m in messages:
            check(cancel)
            kind = m.get("type")
            t = lf.iso_time(m.get("timestamp"))
            text = _text(m)
            if kind == "user":
                if text:
                    yield SourceMessage(m["id"], seq, text, author="owner", role="user", t=t)
                    seq += 1
            elif kind == "gemini":
                tokens = m.get("tokens") if isinstance(m.get("tokens"), dict) else None
                if text:
                    yield SourceMessage(m["id"], seq, text, author=f"gemini:{m.get('model') or ''}",
                                        role="assistant", t=t, usage=tokens)
                    seq += 1
                for call in m.get("toolCalls") or []:
                    if not isinstance(call, dict):
                        continue
                    cid = f"{m['id']}/{call.get('id')}"
                    yield SourceMessage(cid, seq, lf.bounded(f"{call.get('name')}\n{json.dumps(call.get('args'))}",
                                                             TOOL_LIMIT),
                                        author="tool", role="tool", kind="tool_call", t=lf.iso_time(call.get("timestamp")))
                    seq += 1
                    if call.get("result") is not None:
                        yield SourceMessage(f"{cid}/result", seq, lf.bounded(_parts_text(call["result"]), TOOL_LIMIT),
                                            author="tool", role="tool", kind="tool_result", parent=cid)
                        seq += 1
            elif kind in ("info", "error", "warning") and text:
                yield SourceMessage(m["id"], seq, text, author="system", role="system", kind=kind, t=t)
                seq += 1
        if gaps:
            yield SourceMessage(f"gap-{gaps}", seq, f"{gaps} unreadable records were skipped", author="system",
                                role="system", kind="gap", state="unknown")


def _parts_text(value) -> str:
    if isinstance(value, dict):
        if isinstance(value.get("text"), str):
            return value["text"]
        response = value.get("functionResponse")
        if isinstance(response, dict):
            return json.dumps(response.get("response"), ensure_ascii=False)
        return ""
    if isinstance(value, list):
        return "\n".join(t for t in (_parts_text(v) for v in value) if t)
    return value if isinstance(value, str) else ""


def _text(message: dict) -> str:
    # displayContent is what the person saw; content may carry injected context.
    shown = message.get("displayContent")
    return _parts_text(shown if shown is not None else message.get("content")).strip()


# -- Gemini Apps (Takeout) ---------------------------------------------------------------------------

class _Cells(HTMLParser):
    """Collect the text of each `outer-cell` block of a My Activity HTML page. Scripts and styles are ignored,
    links are never followed."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.cells: list[list[str]] = []
        self._depth = 0
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        classes = dict(attrs).get("class") or ""
        if tag in ("script", "style"):
            self._skip += 1
        if tag == "div":
            if "outer-cell" in classes.split():
                self.cells.append([])
                self._depth = 1
            elif self._depth:
                self._depth += 1
                self.cells[-1].append("\n")  # blocks are separate lines of the record
        if tag in ("br", "p") and self._depth and self.cells:
            self.cells[-1].append("\n")

    def handle_endtag(self, tag):
        if tag in ("script", "style") and self._skip:
            self._skip -= 1
        if tag == "div" and self._depth:
            self._depth -= 1
            if self._depth and self.cells:
                self.cells[-1].append("\n")

    def handle_data(self, data):
        if self._depth and not self._skip and self.cells:
            self.cells[-1].append(data)


class GeminiAppsAdapter:
    connector = "gemini_apps"

    def __init__(self, export: str | Path):
        """`export` is a Takeout folder or a single My Activity JSON/HTML file the owner selected."""
        self.export = Path(export).resolve()
        self.profile_ns = fingerprint("gemini_apps", "takeout")  # one namespace: re-imports update records
        self._records: dict[str, dict] = {}

    def probe(self) -> dict:
        return {"version": None, "formats": ["Takeout My Activity JSON", "Takeout My Activity HTML"],
                "capabilities": capabilities(list=True, read_text=True,
                                             hierarchy="activity has no conversation key",
                                             attachments="names of uploaded files only", refresh=True,
                                             open_existing="open the site and attach the reviewed material",
                                             fork="not supported", continue_new="assisted: the owner attaches")}

    def _files(self) -> list[Path]:
        if self.export.is_file():
            return [self.export]
        found = []
        for path in self.export.rglob("*"):
            if path.is_file() and not path.is_symlink() and path.suffix.lower() in (".json", ".html") \
                    and "activity" in path.stem.lower().replace(" ", ""):
                found.append(path)
        return sorted(found)

    def _entries(self, path: Path) -> list[dict]:
        if path.suffix.lower() == ".json":
            data = json.loads(path.read_bytes())
            items = data if isinstance(data, list) else []
            out = []
            for item in items:
                if not isinstance(item, dict):
                    continue
                products = item.get("products") or []
                header = str(item.get("header") or "")
                if "Gemini" not in header and not any("Gemini" in str(p) for p in products):
                    continue  # only the chosen product enters the library
                answer = "\n".join(_html_text(h.get("html", "")) for h in item.get("safeHtmlItem") or []
                                   if isinstance(h, dict))
                files = [str(f.get("name") if isinstance(f, dict) else f) for f in item.get("attachedFiles") or []]
                out.append({"time": item.get("time"), "prompt": _strip_prefix(str(item.get("title") or "")),
                            "answer": answer.strip(), "files": files})
            return out
        parser = _Cells()
        parser.feed(path.read_text(encoding="utf-8", errors="replace"))
        out = []
        for cell in parser.cells:
            lines = [line.strip() for line in "".join(cell).splitlines() if line.strip()]
            if not lines or not lines[0].startswith("Gemini"):
                continue
            body = lines[1:]
            prompt = _strip_prefix(body[0]) if body else ""
            out.append({"time": None, "time_text": body[1] if len(body) > 1 else "", "prompt": prompt,
                        "answer": "\n".join(body[2:]), "files": []})
        return out

    def discover(self, cancel: threading.Event | None = None) -> Discovery:
        found = Discovery()
        files = self._files()
        if not files:
            found.problems.append({"location": self.export.name, "reason": "no My Activity file for Gemini Apps"})
            found.complete = False
        for path in files:
            check(cancel)
            try:
                entries = self._entries(path)
            except (OSError, ValueError) as exc:
                found.problems.append({"location": path.name, "reason": f"unreadable: {exc}"})
                found.complete = False
                continue
            seen: dict[str, int] = {}
            for entry in entries:
                base = fingerprint(entry.get("time") or entry.get("time_text"), entry["prompt"])
                # Two identical prompts at the same recorded time are separate records, kept by occurrence order.
                seen[base] = seen.get(base, 0) + 1
                native = f"{base[:32]}-{seen[base]}"
                self._records[native] = entry
                t = lf.iso_time(entry.get("time"))
                found.chats.append(SourceChat(
                    native, None, (entry["prompt"] or "Gemini activity")[:200], created=t, last_activity=t,
                    availability="readable" if entry["prompt"] or entry["answer"] else "metadata",
                    revision=fingerprint(entry["prompt"], entry["answer"], *entry["files"]), location=native,
                    details={"files": entry["files"] or None, "export": path.name}))
        # A full re-import may legitimately contain fewer records (deleted activity); deletion stays explicit.
        found.complete = found.complete and bool(files)
        return found

    def read(self, chat: SourceChat, cancel: threading.Event | None = None) -> Iterator[SourceMessage]:
        entry = self._records.get(chat.native_id)
        if entry is None:
            self.discover(cancel)
            entry = self._records.get(chat.native_id)
        if entry is None:
            raise LookupError("this activity is not in the selected export")
        t = lf.iso_time(entry.get("time"))
        files = tuple(SourceAttachment(name, "missing", source="takeout") for name in entry["files"])
        if entry["prompt"] or files:
            yield SourceMessage("prompt", 0, entry["prompt"], author="owner", role="user", t=t, attachments=files)
        if entry["answer"]:
            yield SourceMessage("answer", 1, entry["answer"], author="gemini", role="assistant", t=t)


def _strip_prefix(title: str) -> str:
    for prefix in ("Prompted ", "Asked "):
        if title.startswith(prefix):
            return title[len(prefix):]
    return title


def _html_text(html: str) -> str:
    parser = _Cells()
    parser.feed(f'<div class="outer-cell">{html}</div>')
    return "".join(parser.cells[0]).strip() if parser.cells else ""
