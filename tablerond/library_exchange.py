"""One exchange model for export, handoff and the portable archive (docs/CHAT_EXCHANGE.md §9, §10).

`freeze` turns an export scope (messages, chats, a branch, a folder, a project, a source, search results or
the whole library) into a fixed, counted selection with a digest that the confirmation rechecks. `collect`
resolves it into a bundle: projects, folders, conversations with their materialized messages, relations,
attachments and optional knowledge, plus every gap with its reason. Presets and per-export text
replacements change the bundle only, never the library or a source. Nothing here promises anonymization.
"""
from __future__ import annotations

import hashlib
import json
import threading

from . import library_search, library_sync
from .library_store import Library

PRESETS = ("private", "sharing", "handoff")
LINEAGE = ("fork_of", "agent_of", "continued_from", "derived_from")


def _digest(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def _subtree(conn, folder: str) -> list[str]:
    return [r[0] for r in conn.execute(
        "WITH RECURSIVE t(id) AS (SELECT ? UNION SELECT f.id FROM local_folders f JOIN t ON f.parent = t.id "
        "WHERE f.trashed IS NULL) SELECT id FROM t", (folder,))]


def _walk(conn, start: set[str], up: bool) -> set[str]:
    """Lineage ancestors (up) or descendants (down), iteratively with a visited set."""
    found, queue = set(), list(start)
    column, other = ("source_id", "target_id") if up else ("target_id", "source_id")
    while queue:
        current = queue.pop()
        for (nxt,) in conn.execute(f"SELECT {other} FROM relations WHERE {column} = ? AND status = 'resolved' AND "
                                   f"kind IN ('fork_of', 'agent_of', 'continued_from', 'derived_from') AND "
                                   f"{other} IS NOT NULL", (current,)):
            if nxt not in found and nxt not in start:
                found.add(nxt)
                queue.append(nxt)
    return found


def freeze(lib: Library, scope: dict, *, archived: bool = False, agents: bool = True, ancestors: bool = False,
           descendants: bool = False) -> dict:
    """Fix the set of conversations (and message ranges) an export covers, with counts and a digest.
    `scope["search"]` with `selected` freezes chosen results; without it, every match at review time."""
    chosen: list[str] = []
    ranges = {k: list(v) for k, v in (scope.get("messages") or {}).items()}
    with lib.read() as conn:
        def add(rows):
            for (cid,) in rows:
                if cid not in chosen:
                    chosen.append(cid)
        add((c,) for c in scope.get("conversations") or [])
        add((c,) for c in ranges)
        for folder in scope.get("folders") or []:
            tree = _subtree(conn, folder)
            add(conn.execute("SELECT id FROM local_chats WHERE folder IN (%s)" % ",".join("?" * len(tree)), tree))
        for project in scope.get("projects") or []:
            add(conn.execute("SELECT id FROM conversations WHERE project_id = ? ORDER BY created, id", (project,)))
        for connection in scope.get("connections") or []:
            add(conn.execute("SELECT local_id FROM source_objects WHERE connection_id = ? AND kind = 'chat' AND "
                             "local_kind = 'conversation' ORDER BY seen", (connection,)))
        if scope.get("library"):
            add(conn.execute("SELECT id FROM conversations ORDER BY created, id"))
    if scope.get("search"):
        query = scope["search"]
        if query.get("selected") is not None:
            add_ids = list(query["selected"])
        else:
            found = library_search.search(lib, query["query"], mode=query.get("mode", "exact"),
                                          filters=query.get("filters"), limit=library_search.MAX_RESULTS)
            add_ids = [r["conversation"] for r in found["results"]]
        for cid in add_ids:
            if cid not in chosen:
                chosen.append(cid)
    with lib.read() as conn:
        base = set(chosen)
        extra_up = _walk(conn, base, up=True) if ancestors else set()
        extra_down = _walk(conn, base, up=False) if descendants else set()
        if agents:  # sub-agent timelines of selected chats travel with them unless switched off
            extra_down |= {r[0] for c in base for r in conn.execute(
                "SELECT source_id FROM relations WHERE target_id = ? AND kind = 'agent_of' AND status = 'resolved'", (c,))}
        for cid in sorted(extra_up) + sorted(extra_down):
            if cid not in chosen:
                chosen.append(cid)
        rows = {r[0]: r for r in conn.execute(
            "SELECT id, archived, source_archived, trashed, EXISTS (SELECT 1 FROM relations WHERE source_id = id AND "
            "kind = 'agent_of') FROM conversations WHERE id IN (%s)" % ",".join("?" * len(chosen)), chosen)} \
            if chosen else {}
    final, skipped = [], []
    for cid in chosen:
        row = rows.get(cid)
        if row is None:
            skipped.append({"conversation": cid, "reason": "not in the library"})
        elif row[3]:
            skipped.append({"conversation": cid, "reason": "in Trash"})
        elif (row[1] or row[2]) and not archived:
            skipped.append({"conversation": cid, "reason": "archived"})
        elif row[4] and not agents:
            skipped.append({"conversation": cid, "reason": "sub-agent excluded"})
        else:
            final.append(cid)
    counts = {"conversations": len(final), "ancestors": len(extra_up & set(final)),
              "descendants": len(extra_down & set(final)), "skipped": len(skipped),
              "ranges": len([c for c in ranges if c in final])}
    frozen = {"conversations": final, "ranges": {k: v for k, v in ranges.items() if k in final},
              "skipped": skipped, "counts": counts,
              "options": {"archived": archived, "agents": agents, "ancestors": ancestors, "descendants": descendants}}
    frozen["digest"] = _digest({k: frozen[k] for k in ("conversations", "ranges", "options")})
    return frozen


def recheck(frozen: dict) -> bool:
    """True when the frozen selection is unchanged since review."""
    return frozen.get("digest") == _digest({k: frozen[k] for k in ("conversations", "ranges", "options")})


def collect(lib: Library, frozen: dict, adapters: dict, *, preset: str = "private", files: bool = False,
            knowledge: bool = False, replacements: list[dict] = (), missing: str = "partial",
            cancel: threading.Event | None = None) -> dict:
    """Materialize the frozen selection. `missing` is `partial` (keep going and list the gaps) or `exclude`
    (drop a conversation whose content cannot be read)."""
    if preset not in PRESETS:
        raise ValueError("unknown preset")
    if not recheck(frozen):
        raise ValueError("the selection changed after review")
    bundle = {"projects": {}, "folders": {}, "chats": [], "relations": [], "attachments": [], "knowledge": None,
              "gaps": [], "skipped": list(frozen["skipped"]), "preset": preset, "files": files}
    ids = set(frozen["conversations"])
    with lib.read() as conn:
        meta = {r[0]: r for r in conn.execute(
            "SELECT c.id, c.origin, coalesce(c.local_title, c.title), c.title, c.created, c.last_activity, "
            "c.availability, c.archived, c.source_archived, c.pinned, c.project_id, lc.folder, lc.position, c.details, "
            "c.retention, (SELECT so.native_id FROM source_objects so WHERE so.local_kind = 'conversation' AND "
            "so.local_id = c.id AND so.connector = 'archive') FROM conversations c JOIN local_chats lc ON lc.id = c.id "
            "WHERE c.id IN (%s)" % ",".join("?" * len(ids)), list(ids))} if ids else {}
        folder_rows = {}
        for cid in frozen["conversations"]:
            row = meta.get(cid)
            if not row:
                continue
            if row[10] and row[10] not in bundle["projects"]:
                p = conn.execute("SELECT id, coalesce(local_name, name) FROM projects WHERE id = ?", (row[10],)).fetchone()
                roots = [r[0] for r in conn.execute("SELECT display_path FROM roots WHERE project_id = ? ORDER BY position",
                                                    (row[10],))]
                bundle["projects"][row[10]] = {"id": row[10], "name": p[1], "roots": roots}
            folder = row[11]
            while folder and folder not in folder_rows:
                f = conn.execute("SELECT id, project, parent, name, position FROM local_folders WHERE id = ?",
                                 (folder,)).fetchone()
                folder_rows[folder] = {"id": f[0], "project": f[1], "parent": f[2], "name": f[3], "order": f[4]}
                folder = f[2]
        bundle["folders"] = folder_rows
        for r in conn.execute("SELECT source_id, target_id, kind, origin, status, anchor_message, evidence FROM "
                              "relations WHERE source_id IN (%s) AND status != 'rejected'" % ",".join("?" * len(ids)),
                              list(ids)) if ids else []:
            evidence = json.loads(r[6] or "{}")
            bundle["relations"].append({"source": r[0], "target": r[1] if r[1] in ids else None, "kind": r[2],
                                        "origin": r[3], "anchor": r[5], "evidence": evidence if preset == "private" else {},
                                        "unresolved": r[1] not in ids})
    for cid in frozen["conversations"]:
        row = meta.get(cid)
        if row is None:
            continue
        try:
            messages = library_sync.timeline(lib, cid, adapters, cancel)
            complete = True
        except (LookupError, PermissionError, OSError, ValueError) as exc:
            if missing == "exclude":
                bundle["skipped"].append({"conversation": cid, "reason": f"content unavailable: {exc}"})
                continue
            messages, complete = [], False
            bundle["gaps"].append({"conversation": cid, "title": row[2], "reason": str(exc)})
        span = frozen["ranges"].get(cid)
        if span:
            messages = [m for m in messages if span[0] <= m["seq"] <= span[1]]
        details = json.loads(row[13] or "{}")
        chat = {"id": cid, "portable": row[15] or cid, "origin": row[1], "title": row[2], "original_title": row[3],
                "created": row[4], "last_activity": row[5], "availability": row[6], "archived": bool(row[7]),
                "source_archived": bool(row[8]), "pinned": bool(row[9]), "project": row[10], "folder": row[11],
                "order": row[12], "details": details, "messages": messages, "complete": complete and not span,
                "range": span}
        bundle["chats"].append(chat)
    if files or preset == "private":
        with lib.read() as conn:
            for chat in bundle["chats"]:
                for a in conn.execute("SELECT a.id, a.message_id, m.native_id, a.name, a.media, a.size, a.source, "
                                      "a.digest, a.status, a.blob FROM attachments a LEFT JOIN messages m ON "
                                      "m.id = a.message_id WHERE a.conversation_id = ?", (chat["id"],)):
                    bundle["attachments"].append({"id": a[0], "chat": chat["id"], "message": a[2], "name": a[3],
                                                  "media": a[4], "size": a[5], "source": a[6], "digest": a[7],
                                                  "status": a[8], "blob": a[9] if files else None})
    if knowledge:
        bundle["knowledge"] = _knowledge(lib, bundle)
    _apply_preset(bundle)
    _replace(bundle, list(replacements))
    return bundle


def _knowledge(lib: Library, bundle: dict) -> dict:
    """Confirmed nodes and edges within the selection's scope; proposals stay out unless asked for."""
    projects = list(bundle["projects"])
    chats = [c["id"] for c in bundle["chats"]]
    with lib.read() as conn:
        refs = conn.execute("SELECT id FROM nodes WHERE (kind = 'conversation' AND ref IN (%s)) OR (kind = 'project' "
                            "AND ref IN (%s)) OR (scope IN (%s) AND origin != 'system')" % (
                                ",".join("?" * len(chats)) or "''", ",".join("?" * len(projects)) or "''",
                                ",".join("?" * len(projects)) or "''"), chats + projects + projects).fetchall()
        keep = {r[0] for r in refs}
        nodes = [{"id": r[0], "kind": r[1], "ref": r[2] if r[1] in ("conversation", "project") else None,
                  "scope": r[3], "title": r[4], "state": r[5], "origin": r[6]} for r in conn.execute(
            "SELECT id, kind, ref, scope, title, state, origin FROM nodes WHERE id IN (%s)" % ",".join("?" * len(keep)),
            list(keep))] if keep else []
        edges = [{"id": r[0], "source": r[1], "target": r[2], "type": r[3], "origin": r[4], "anchor": r[5],
                  "rationale": r[6]} for r in conn.execute(
            "SELECT id, source, target, type, origin, anchor, rationale FROM edges WHERE status = 'active' AND "
            "origin != 'suggested'")] if keep else []
        edges = [e for e in edges if e["source"] in keep and e["target"] in keep]
        evidence = [{"edge": r[0], "node": r[1], "conversation": r[2] if r[2] in chats else None, "message": r[3],
                     "range": [r[4], r[5]], "quote": r[6], "stance": r[7]} for r in conn.execute(
            "SELECT edge_id, node_id, conversation_id, message, start, end, quote, stance FROM evidence")
            if (r[0] in {e["id"] for e in edges}) or r[1] in keep]
        history = [{"object": r[0], "revision": r[1], "state": json.loads(r[2]).get("state"), "reason": r[3]}
                   for r in conn.execute("SELECT object, revision, snapshot, reason FROM graph_history WHERE kind = 'node'")
                   if r[0] in keep]
    return {"nodes": nodes, "edges": edges, "evidence": evidence, "history": history}


def _apply_preset(bundle: dict) -> None:
    """Sharing and handoff keep visible user/assistant text with minimal labels; tool details, raw
    diagnostics, absolute paths, metadata, attachments and usage are off."""
    if bundle["preset"] == "private":
        return
    for chat in bundle["chats"]:
        chat["details"] = {}
        chat["messages"] = [{**m, "author": "User" if m["role"] == "user" else "Assistant", "usage": None}
                            for m in chat["messages"] if m["role"] in ("user", "assistant") and m["kind"] == "message"
                            and not m.get("superseded")]
    for project in bundle["projects"].values():
        project["roots"] = []
    if not bundle["files"]:
        bundle["attachments"] = []
    for relation in bundle["relations"]:
        relation["evidence"] = {}


def _replace(bundle: dict, replacements: list[dict]) -> None:
    """Per-export text replacement in titles and message text (the source is unchanged)."""
    pairs = [(r["find"], r.get("replace", "")) for r in replacements if r.get("find")]
    if not pairs:
        return

    def apply(text):
        for find, replace in pairs:
            text = text.replace(find, replace)
        return text
    for chat in bundle["chats"]:
        chat["title"] = apply(chat["title"])
        chat["original_title"] = apply(chat["original_title"])
        chat["messages"] = [{**m, "text": apply(m["text"] or "")} for m in chat["messages"]]
    for project in bundle["projects"].values():
        project["name"] = apply(project["name"])
    for folder in bundle["folders"].values():
        folder["name"] = apply(folder["name"])
    bundle["replacements"] = len(pairs)
