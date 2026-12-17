"""Bring a source into the library: connect, preview, confirm, refresh, hide, disconnect (§3, §6).

Discovery and reading run in the caller's thread, outside any write transaction; each project and each
chat is then committed as its own unit through the single writer, so cancelling or failing keeps every
committed unit and the last published state usable. Nothing here writes to a source.

Retention in this version: `index` (default) keeps structure, source keys, locators, revisions and display
metadata and streams text from the source on demand; `snapshot` also materializes the visible messages and
attachment descriptors once, readable without the source. A refreshed mirror with version history follows.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import json
import threading
import time
from collections.abc import Iterator

from . import library_blobs, library_organize, library_projects, library_schema, library_versions
from .library_sources import Adapter, Cancelled, Discovery, SourceChat, check, fingerprint
from .library_store import Library, Priority, new_id, unpack_text

RETENTION = ("index", "snapshot", "mirror")
STORAGE = {"index": "index", "snapshot": "copy", "mirror": "mirror"}
MAX_FILE = 256 * 1024 * 1024


def _key(connection_id: str) -> str:
    return f"connection:{connection_id}"


def _now() -> float:
    return time.time()


# -- connections ---------------------------------------------------------------------------------

def connect(lib: Library, adapter: Adapter, label: str, *, retention: str = "index") -> str:
    """Create or reuse the connection for this connector and profile. Connecting reads nothing yet."""
    if adapter.connector not in library_schema.CONNECTORS:
        raise ValueError("unknown connector")
    if retention not in RETENTION:
        raise ValueError("unknown retention")

    def op(conn):
        row = conn.execute("SELECT id FROM connections WHERE connector = ? AND profile_ns = ?",
                           (adapter.connector, adapter.profile_ns)).fetchone()
        now = _now()
        if row:
            # Connecting again is the owner's new choice, including how new chats are kept.
            conn.execute("UPDATE connections SET state = 'connected', storage = ?, updated = ?, "
                         "revision = revision + 1 WHERE id = ?", (STORAGE[retention], now, row[0]))
            return row[0]
        cid = new_id()
        conn.execute("INSERT INTO connections(id, connector, profile_ns, label, state, storage, options, created, "
                     "updated) VALUES (?, ?, ?, ?, 'connected', ?, ?, ?, ?)",
                     (cid, adapter.connector, adapter.profile_ns, label[:200], STORAGE[retention],
                      json.dumps({"projects": [], "subscribe_all": False}), now, now))
        return cid
    return lib.write(op, priority=Priority.NORMAL)


def _connection(lib: Library, connection_id: str) -> dict:
    with lib.read() as conn:
        row = conn.execute("SELECT connector, profile_ns, state, storage, options FROM connections WHERE id = ?",
                           (connection_id,)).fetchone()
    if not row:
        raise KeyError("unknown connection")
    return {"connector": row[0], "profile_ns": row[1], "state": row[2],
            "retention": {v: k for k, v in STORAGE.items()}[row[3]], "options": json.loads(row[4])}


def disconnect(lib: Library, connection_id: str) -> None:
    """Stop future reads and refreshes. Catalogue entries, copies and local organization stay."""
    lib.write(lambda conn: conn.execute("UPDATE connections SET state = 'disconnected', updated = ?, "
                                        "revision = revision + 1 WHERE id = ?", (_now(), connection_id)),
              priority=Priority.HIGH, key=_key(connection_id))


def reconnect(lib: Library, connection_id: str, retention: str | None = None) -> None:
    """Resume reading a disconnected source; `retention` changes how chats added from now on are kept."""
    if retention is not None and retention not in RETENTION:
        raise ValueError("unknown retention")

    def op(conn):
        row = conn.execute("SELECT connector FROM connections WHERE id = ?", (connection_id,)).fetchone()
        if not row or row[0] == "archive":
            raise LookupError("unknown connection")
        conn.execute("UPDATE connections SET state = 'connected', storage = coalesce(?, storage), updated = ?, "
                     "revision = revision + 1 WHERE id = ?",
                     (STORAGE[retention] if retention else None, _now(), connection_id))
    lib.write(op, priority=Priority.HIGH, key=_key(connection_id))


# -- preview ---------------------------------------------------------------------------------------

@dataclass
class Plan:
    connection_id: str
    discovery: Discovery
    items: list[dict] = field(default_factory=list)   # one per chat: action and reason
    projects: list[dict] = field(default_factory=list)
    counts: dict = field(default_factory=dict)
    token: str = ""


def preview(lib: Library, connection_id: str, adapter: Adapter, cancel: threading.Event | None = None) -> Plan:
    """Discover after an owner action and compare with the catalogue. Changes nothing."""
    info = _connection(lib, connection_id)
    if (info["connector"], info["profile_ns"]) != (adapter.connector, adapter.profile_ns):
        raise ValueError("the adapter does not belong to this connection")
    if info["state"] == "disconnected":
        raise PermissionError("the connection is disconnected")
    found = adapter.discover(cancel)
    plan = Plan(connection_id, found)
    with lib.read() as conn:
        known = {(r[0], r[1], r[2]): (r[3], r[4]) for r in conn.execute(
            "SELECT kind, scope, native_id, source_revision, state FROM source_objects WHERE connection_id = ?",
            (connection_id,))}
        hidden = {(r[0], r[1], r[2]) for r in conn.execute(
            "SELECT kind, scope, native_id FROM suppressions WHERE connector = ? AND profile_ns = ?",
            (adapter.connector, adapter.profile_ns))}
    selected = set(info["options"].get("projects") or [])
    loose = sum(1 for c in found.chats if not c.project)
    if loose:  # chats without a source project are one selectable group; they land in Unassigned
        plan.projects.append({"native_id": "", "name": "", "known": True,
                              "selected": info["options"].get("subscribe_all") or "" in selected, "chats": loose})
    for project in found.projects:
        plan.projects.append({"native_id": project.native_id, "name": project.name,
                              "known": ("project", "", project.native_id) in known,
                              "selected": info["options"].get("subscribe_all") or project.native_id in selected,
                              "chats": sum(1 for c in found.chats if c.project == project.native_id)})
    seen = set()
    for chat in found.chats:
        key = ("chat", chat.scope, chat.native_id)
        seen.add(key)
        if key in hidden:
            action = "skipped"
        elif key not in known:
            action = "add"
        elif known[key][0] == chat.revision and known[key][1] != "missing":
            action = "unchanged"
        else:
            action = "update"
        plan.items.append({"native_id": chat.native_id, "scope": chat.scope, "project": chat.project,
                           "title": chat.title, "action": action, "availability": chat.availability})
    discovered = {p.native_id for p in found.projects}
    for (kind, scope, native), (_, state) in known.items():
        # Absence proves deletion only after a complete scan, and only inside projects that were scanned.
        if kind == "chat" and (kind, scope, native) not in seen and scope in discovered and state != "missing":
            plan.items.append({"native_id": native, "scope": scope, "project": scope, "title": "",
                               "action": "missing" if found.complete else "unverified", "availability": ""})
    counts: dict = {}
    for item in plan.items:
        counts[item["action"]] = counts.get(item["action"], 0) + 1
    counts["problems"] = len(found.problems)
    plan.counts = counts
    plan.token = fingerprint(connection_id, json.dumps(plan.items, sort_keys=True), json.dumps(plan.projects))
    return plan


# -- apply -----------------------------------------------------------------------------------------

def apply(lib: Library, plan: Plan, adapter: Adapter, projects: list[str] | str,
          cancel: threading.Event | None = None, progress=None) -> dict:
    """Commit the confirmed plan for the chosen projects (native IDs, or "all" to subscribe to future ones)."""
    info = _connection(lib, plan.connection_id)
    if info["state"] == "disconnected":
        raise PermissionError("the connection is disconnected")
    subscribe = projects == "all"
    offered = {p["native_id"] for p in plan.projects}
    chosen = offered if subscribe else set(projects)
    unknown = chosen - offered
    if unknown:
        raise ValueError("the selection is not part of this preview")
    cid, key = plan.connection_id, _key(plan.connection_id)
    job = new_id()
    lib.write(lambda conn: conn.execute(
        "INSERT INTO jobs(id, kind, state, resumable, payload, created, updated) VALUES (?, 'sync', 'running', 1, ?, ?, ?)",
        (job, json.dumps({"connection": cid}), _now(), _now())), priority=Priority.NORMAL, key=key)
    report = {"job": job, "added": 0, "updated": 0, "unchanged": 0, "skipped": 0, "missing": 0,
              "failed": [], "cancelled": False}
    actions = {(i["scope"], i["native_id"]): i["action"] for i in plan.items}
    try:
        options = dict(info["options"])
        options["projects"] = sorted(set(options.get("projects") or []) | chosen)
        options["subscribe_all"] = bool(options.get("subscribe_all") or subscribe)
        lib.write(lambda conn: conn.execute("UPDATE connections SET options = ?, updated = ? WHERE id = ?",
                                            (json.dumps(options), _now(), cid)), key=key)
        created: list[str] = []
        for project in plan.discovery.projects:
            if project.native_id in chosen:
                check(cancel)
                roots = library_projects.inspect_roots(project)  # file system, outside the write
                lib.write(lambda conn, p=project, r=roots: _upsert_project(conn, cid, info, p, r, created), key=key)
        if created:
            library_projects.suggest(lib, created)
        todo = [c for c in plan.discovery.chats if (c.project or "") in chosen]
        for position, chat in enumerate(todo):
            check(cancel)
            if progress:
                progress(position, len(todo), chat.title or chat.native_id, "items")
            action = actions.get((chat.scope, chat.native_id))
            if action in ("skipped", "unchanged"):
                report[action] += 1
                continue
            try:
                messages = None
                if chat.availability == "readable" and (
                        (action == "add" and info["retention"] != "index") or
                        (action == "update" and _retention(lib, cid, info, chat) == "mirror")):
                    # Read, digest and pack outside the write transaction, in bounded memory.
                    messages = library_versions.Prepared(adapter.read(chat, cancel), lib.spool())
                try:
                    lib.write(lambda conn, c=chat, m=messages: _upsert_chat(conn, cid, info, c, m), key=key)
                finally:
                    if messages is not None:
                        messages.close()
                report["added" if action == "add" else "updated"] += 1
            except Cancelled:
                raise
            except Exception as exc:  # one unreadable chat must not stop the others
                report["failed"].append({"native_id": chat.native_id, "reason": str(exc)})
        check(cancel)
        lib.write(lambda conn: (_link(conn, cid, info, plan.discovery, chosen),
                                library_organize.break_cycles(conn)), key=key)
        if plan.discovery.complete:
            missing = [(i["scope"], i["native_id"]) for i in plan.items
                       if i["action"] == "missing" and i["scope"] in chosen]
            lib.write(lambda conn: _mark_missing(conn, cid, missing), key=key)
            report["missing"] = len(missing)
        state = "partial" if report["failed"] or plan.discovery.problems else "completed"
    except Cancelled:
        report["cancelled"] = True
        state = "cancelled"
    lib.write(lambda conn: conn.execute("UPDATE jobs SET state = ?, progress = ?, updated = ? WHERE id = ?",
                                        (state, json.dumps(report), _now(), job)), key=key)
    report["state"] = state
    return report


def _local(conn, cid, info, kind, scope, native):
    row = conn.execute("SELECT local_id FROM source_objects WHERE connector = ? AND profile_ns = ? AND kind = ? "
                       "AND scope = ? AND native_id = ?",
                       (info["connector"], info["profile_ns"], kind, scope, native)).fetchone()
    return row[0] if row else None


def _record(conn, cid, info, kind, scope, native, local_kind, local_id, revision=None, location=None,
            state="present"):
    conn.execute(
        "INSERT INTO source_objects(id, connection_id, connector, profile_ns, kind, scope, native_id, local_kind, "
        "local_id, state, source_revision, location, seen) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) "
        "ON CONFLICT(connector, profile_ns, kind, scope, native_id) DO UPDATE SET state = excluded.state, "
        "source_revision = excluded.source_revision, location = excluded.location, seen = excluded.seen",
        (new_id(), cid, info["connector"], info["profile_ns"], kind, scope, native, local_kind, local_id, state,
         revision, location, _now()))


def _retention(lib: Library, cid, info, chat: SourceChat) -> str | None:
    with lib.read() as conn:
        local = _local(conn, cid, info, "chat", chat.scope, chat.native_id)
        row = conn.execute("SELECT retention FROM conversations WHERE id = ?", (local,)).fetchone() if local else None
    return row[0] if row else None


def _upsert_project(conn, cid, info, project, roots, created: list):
    recorded = _local(conn, cid, info, "project", "", project.native_id)
    local, new = library_projects.resolve(conn, info["connector"], info["profile_ns"], project, recorded, roots)
    if new:
        created.append(local)
    library_projects.store_roots(conn, local, roots)
    _record(conn, cid, info, "project", "", project.native_id, "project", local)
    if recorded and recorded != local:  # an owner mapping changed the logical project
        conn.execute("UPDATE source_objects SET local_id = ? WHERE connector = ? AND profile_ns = ? AND "
                     "kind = 'project' AND scope = '' AND native_id = ?",
                     (local, info["connector"], info["profile_ns"], project.native_id))
    return local


def _section(conn, cid, info, project_local, chat: SourceChat):
    parent = None
    for depth in range(1, len(chat.section) + 1):
        path = "/".join(chat.section[:depth])
        local = _local(conn, cid, info, "section", chat.project or "", path)
        if local is None:
            local = new_id()
            conn.execute("INSERT INTO folders(id, project_id, parent_id, name, origin) VALUES (?, ?, ?, ?, 'source')",
                         (local, project_local, parent, chat.section[depth - 1]))
            _record(conn, cid, info, "section", chat.project or "", path, "folder", local)
        parent = local
    return parent


def _upsert_chat(conn, cid, info, chat: SourceChat, messages):
    project_local = _local(conn, cid, info, "project", "", chat.project) if chat.project else None
    source_project = conn.execute(
        "SELECT id FROM source_objects WHERE connector = ? AND profile_ns = ? AND kind = 'project' AND scope = '' "
        "AND native_id = ?", (info["connector"], info["profile_ns"], chat.project)).fetchone() if chat.project else None
    source_project = source_project[0] if source_project else None
    local = _local(conn, cid, info, "chat", chat.scope, chat.native_id)
    details = json.dumps(chat.details)
    if local is None:
        local = new_id()
        retention = info["retention"] if messages is not None else "index"
        conn.execute("INSERT INTO conversations(id, origin, title, project_id, source_project, created, last_activity, "
                     "availability, retention, pinned, source_archived, details) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (local, info["connector"], chat.title, project_local, source_project, chat.created,
                      chat.last_activity,
                      chat.availability, retention, int(chat.pinned), int(chat.archived), details))
        if messages is not None:
            library_versions.start(conn, local, messages, info["connector"])
    else:
        retention = conn.execute("SELECT retention FROM conversations WHERE id = ?", (local,)).fetchone()[0]
        if messages is not None and retention == "mirror":
            # A mirror follows the source; the previous version moves to history, nothing is lost.
            library_versions.add_revision(conn, local, messages, info["connector"])
        # A retained copy is never demoted: availability describes the source, the copy stays readable.
        availability = chat.availability if retention == "index" else "readable"
        # The source title and archive state are refreshed; local names, projects and placements are not.
        conn.execute("UPDATE conversations SET title = ?, project_id = coalesce(project_id, ?), "
                     "source_project = coalesce(?, source_project), last_activity = ?, availability = ?, "
                     "source_archived = ?, details = ?, revision = revision + 1 WHERE id = ?",
                     (chat.title, project_local, source_project, chat.last_activity, availability,
                      int(chat.archived), details, local))
    folder = _section(conn, cid, info, project_local, chat)
    conn.execute("INSERT INTO placements(conversation_id, view, folder_id, position) VALUES (?, 'source', ?, ?) "
                 "ON CONFLICT(conversation_id, view) DO UPDATE SET folder_id = excluded.folder_id, "
                 "position = excluded.position", (local, folder, chat.position))
    _record(conn, cid, info, "chat", chat.scope, chat.native_id, "conversation", local, chat.revision,
            chat.location, "present" if chat.availability == "readable" else
            "partial" if chat.availability == "partial" else "metadata")
    return local


def _link(conn, cid, info, found: Discovery, chosen):
    """Record source relations; a parent outside the selection stays an explicit unresolved link."""
    for rel in found.relations:
        source = _local(conn, cid, info, "chat", rel.chat_scope, rel.chat)
        if source is None:
            continue
        target = _local(conn, cid, info, "chat", rel.target_scope, rel.target)
        library = rel.evidence.get("library_conversation")
        if target is None and isinstance(library, str):
            # A Tablerond chat continued from the library names the library conversation itself.
            row = conn.execute("SELECT id FROM conversations WHERE id = ?", (library,)).fetchone()
            target = row[0] if row else None
        anchor = None
        if target and rel.anchor is not None:
            row = conn.execute("SELECT id FROM messages WHERE conversation_id = ? AND native_id = ?",
                               (target, rel.anchor)).fetchone()
            anchor = row[0] if row else None
        evidence = json.dumps({**rel.evidence, "target": rel.target, "target_scope": rel.target_scope,
                               "anchor": rel.anchor})
        status = "resolved" if target else "unresolved"
        if isinstance(library, str):  # one chat may quote several library conversations
            row = conn.execute("SELECT id, status FROM relations WHERE source_id = ? AND kind = ? AND origin = 'source' "
                               "AND json_extract(evidence, '$.target') = ?", (source, rel.kind, rel.target)).fetchone()
        else:
            row = conn.execute("SELECT id, status FROM relations WHERE source_id = ? AND kind = ? AND "
                               "origin = 'source'", (source, rel.kind)).fetchone()
        if row:
            # Reattach a missing parent only by exact identity; a manual (owner) link is a separate row.
            conn.execute("UPDATE relations SET target_id = ?, status = ?, anchor_message = ?, evidence = ? "
                         "WHERE id = ?", (target, status, anchor, evidence, row[0]))
        else:
            conn.execute("INSERT INTO relations(id, source_id, target_id, kind, origin, status, anchor_message, "
                         "evidence, created) VALUES (?, ?, ?, ?, 'source', ?, ?, ?, ?)",
                         (new_id(), source, target, rel.kind, status, anchor, evidence, _now()))


def _mark_missing(conn, cid, missing):
    for scope, native in missing:
        row = conn.execute("SELECT local_id FROM source_objects WHERE connection_id = ? AND kind = 'chat' AND "
                           "scope = ? AND native_id = ?", (cid, scope, native)).fetchone()
        if not row:
            continue
        conn.execute("UPDATE source_objects SET state = 'missing' WHERE connection_id = ? AND kind = 'chat' AND "
                     "scope = ? AND native_id = ?", (cid, scope, native))
        # The origin is missing; a retained copy stays readable and is never erased by a source deletion.
        conn.execute("UPDATE conversations SET availability = 'unavailable', revision = revision + 1 "
                     "WHERE id = ? AND retention = 'index'", (row[0],))


def refresh(lib: Library, connection_id: str, adapter: Adapter, cancel: threading.Event | None = None,
            progress=None) -> dict:
    """Preview and apply with the stored selection. New projects join only under subscribe-all."""
    plan = preview(lib, connection_id, adapter, cancel)
    options = _connection(lib, connection_id)["options"]
    chosen = "all" if options.get("subscribe_all") else [
        p["native_id"] for p in plan.projects if p["native_id"] in set(options.get("projects") or [])]
    return apply(lib, plan, adapter, chosen, cancel, progress)


# -- owner actions -----------------------------------------------------------------------------------

def hide(lib: Library, conversation_id: str) -> None:
    """Move to Trash locally and suppress the source key so a refresh will not bring it back."""
    def op(conn):
        rows = conn.execute("SELECT connector, profile_ns, kind, scope, native_id FROM source_objects "
                            "WHERE local_kind = 'conversation' AND local_id = ?", (conversation_id,)).fetchall()
        for row in rows:
            conn.execute("INSERT OR IGNORE INTO suppressions(connector, profile_ns, kind, scope, native_id, created) "
                         "VALUES (?, ?, ?, ?, ?, ?)", (*row, _now()))
        changed = conn.execute("UPDATE conversations SET trashed = ?, revision = revision + 1 WHERE id = ?",
                               (_now(), conversation_id)).rowcount
        if not changed:
            raise KeyError("unknown conversation")
    lib.write(op, priority=Priority.HIGH, key=f"conversation:{conversation_id}")


def timeline(lib: Library, conversation_id: str, adapters: dict[str, Adapter],
             cancel: threading.Event | None = None) -> list[dict]:
    """Messages of one conversation: from the retained copy, or read from a connected source."""
    return list(stream(lib, conversation_id, adapters, cancel))


STREAM_PAGE = 256


def stream(lib: Library, conversation_id: str, adapters: dict[str, Adapter],
           cancel: threading.Event | None = None) -> Iterator[dict]:
    """The same messages one at a time, for work that must not hold a whole transcript in memory (indexing).
    A copy is read in pages by sequence, each in its own short read, so the caller may read and write the
    library in between; a revision arriving meanwhile is caught by the caller's revision check."""
    with lib.read() as conn:
        row = conn.execute("SELECT retention FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
    if not row:
        raise KeyError("unknown conversation")
    if row[0] != "index":
        after = -1
        while True:
            check(cancel)
            with lib.read() as conn:
                rows = conn.execute("SELECT native_id, seq, author, role, kind, t, text, state, superseded_by "
                                    "FROM messages WHERE conversation_id = ? AND seq > ? ORDER BY seq LIMIT ?",
                                    (conversation_id, after, STREAM_PAGE)).fetchall()
            for r in rows:
                yield {"id": r[0], "seq": r[1], "author": r[2], "role": r[3], "kind": r[4], "t": r[5],
                       "text": unpack_text(r[6]), "state": r[7], "superseded": bool(r[8]), "origin": "copy"}
            if len(rows) < STREAM_PAGE:
                return
            after = rows[-1][1]
    adapter, chat, _ = _source(lib, conversation_id, adapters)
    for m in adapter.read(chat, cancel):
        yield {"id": m.native_id, "seq": m.seq, "author": m.author, "role": m.role, "kind": m.kind, "t": m.t,
               "text": m.text, "state": m.state, "superseded": m.superseded, "origin": "source"}


def copy_page(lib: Library, conversation_id: str, offset: int, limit: int,
              focus: str | None = None) -> tuple[list[dict], int, int] | None:
    """One page of a retained copy, straight from the catalogue: a 350 MiB transcript opens without being
    read whole. `focus` (a message ID) opens the page holding it with some context before it. None for a
    chat read from its source, which is streamed instead."""
    with lib.read() as conn:
        row = conn.execute("SELECT retention FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        if not row:
            raise KeyError("unknown conversation")
        if row[0] == "index":
            return None
        total = conn.execute("SELECT count(*) FROM messages WHERE conversation_id = ?", (conversation_id,)).fetchone()[0]
        if focus:
            at = conn.execute("SELECT seq FROM messages WHERE conversation_id = ? AND native_id = ?",
                              (conversation_id, focus)).fetchone()
            if at:
                offset = max(0, conn.execute("SELECT count(*) FROM messages WHERE conversation_id = ? AND seq < ?",
                                             (conversation_id, at[0])).fetchone()[0] - 20)
        offset = max(0, min(offset, max(0, total - 1)))
        rows = conn.execute("SELECT native_id, seq, author, role, kind, t, text, state, superseded_by FROM messages "
                            "WHERE conversation_id = ? ORDER BY seq LIMIT ? OFFSET ?",
                            (conversation_id, limit, offset)).fetchall()
    return ([{"id": r[0], "seq": r[1], "author": r[2], "role": r[3], "kind": r[4], "t": r[5], "text": unpack_text(r[6]),
              "state": r[7], "superseded": bool(r[8]), "origin": "copy"} for r in rows], total, offset)


def _source(lib: Library, conversation_id: str, adapters: dict[str, Adapter]) -> tuple[Adapter, SourceChat, str]:
    with lib.read() as conn:
        source = conn.execute(
            "SELECT s.connection_id, s.scope, s.native_id, s.location, s.state, c.state, c.connector FROM "
            "source_objects s JOIN connections c ON c.id = s.connection_id WHERE s.local_kind = 'conversation' AND "
            "s.local_id = ? AND s.kind = 'chat'", (conversation_id,)).fetchone()
    if not source or source[5] != "connected":
        raise PermissionError("the source is disconnected; connect it again or keep a copy")
    if source[4] == "missing":
        raise LookupError("the source no longer has this conversation")
    adapter = adapters.get(source[0])
    if adapter is None:
        raise LookupError("no reader for this connection")
    return adapter, SourceChat(source[2], None, "", scope=source[1], location=source[3] or ""), source[6]


def _source_read(lib, conversation_id, adapters, cancel=None):
    """The source timeline, prepared for storage in bounded memory; the caller closes it."""
    adapter, chat, connector = _source(lib, conversation_id, adapters)
    return connector, library_versions.Prepared(adapter.read(chat, cancel), lib.spool())


# -- retained copies ---------------------------------------------------------------------------------

def keep_copy(lib: Library, conversation_id: str, adapters: dict[str, Adapter], mode: str = "snapshot",
              cancel: threading.Event | None = None) -> dict:
    """Promote an indexed chat to a copy (same identity), switch snapshot and mirror, or refresh a mirror now.
    A copy is never demoted here."""
    if mode not in ("snapshot", "mirror"):
        raise ValueError("unknown retention")
    with lib.read() as conn:
        row = conn.execute("SELECT retention FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
    if not row:
        raise KeyError("unknown conversation")
    messages, connector = None, None
    if row[0] == "index" or mode == "mirror":
        try:
            connector, messages = _source_read(lib, conversation_id, adapters, cancel)
        except (PermissionError, LookupError):
            if row[0] == "index":
                raise  # nothing to keep without a readable source
            messages = None  # a mirror whose source is gone keeps its retained versions

    def op(conn):
        revision = None
        if messages is not None:
            if row[0] == "index":
                library_versions.start(conn, conversation_id, messages, connector)
            else:
                revision = library_versions.add_revision(conn, conversation_id, messages, connector)
        conn.execute("UPDATE conversations SET retention = ?, availability = 'readable', revision = revision + 1 "
                     "WHERE id = ?", (mode, conversation_id))
        return revision
    try:
        revision = lib.write(op, priority=Priority.HIGH, key=f"conversation:{conversation_id}")
    finally:
        if messages is not None:
            messages.close()
    return {"retention": mode, "new_revision": revision}


def drop_copy(lib: Library, conversation_id: str, digest: str) -> None:
    """Explicit owner action: go back to an index entry. Bound to the reviewed copy digest, and refused
    while the source cannot be read, so no history is lost by surprise."""
    with lib.read() as conn:
        number, current = library_versions.current(conn, conversation_id)
        state = conn.execute("SELECT s.state, c.state FROM source_objects s JOIN connections c ON c.id = "
                             "s.connection_id WHERE s.local_kind = 'conversation' AND s.local_id = ? AND "
                             "s.kind = 'chat'", (conversation_id,)).fetchone()
    if not number or digest != current:
        raise ValueError("the copy changed after review")
    if not state or state != ("present", "connected"):
        raise PermissionError("the source is not readable; dropping the copy would lose its history")

    def op(conn):
        for (blob,) in conn.execute("SELECT blob FROM attachments WHERE conversation_id = ? AND blob IS NOT NULL",
                                    (conversation_id,)).fetchall():
            library_blobs.release(conn, blob)
        conn.execute("DELETE FROM attachments WHERE conversation_id = ?", (conversation_id,))
        conn.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
        conn.execute("DELETE FROM message_history WHERE conversation_id = ?", (conversation_id,))
        conn.execute("DELETE FROM copy_revisions WHERE conversation_id = ?", (conversation_id,))
        conn.execute("UPDATE conversations SET retention = 'index', revision = revision + 1 WHERE id = ?",
                     (conversation_id,))
    lib.write(op, priority=Priority.HIGH, key=f"conversation:{conversation_id}")


def copy_files(lib: Library, conversation_id: str, adapters: dict[str, Adapter], names: list[str] | None = None,
               limit: int = MAX_FILE) -> dict:
    """Copy explicitly included files of a retained conversation into the content-addressed store. Only
    files the connector resolves inside an authorized location are read; a mention in text grants nothing."""
    adapter, chat, _ = _source(lib, conversation_id, adapters)
    opener = getattr(adapter, "open_attachment", None)
    with lib.read() as conn:
        rows = conn.execute("SELECT id, name, source, digest FROM attachments WHERE conversation_id = ? AND blob IS "
                            "NULL AND source IS NOT NULL AND status IN ('local', 'excluded')",
                            (conversation_id,)).fetchall()
    report = {"copied": [], "failed": []}
    for aid, name, source, expected in rows:
        if names is not None and name not in names:
            continue
        try:
            if opener is None:
                raise LookupError("this connector does not provide files")
            digest, size = library_blobs.put_file(lib, opener(chat, source), expected=expected, limit=limit)
        except (LookupError, OSError, ValueError) as exc:
            report["failed"].append({"name": name, "reason": str(exc)})
            continue
        lib.write(lambda conn, a=aid, d=digest, z=size: conn.execute(
            "UPDATE attachments SET blob = ?, digest = ?, size = ?, status = 'local' WHERE id = ?", (d, d, z, a)),
            priority=Priority.NORMAL, key=f"conversation:{conversation_id}")
        report["copied"].append({"name": name, "digest": digest, "bytes": size})
    return report
