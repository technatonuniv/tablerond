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


# -- Codex ------------------------------------------------------------------------------------------

CODEX_IDS = ["019a0000-0000-7000-8000-00000000000%d" % i for i in range(1, 7)]


def _iso(i: int) -> str:
    return "2026-05-%02dT10:00:00.000Z" % (1 + i)


def codex_rollout(thread_id: str, cwd: str, *, old_format: bool = False, extra: list | None = None) -> list[dict]:
    """Records of a synthetic rollout. The new format carries each turn as response items and events."""
    out = [{"type": "session_meta", "timestamp": _iso(0), "payload": {
        "id": thread_id, "cwd": cwd, "cli_version": "0.177.4", "originator": "codex_exec", "timestamp": _iso(0)}}]
    turns = [("user", f"Plan the parser FACT-CODEX-{thread_id[-1]}"), ("assistant", "Stream records one by one.")]
    out.append({"type": "turn_context", "payload": {"model": "gpt-test", "cwd": cwd}})
    if old_format:
        for role, text in turns:
            out.append({"type": "event_msg", "timestamp": _iso(1),
                        "payload": {"type": "user_message" if role == "user" else "agent_message", "message": text}})
        return out + (extra or [])
    out.append({"type": "response_item", "payload": {"type": "message", "role": "developer",
                                                     "content": [{"type": "input_text", "text": "SECRET-DEV"}]}})
    out.append({"type": "response_item", "payload": {"type": "message", "role": "user", "content": [
        {"type": "input_text", "text": "<environment_context>SECRET-ENV</environment_context>"}]}})
    for i, (role, text) in enumerate(turns):
        part = "input_text" if role == "user" else "output_text"
        out.append({"type": "response_item", "timestamp": _iso(i + 1), "payload": {
            "type": "message", "id": f"msg-{i}", "role": role, "content": [{"type": part, "text": text}]}})
        out.append({"type": "event_msg", "timestamp": _iso(i + 1), "payload": {
            "type": "user_message" if role == "user" else "agent_message", "message": text}})
    out.append({"type": "response_item", "payload": {"type": "reasoning", "summary": [],
                                                     "encrypted_content": "SECRET-REASONING"}})
    out.append({"type": "response_item", "payload": {"type": "function_call", "id": "fc-1", "call_id": "c1",
                                                     "name": "shell", "arguments": "{\"cmd\": \"ls\"}"}})
    out.append({"type": "response_item", "payload": {"type": "function_call_output", "id": "fo-1",
                                                     "call_id": "c1", "output": "README.md"}})
    # The same words again in a new turn are a real turn, not a duplicate.
    out.append({"type": "response_item", "timestamp": _iso(4), "payload": {
        "type": "message", "id": "msg-9", "role": "user", "content": [{"type": "input_text", "text": turns[0][1]}]}})
    return out + (extra or [])


def write_jsonl(path: Path, records: list, *, compress: bool = False, tail: str = "") -> Path:
    lines = (r if isinstance(r, str) else json.dumps(r) for r in records)  # a str is written as is (malformed)
    data = ("\n".join(lines) + "\n" + tail).encode()
    path.parent.mkdir(parents=True, exist_ok=True)
    if compress:
        from compression import zstd
        data = zstd.compress(data)
        path = path.with_name(path.name + ".zst")
    path.write_bytes(data)
    return path


