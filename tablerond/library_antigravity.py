"""Source adapter for Google Antigravity (docs/CHAT_EXCHANGE.md §4.3).

Antigravity documents its conversation commands but not a transcript format. This adapter therefore lists
what it can prove and reads only what the owner links:

- `agy conversations list --limit 0` (read-only) gives IDs, sizes, dates, status and titles of CLI
  conversations; `cache/last_conversations.json` maps workspace folders to their latest conversation.
- Legacy `.gemini/antigravity/conversations/*.pb` records and SQLite stores are detected and reported as
  formats without a tested reader. They stay visible as metadata; plans under `brain/<id>/` are counted.
- A readable transcript (Markdown or text with speaker labels) the owner links is previewed with its speaker
  mapping and attached to the same conversation entry. Nothing is fabricated from titles, plans or file names.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
from typing import Iterator

from . import config, library_files as lf
from .library_sources import (Discovery, SourceChat, SourceMessage, SourceProject, SourceRoot, capabilities,
                              check, fingerprint)

CONVERSATION = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
PROFILES = ("app", "ide", "cli")
# "User: text", "## User: text", "**User:** text" and "**User**: text"
SPEAKER = re.compile(r"^(?:#{1,6}\s*)?(?:\*\*)?([A-Za-z][\w .-]{0,40}?)(?:\*\*)?\s*:\s*(?:\*\*)?\s*(.*)$")
MAX_TRANSCRIPT = 32 * 1024 * 1024


def preview_transcript(text: str) -> dict:
    """Split a linked transcript at speaker labels. The owner maps each label to user or assistant."""
    segments: list[dict] = []
    for line in text.splitlines():
        match = SPEAKER.match(line.strip()) if line.strip() else None
        if match and (not segments or line.strip() != segments[-1]["text"]):
            segments.append({"speaker": match.group(1).strip(), "text": match.group(2)})
        elif segments:
            segments[-1]["text"] += "\n" + line
    for segment in segments:
        segment["text"] = segment["text"].strip()
    labels: dict[str, int] = {}
    for segment in segments:
        labels[segment["speaker"]] = labels.get(segment["speaker"], 0) + 1
    return {"segments": segments, "speakers": labels}


def parse_list(output: str) -> list[dict]:
    """Rows of `agy conversations list`: ID, SIZE, MODIFIED, STATUS, TITLE (text output, no JSON flag)."""
    rows = []
    for line in output.splitlines():
        match = re.match(r"\s*(%s)\s+(\S+(?:\s[KMGT]?B)?)\s+(\S+(?:\s\S+)?)\s+(active|idle)\s*(.*)$"
                         % CONVERSATION.pattern, line)
        if match:
            rows.append({"id": match.group(1), "size": match.group(2), "modified": match.group(3),
                         "status": match.group(4), "title": match.group(5).strip()})
    return rows


class AntigravityAdapter:
    connector = "antigravity"

    def __init__(self, profile: str, root: str | Path | None = None, *, executable: str | None = None,
                 transcripts: dict[str, dict] | None = None):
        """`profile` is app, ide or cli. `transcripts` maps a conversation ID to {"path", "speakers"} links
        the owner confirmed; speakers maps each label to "user" or "assistant"."""
        if profile not in PROFILES:
            raise ValueError("choose the app, ide or cli profile")
        self.profile = profile
        self.root = (lf.env_path(str(root)) if root else Path.home() / ".gemini").resolve()
        info = self.root.stat()
        self.profile_ns = fingerprint("antigravity", profile, os.path.normcase(str(self.root)), info.st_dev, info.st_ino)
        self.executable = executable
        self.transcripts = dict(transcripts or {})

    def _agy(self) -> str | None:
        if self.executable:
            return self.executable
        return shutil.which("agy") if self.profile == "cli" else None

    def probe(self) -> dict:
        formats = []
        if self._agy():
            formats.append("agy conversations list")
        if (self.root / "antigravity" / "conversations").is_dir():
            formats.append("legacy .pb (no tested reader)")
        formats.append("linked transcript")
        return {"version": None, "formats": formats, "capabilities": capabilities(
            list=True, read_text="only for linked transcripts", hierarchy="recorded forks are not exposed",
            attachments="plan files are counted, not read", refresh=True,
            open_existing=True if self._agy() else "the agy command was not found",
            fork="interactive /fork inside the client only",
            continue_new=True if self._agy() else "the agy command was not found")}

    def _listed(self, found: Discovery) -> list[dict]:
        exe = self._agy()
        if not exe:
            return []
        try:
            done = subprocess.run([exe, "conversations", "list", "--limit", "0"], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=30, creationflags=config.NO_WINDOW,
                                  stdin=subprocess.DEVNULL)
        except (OSError, subprocess.TimeoutExpired) as exc:
            found.problems.append({"location": "agy", "reason": f"listing failed: {exc}"})
            found.complete = False
            return []
        if done.returncode != 0:
            found.problems.append({"location": "agy", "reason": "listing failed"})
            found.complete = False
            return []
        return parse_list(done.stdout)

    def _workspaces(self) -> dict[str, str]:
        path = self.root / "antigravity-cli" / "cache" / "last_conversations.json"
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return {v: k for k, v in data.items() if isinstance(k, str) and isinstance(v, str)} if isinstance(data, dict) else {}

    def discover(self, cancel: threading.Event | None = None) -> Discovery:
        found = Discovery()
        rows = {r["id"]: r for r in self._listed(found)}
        legacy = self.root / "antigravity" / "conversations"
        if legacy.is_dir():
            for path in legacy.glob("*.pb"):
                if CONVERSATION.fullmatch(path.stem) and path.stem not in rows:
                    rows[path.stem] = {"id": path.stem, "title": "", "status": "", "legacy": True,
                                       "modified": None, "size": path.stat().st_size}
        for store in sorted(self.root.glob("antigravity*/**/*.db")) + sorted(self.root.glob("antigravity*/**/*.sqlite")):
            found.problems.append({"location": store.name, "reason": "conversation database without a tested reader"})
        workspaces = self._workspaces()
        projects: dict[str, SourceProject] = {}
        for position, (cid, row) in enumerate(sorted(rows.items())):
            check(cancel)
            workspace = workspaces.get(cid)
            key = None
            if workspace:
                key = f"cwd:{os.path.normcase(workspace)}"
                projects.setdefault(key, SourceProject(key, Path(workspace).name,
                                                       (SourceRoot(workspace, os.path.normcase(workspace)),)))
            link = self.transcripts.get(cid)
            plans = self.root / "antigravity" / "brain" / cid
            details = {"status": row.get("status") or None, "size": row.get("size"),
                       "legacy_record": bool(row.get("legacy")) or None,
                       "plans": len(list(plans.glob("*"))) if plans.is_dir() else None,
                       "transcript": "linked" if link else "not available"}
            revision = fingerprint(row.get("modified"), row.get("size"))
            if link:
                try:
                    size, mtime, ino = lf.stamp(Path(link["path"]))
                    revision = fingerprint(revision, size, mtime, ino, json.dumps(link.get("speakers"), sort_keys=True))
                except OSError:
                    details["transcript"] = "linked file missing"
            found.chats.append(SourceChat(
                cid, key, row.get("title") or f"Antigravity {cid[:8]}", position=position,
                availability="readable" if link and details["transcript"] == "linked" else "metadata",
                revision=revision, location=cid, details={k: v for k, v in details.items() if v is not None}))
        found.projects = list(projects.values())
        return found

    def read(self, chat: SourceChat, cancel: threading.Event | None = None) -> Iterator[SourceMessage]:
        link = self.transcripts.get(chat.native_id)
        if not link:
            raise LookupError("no readable transcript is linked to this conversation")
        raw = Path(link["path"]).read_bytes()
        if len(raw) > MAX_TRANSCRIPT:
            raise ValueError("transcript too large")
        speakers = link.get("speakers") or {}
        for seq, segment in enumerate(preview_transcript(raw.decode("utf-8", errors="replace"))["segments"]):
            check(cancel)
            role = speakers.get(segment["speaker"])
            if role not in ("user", "assistant"):
                role = None  # unmapped speakers stay unknown, never guessed
            yield SourceMessage(f"t{seq}", seq, segment["text"], author=segment["speaker"], role=role,
                                state="final" if role else "unknown")
