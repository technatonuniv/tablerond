"""Synthetic source histories for library tests. No real transcripts, paths or accounts (AGENTS.md: Privacy).

Each builder writes the smallest valid structure the corresponding reader accepts, with distinctive
synthetic facts ("FACT-…") so tests can prove that selected content arrived and excluded content did not.
"""
from __future__ import annotations

import json
from pathlib import Path

from tablerond import config

T0 = 1_780_000_000.0


def native_chat(project: Path, name: str, title: str, texts: list[tuple[str, str]], *, forked_from=None,
                attachments: dict[int, list[tuple[str, bytes]]] | None = None, **extra) -> Path:
    """A Tablerond chat folder: `texts` is [(who, text)], `attachments` maps message index → [(name, bytes)]."""
    folder = config.chat_root(project) / name
    folder.mkdir(parents=True)
    messages = []
    for i, (who, text) in enumerate(texts):
        message = {"id": i, "who": who, "text": text, "t": T0 + i}
        for n, (file_name, data) in enumerate((attachments or {}).get(i, [])):
            stored = f"attachments/{i}-{n}-{file_name}"
            (folder / "attachments").mkdir(exist_ok=True)
            (folder / stored).write_bytes(data)
            message.setdefault("attachments", []).append({"name": file_name, "file": stored, "kind": "text"})
        messages.append(message)
    state = {"format": 4, "id": name, "title": title, "created": T0, "updated": T0 + len(texts), "lang": "en",
             "members": ["claude", "codex"], "mode": "discuss", "messages": messages,
             "spent": {"tokens": 10 * len(texts), "usd": 0.0, "by": {}}, **extra}
    if forked_from:
        state["forked_from"] = forked_from
    (folder / "chat.json").write_text(json.dumps(state), encoding="utf-8")
    return folder


def native_project(root: Path, name: str = "alpha") -> Path:
    """Two chats, a fork of the first at message 1, one attachment and one damaged chat."""
    project = root / name
    project.mkdir()
    native_chat(project, "20260101-100000", "Storage design",
                [("owner", "Which store? FACT-STORE-1"), ("claude", "SQLite with one writer."),
                 ("codex", "Agreed, add FTS5. AGREED")],
                attachments={0: [("notes.txt", b"FACT-ATTACHMENT")]}, pins=[1])
    native_chat(project, "20260102-100000", "Storage design (fork)",
                [("owner", "Which store? FACT-STORE-1"), ("claude", "SQLite with one writer."),
                 ("owner", "Try PostgreSQL instead FACT-FORK-2")],
                forked_from={"chat": f"{config.project_id(project)}/20260101-100000", "id": 1})
    broken = config.chat_root(project) / "20260103-100000"
    broken.mkdir()
    (broken / "chat.json").write_text("{not json", encoding="utf-8")
    trash = config.chat_root(project) / ".trash" / "20251231-000000"
    trash.mkdir(parents=True)
    (trash / "chat.json").write_text("{}", encoding="utf-8")
    return project