def codex_home(root: Path, project_dir: Path) -> Path:
    """A Codex home with a catalogue, plain and compressed sessions, an archive and a sub-agent."""
    import sqlite3
    home = root / "codex-home"
    cwd = str(project_dir)
    ids = CODEX_IDS
    day = home / "sessions" / "2026" / "05" / "01"
    write_jsonl(day / f"rollout-2026-05-01T10-00-00-{ids[0]}.jsonl", codex_rollout(ids[0], cwd))
    # The same thread twice: identical plain and compressed copies count once.
    write_jsonl(day / f"rollout-2026-05-01T11-00-00-{ids[1]}.jsonl", codex_rollout(ids[1], cwd))
    write_jsonl(day / f"rollout-2026-05-01T11-00-00-{ids[1]}.jsonl", codex_rollout(ids[1], cwd), compress=True)
    write_jsonl(day / f"rollout-2026-05-01T12-00-00-{ids[2]}.jsonl", codex_rollout(ids[2], cwd, old_format=True),
                tail="{\"type\": \"event_msg\", \"payload\": {\"type\": \"user_mess")  # partial tail
    write_jsonl(home / "archived_sessions" / f"rollout-2026-05-01T13-00-00-{ids[3]}.jsonl",
                codex_rollout(ids[3], str(root / "elsewhere")), compress=True)
    write_jsonl(day / f"rollout-2026-05-01T14-00-00-{ids[4]}.jsonl", codex_rollout(ids[4], cwd))
    (home / "session_index.jsonl").write_text(json.dumps({"id": ids[2], "thread_name": "Old format chat",
                                                          "updated_at": _iso(3)}) + "\n", encoding="utf-8")
    db = sqlite3.connect(home / "state_5.sqlite")
    db.executescript("""
        CREATE TABLE threads (id TEXT PRIMARY KEY, rollout_path TEXT, created_at INTEGER, updated_at INTEGER,
            source TEXT, cwd TEXT, title TEXT, archived INTEGER, is_pinned INTEGER, thread_section_id TEXT,
            section_position INTEGER, agent_nickname TEXT, model TEXT, git_branch TEXT, tokens_used INTEGER);
        CREATE TABLE thread_sections (id TEXT PRIMARY KEY, name TEXT, appearance TEXT);
        CREATE TABLE projects (id TEXT PRIMARY KEY, name TEXT, metadata TEXT, position INTEGER,
            created_at_ms INTEGER, updated_at_ms INTEGER);
        CREATE TABLE project_roots (project_id TEXT, position INTEGER, path TEXT);
        CREATE TABLE thread_spawn_edges (parent_thread_id TEXT, child_thread_id TEXT, status TEXT);
    """)
    db.execute("INSERT INTO projects VALUES ('p1', 'Parser', '{}', 0, 0, 0)")
    db.execute("INSERT INTO project_roots VALUES ('p1', 0, ?)", (cwd,))
    db.execute("INSERT INTO thread_sections VALUES ('s1', 'Design', '{}')")
    rows = [(ids[0], "Parser plan", 0, 1, "s1", 1, None, None), (ids[1], "Duplicate copies", 0, 0, None, 0, None, None),
            (ids[3], "Archived elsewhere", 1, 0, None, 0, None, None),
            (ids[4], "Reviewer", 0, 0, None, 0, "Reviewer", json.dumps({"subagent": {"thread_spawn": {
                "parent_thread_id": ids[0]}}})),
            (ids[5], "Catalogue only", 0, 0, None, 0, None, None)]
    for tid, title, archived, pinned, section, position, nick, source in rows:
        db.execute("INSERT INTO threads(id, rollout_path, created_at, updated_at, source, cwd, title, archived, "
                   "is_pinned, thread_section_id, section_position, agent_nickname, model, git_branch, tokens_used) "
                   "VALUES (?, ?, 1780000000, 1780000100, ?, ?, ?, ?, ?, ?, ?, ?, 'gpt-test', 'main', 42)",
                   (tid, f"sessions/x/{tid}.jsonl", source or "exec", cwd if tid != ids[3] else str(root / "elsewhere"),
                    title, archived, pinned, section, position, nick))
    db.execute("INSERT INTO thread_spawn_edges VALUES (?, ?, 'open')", (ids[0], ids[4]))
    db.commit()
    db.close()
    return home


# -- Claude Code ------------------------------------------------------------------------------------

CLAUDE_IDS = ["7c000000-0000-4000-8000-00000000000%d" % i for i in range(1, 4)]


def claude_records(session: str, cwd: str) -> list[dict]:
    """A session with an edited prompt, a compaction boundary, tools, hidden parts and injected text."""
    def rec(uuid, parent, kind, content, **extra):
        message = {"role": kind, "content": content}
        if kind == "assistant":
            message.update(id=extra.pop("mid", f"m-{uuid}"), model="claude-test",
                           usage={"input_tokens": 3, "output_tokens": 5})
        return {"type": kind, "uuid": uuid, "parentUuid": parent, "sessionId": session, "cwd": cwd,
                "gitBranch": "main", "version": "2.1.87", "timestamp": "2026-06-01T10:00:%02d.000Z" % len(uuid),
                "isSidechain": False, "message": message, **extra}
    return [
        {"type": "custom-title", "customTitle": "Parser review", "sessionId": session},
        rec("u1", None, "user", "First draft FACT-CLAUDE-OLD"),
        rec("a1", "u1", "assistant", [{"type": "text", "text": "Reply to the first draft"}]),
        rec("u1b", None, "user", "Edited prompt FACT-CLAUDE-1 <system-reminder>SECRET-REMINDER</system-reminder>"),
        rec("meta", "u1b", "user", "<command-name>/clear</command-name>", isMeta=True),
        rec("a2", "meta", "assistant", [{"type": "thinking", "thinking": "SECRET-THINKING"}], mid="m2"),
        rec("a3", "a2", "assistant", [{"type": "text", "text": "Part one."}], mid="m2"),
        rec("a4", "a3", "assistant", [{"type": "text", "text": "Part two."}], mid="m2"),
        rec("a5", "a4", "assistant", [{"type": "tool_use", "id": "t1", "name": "Read", "input": {"path": "x"}}]),
        rec("r1", "a5", "user", [{"type": "tool_result", "tool_use_id": "t1", "content": "file body"}]),
        {"type": "system", "subtype": "compact_boundary", "uuid": "c1", "parentUuid": None,
         "logicalParentUuid": "r1", "sessionId": session},
        rec("u2", "c1", "user", "After compaction"),
        rec("s1", "u2", "user", "inline sidechain SECRET-SIDE", isSidechain=True),
        rec("a6", "u2", "assistant", [{"type": "text", "text": "Done."}]),
        {"type": "derived-from", "v": 1, "sessionId": session,
         "sessions": [{"type": "claude_code_session", "id": CLAUDE_IDS[1], "via": "fork", "started": "x"}]},
    ]


def claude_config(root: Path, project_dir: Path) -> Path:
    config_dir = root / "claude-config"
    folder = config_dir / "projects" / "C--hashed-dir-name"
    cwd = str(project_dir)
    write_jsonl(folder / f"{CLAUDE_IDS[0]}.jsonl", claude_records(CLAUDE_IDS[0], cwd),
                tail="{\"type\": \"user\", \"uuid\": \"partial")
    write_jsonl(folder / f"{CLAUDE_IDS[1]}.jsonl", [
        {"type": "user", "uuid": "x1", "parentUuid": None, "sessionId": CLAUDE_IDS[1], "cwd": cwd,
         "timestamp": "2026-05-31T10:00:00Z", "message": {"role": "user", "content": "Original FACT-CLAUDE-PARENT"}},
        "not json"])
    agents = folder / CLAUDE_IDS[0] / "subagents"
    write_jsonl(agents / "agent-abc123.jsonl", [
        {"type": "user", "uuid": "g1", "parentUuid": None, "isSidechain": True, "agentId": "abc123",
         "sessionId": CLAUDE_IDS[0], "cwd": cwd, "message": {"role": "user", "content": "Check FACT-AGENT"}},
        {"type": "assistant", "uuid": "g2", "parentUuid": "g1", "isSidechain": True, "sessionId": CLAUDE_IDS[0],
         "message": {"role": "assistant", "id": "gm", "content": [{"type": "text", "text": "Checked."}]}}])
    (agents / "agent-abc123.meta.json").write_text(json.dumps({"agentType": "reviewer", "description": "Review",
                                                               "toolUseId": "t1"}), encoding="utf-8")
    return config_dir
