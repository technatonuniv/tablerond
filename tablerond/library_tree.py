"""Reading the library tree: By project, By source, the special lists and Details (docs/CHAT_EXCHANGE.md §2).

Both views use the same conversation IDs (`chat:<id>`), so a selection survives a view change; `locate`
gives the path of nodes to expand. Children are read one page at a time and every walk is iterative, so
nesting depth has no limit. A conversation with a structural parent is listed under that parent unless the
owner placed it somewhere else; its other relations stay references. Direct counts are the conversations
directly in a node; total counts include its whole subtree.
"""
from __future__ import annotations

import json

from .library_store import Library

VIEWS = ("project", "source")
LISTS = ("recent", "pinned", "archived", "unassigned", "attention", "trash")
PAGE = 200
MAX_PAGE = 1000


def _visible(alias: str, archived: bool) -> str:
    return f"{alias}.trashed IS NULL" + ("" if archived else f" AND {alias}.archived = 0")


def _chat_rows(conn, ids: list[str], view: str) -> list[dict]:
    if not ids:
        return []
    marks = ",".join("?" * len(ids))
    structural = "structural_local" if view == "project" else "structural_source"
    title = "coalesce(c.local_title, c.title)" if view == "project" else "c.title"
    rows = conn.execute(
        f"SELECT c.id, {title}, c.origin, c.last_activity, c.availability, c.pinned, c.archived, c.source_archived, "
        f"c.trashed, s.kind, s.parent, "
        f"(SELECT count(*) FROM {structural} k JOIN conversations kc ON kc.id = k.chat WHERE k.parent = c.id "
        f"AND kc.trashed IS NULL), "
        f"(SELECT count(*) FROM relations r WHERE (r.source_id = c.id OR r.target_id = c.id) AND r.status != 'rejected'), "
        f"(SELECT count(*) FROM relations r WHERE r.source_id = c.id AND r.status = 'unresolved') "
        f"FROM conversations c LEFT JOIN {structural} s ON s.chat = c.id WHERE c.id IN ({marks})", ids).fetchall()
    by_id = {r[0]: r for r in rows}
    out = []
    for cid in ids:
        r = by_id.get(cid)
        if r:
            out.append({"node": f"chat:{r[0]}", "kind": "chat", "id": r[0], "title": r[1], "origin": r[2],
                        "last_activity": r[3], "availability": r[4], "pinned": bool(r[5]), "archived": bool(r[6]),
                        "source_archived": bool(r[7]), "trashed": r[8], "relation": r[9], "parent": r[10],
                        "children": r[11], "references": max(0, r[12] - (1 if r[9] else 0)),
                        "unresolved": r[13]})
    return out


def _page(offset: int, limit: int) -> tuple[int, int]:
    return max(0, int(offset)), max(1, min(int(limit), MAX_PAGE))


# -- By project ------------------------------------------------------------------------------------------

# A conversation that is listed under its structural parent in By project (placed by hand: it is not).
NESTED_LOCAL = ("EXISTS (SELECT 1 FROM structural_local k JOIN conversations p ON p.id = k.parent "
                "WHERE k.chat = lc.id AND p.trashed IS NULL AND p.project_id IS lc.project) AND NOT lc.placed")


def _project_total(conn, project: str | None, archived: bool) -> int:
    return conn.execute(f"SELECT count(*) FROM local_chats lc JOIN conversations c ON c.id = lc.id "
                        f"WHERE lc.project IS ? AND {_visible('c', archived)}", (project,)).fetchone()[0]


def _folder_total(conn, folder: str, archived: bool) -> int:
    return conn.execute(
        f"WITH RECURSIVE tree(id) AS (SELECT ? UNION SELECT f.id FROM local_folders f JOIN tree ON f.parent = tree.id "
        f"WHERE f.trashed IS NULL) SELECT count(*) FROM local_chats lc JOIN conversations c ON c.id = lc.id "
        f"WHERE lc.folder IN (SELECT id FROM tree) AND {_visible('c', archived)}", (folder,)).fetchone()[0]


def _folder_rows(conn, where: str, args: tuple, archived: bool, view: str) -> list[dict]:
    name = "name" if view == "project" else "source_name"
    rows = conn.execute(f"SELECT id, {name}, source_name, origin, pinned, archived FROM local_folders "
                        f"WHERE {where} AND trashed IS NULL{'' if archived else ' AND archived = 0'} "
                        f"ORDER BY pinned DESC, position, {name}, id", args).fetchall()
    out = []
    for r in rows:
        direct = conn.execute(f"SELECT count(*) FROM local_chats lc JOIN conversations c ON c.id = lc.id WHERE "
                              f"lc.folder = ? AND {_visible('c', archived)}", (r[0],)).fetchone()[0]
        out.append({"node": f"folder:{r[0]}", "kind": "folder", "id": r[0], "title": r[1], "source_name": r[2],
                    "origin": r[3], "pinned": bool(r[4]), "archived": bool(r[5]), "direct": direct,
                    "total": _folder_total(conn, r[0], archived)})
    return out


def _local_chats(conn, where: str, args: tuple, archived: bool, offset: int, limit: int) -> tuple[list[str], int]:
    base = (f"FROM local_chats lc JOIN conversations c ON c.id = lc.id WHERE {where} AND {_visible('c', archived)} "
            f"AND NOT ({NESTED_LOCAL})")
    total = conn.execute(f"SELECT count(*) {base}", args).fetchone()[0]
    ids = [r[0] for r in conn.execute(f"SELECT c.id {base} ORDER BY c.pinned DESC, lc.placed DESC, lc.position, "
                                      f"c.last_activity DESC, c.id LIMIT ? OFFSET ?", (*args, limit, offset))]
    return ids, total


def _combine(conn, folders: list[dict], chat_query, offset: int, limit: int, view: str) -> dict:
    """Folders first, then conversations, paged over the concatenation."""
    head = folders[offset:offset + limit]
    rest = limit - len(head)
    chat_offset = max(0, offset - len(folders))
    ids, chat_total = chat_query(chat_offset, rest) if rest > 0 else chat_query(0, 1)
    rows = head + (_chat_rows(conn, ids, view) if rest > 0 else [])
    return {"rows": rows, "total": len(folders) + chat_total, "offset": offset}


def _projects(conn, archived: bool) -> list[dict]:
    rows = conn.execute(f"SELECT id, coalesce(local_name, name), name, pinned, archived FROM projects "
                        f"{'' if archived else 'WHERE archived = 0'} ORDER BY pinned DESC, "
                        f"coalesce(local_name, name) COLLATE NOCASE, id").fetchall()
    out = []
    for r in rows:
        direct = conn.execute(f"SELECT count(*) FROM local_chats lc JOIN conversations c ON c.id = lc.id WHERE "
                              f"lc.project = ? AND lc.folder IS NULL AND {_visible('c', archived)}", (r[0],)).fetchone()[0]
        roots = conn.execute("SELECT count(*), sum(online = 0) FROM roots WHERE project_id = ?", (r[0],)).fetchone()
        out.append({"node": f"project:{r[0]}", "kind": "project", "id": r[0], "title": r[1], "source_name": r[2],
                    "pinned": bool(r[3]), "archived": bool(r[4]), "direct": direct,
                    "total": _project_total(conn, r[0], archived), "roots": roots[0], "offline": roots[1] or 0})
    return out


# -- By source --------------------------------------------------------------------------------------------

NESTED_SOURCE = ("EXISTS (SELECT 1 FROM structural_source k JOIN conversations p ON p.id = k.parent "
                 "WHERE k.chat = c.id AND p.trashed IS NULL)")


def _source_chats(conn, where: str, args: tuple, archived: bool, offset: int, limit: int) -> tuple[list[str], int]:
    base = (f"FROM conversations c JOIN source_objects so ON so.local_kind = 'conversation' AND so.local_id = c.id "
            f"AND so.kind = 'chat' LEFT JOIN placements sp ON sp.conversation_id = c.id AND sp.view = 'source' "
            f"WHERE {where} AND {_visible('c', archived)} AND NOT ({NESTED_SOURCE})")
    total = conn.execute(f"SELECT count(*) {base}", args).fetchone()[0]
    ids = [r[0] for r in conn.execute(f"SELECT c.id {base} ORDER BY sp.position, c.last_activity DESC, c.id "
                                      f"LIMIT ? OFFSET ?", (*args, limit, offset))]
    return ids, total


def _connections(conn, archived: bool) -> list[dict]:
    out = []
    for r in conn.execute("SELECT id, connector, label, state, updated FROM connections ORDER BY label, id").fetchall():
        total = conn.execute(f"SELECT count(DISTINCT c.id) FROM conversations c JOIN source_objects so ON "
                             f"so.local_kind = 'conversation' AND so.local_id = c.id WHERE so.connection_id = ? AND "
                             f"{_visible('c', archived)}", (r[0],)).fetchone()[0]
        out.append({"node": f"connection:{r[0]}", "kind": "connection", "id": r[0], "connector": r[1],
                    "title": r[2], "state": r[3], "updated": r[4], "direct": 0, "total": total})
    return out


def _source_projects(conn, connection: str, archived: bool) -> list[dict]:
    out = []
    for r in conn.execute("SELECT so.id, so.native_id, p.name FROM source_objects so LEFT JOIN projects p ON "
                          "p.id = so.local_id WHERE so.connection_id = ? AND so.kind = 'project' ORDER BY p.name, "
                          "so.native_id", (connection,)).fetchall():
        total = conn.execute(f"SELECT count(*) FROM conversations c WHERE c.source_project = ? AND "
                             f"{_visible('c', archived)}", (r[0],)).fetchone()[0]
        out.append({"node": f"sproject:{r[0]}", "kind": "source_project", "id": r[0], "native_id": r[1],
                    "title": r[2] or r[1], "direct": 0, "total": total})
    return out


def _sections(conn, connection: str, scope: str | None, parent: str | None, archived: bool) -> list[dict]:
    if parent is None:
        rows = conn.execute("SELECT f.id FROM folders f JOIN source_objects so ON so.local_kind = 'folder' AND "
                            "so.local_id = f.id WHERE so.connection_id = ? AND so.scope = ? AND f.parent_id IS NULL",
                            (connection, scope or "")).fetchall()
    else:
        rows = conn.execute("SELECT id FROM folders WHERE parent_id = ? AND origin = 'source'", (parent,)).fetchall()
    ids = [r[0] for r in rows]
    if not ids:
        return []
    return _folder_rows(conn, "id IN (%s)" % ",".join("?" * len(ids)), tuple(ids), archived, "source")


# -- public API ---------------------------------------------------------------------------------------------

def roots(lib: Library, view: str = "project", *, archived: bool = False) -> list[dict]:
    """Top level of a view, plus the counts of the special lists."""
    if view not in VIEWS:
        raise ValueError("unknown view")
    with lib.read() as conn:
        top = _projects(conn, archived) if view == "project" else _connections(conn, archived)
        if view == "project":
            unassigned = conn.execute(f"SELECT count(*) FROM conversations c WHERE c.project_id IS NULL AND "
                                      f"{_visible('c', archived)}").fetchone()[0]
            top.append({"node": "unassigned", "kind": "list", "id": "unassigned", "title": "Unassigned",
                        "direct": unassigned, "total": unassigned})
        return top


def counts(lib: Library) -> dict:
    with lib.read() as conn:
        return {name: _list_query(conn, name, 0, 1)[1] for name in LISTS} | {
            "suggestions": conn.execute("SELECT count(*) FROM project_suggestions WHERE status = 'pending'").fetchone()[0]}


ATTENTION = ("(c.availability IN ('unavailable', 'partial') OR EXISTS (SELECT 1 FROM relations r WHERE "
             "r.source_id = c.id AND r.status = 'unresolved') OR EXISTS (SELECT 1 FROM source_objects so WHERE "
             "so.local_kind = 'conversation' AND so.local_id = c.id AND so.state = 'missing'))")


def _list_query(conn, name: str, offset: int, limit: int) -> tuple[list[str], int]:
    where, order = {
        "recent": ("c.trashed IS NULL AND c.archived = 0", "c.last_activity DESC"),
        "pinned": ("c.trashed IS NULL AND c.pinned = 1", "c.last_activity DESC"),
        "archived": ("c.trashed IS NULL AND (c.archived = 1 OR c.source_archived = 1)", "c.last_activity DESC"),
        "unassigned": ("c.trashed IS NULL AND c.project_id IS NULL", "c.last_activity DESC"),
        "attention": (f"c.trashed IS NULL AND {ATTENTION}", "c.last_activity DESC"),
        "trash": ("c.trashed IS NOT NULL", "c.trashed DESC"),
    }[name]
    total = conn.execute(f"SELECT count(*) FROM conversations c WHERE {where}").fetchone()[0]
    ids = [r[0] for r in conn.execute(f"SELECT c.id FROM conversations c WHERE {where} ORDER BY {order}, c.id "
                                      f"LIMIT ? OFFSET ?", (limit, offset))]
    return ids, total


def special(lib: Library, name: str, offset: int = 0, limit: int = PAGE, project: str | None = None) -> dict:
    """Recent, Pinned, Archived, Unassigned, Needs attention or Trash; Archived can be filtered by project."""
    if name not in LISTS:
        raise ValueError("unknown list")
    offset, limit = _page(offset, limit)
    with lib.read() as conn:
        if project and name == "archived":
            where = "c.trashed IS NULL AND (c.archived = 1 OR c.source_archived = 1) AND c.project_id = ?"
            total = conn.execute(f"SELECT count(*) FROM conversations c WHERE {where}", (project,)).fetchone()[0]
            ids = [r[0] for r in conn.execute(f"SELECT c.id FROM conversations c WHERE {where} ORDER BY "
                                              f"c.last_activity DESC, c.id LIMIT ? OFFSET ?", (project, limit, offset))]
        else:
            ids, total = _list_query(conn, name, offset, limit)
        rows = _chat_rows(conn, ids, "project")
        if name == "trash" and offset == 0:
            folders = conn.execute("SELECT id, name, trashed FROM local_folders WHERE trashed IS NOT NULL AND "
                                   "(parent IS NULL OR parent NOT IN (SELECT id FROM folders WHERE trashed IS NOT NULL))"
                                   ).fetchall()
            rows = [{"node": f"folder:{f[0]}", "kind": "folder", "id": f[0], "title": f[1], "trashed": f[2]}
                    for f in folders] + rows
        return {"rows": rows, "total": total, "offset": offset}


def children(lib: Library, view: str, node: str, offset: int = 0, limit: int = PAGE, *,
             archived: bool = False) -> dict:
    """One page of a node's children in a view."""
    if view not in VIEWS:
        raise ValueError("unknown view")
    offset, limit = _page(offset, limit)
    kind, _, ident = node.partition(":")
    with lib.read() as conn:
        if kind == "chat":
            structural = "structural_local" if view == "project" else "structural_source"
            extra = " AND NOT lc.placed" if view == "project" else ""
            base = (f"FROM {structural} k JOIN conversations c ON c.id = k.chat LEFT JOIN local_chats lc ON "
                    f"lc.id = c.id WHERE k.parent = ? AND {_visible('c', archived)}{extra}")
            total = conn.execute(f"SELECT count(*) {base}", (ident,)).fetchone()[0]
            ids = [r[0] for r in conn.execute(f"SELECT c.id {base} ORDER BY c.created, c.id LIMIT ? OFFSET ?",
                                              (ident, limit, offset))]
            return {"rows": _chat_rows(conn, ids, view), "total": total, "offset": offset}
        if view == "project":
            if kind == "project":
                folders = _folder_rows(conn, "project = ? AND parent IS NULL", (ident,), archived, view)
                query = lambda o, n: _local_chats(conn, "lc.project = ? AND lc.folder IS NULL", (ident,), archived, o, n)
            elif kind == "folder":
                folders = _folder_rows(conn, "parent = ?", (ident,), archived, view)
                query = lambda o, n: _local_chats(conn, "lc.folder = ?", (ident,), archived, o, n)
            elif node == "unassigned":
                folders = _folder_rows(conn, "project IS NULL AND parent IS NULL", (), archived, view)
                query = lambda o, n: _local_chats(conn, "lc.project IS NULL AND lc.folder IS NULL", (), archived, o, n)
            else:
                raise ValueError("unknown node")
            return _combine(conn, folders, query, offset, limit, view)
        if kind == "connection":
            folders = _source_projects(conn, ident, archived)
            query = lambda o, n: _source_chats(conn, "so.connection_id = ? AND c.source_project IS NULL",
                                               (ident,), archived, o, n)
        elif kind == "sproject":
            row = conn.execute("SELECT connection_id, native_id FROM source_objects WHERE id = ?", (ident,)).fetchone()
            if not row:
                raise KeyError("unknown source project")
            folders = _sections(conn, row[0], row[1], None, archived)
            query = lambda o, n: _source_chats(conn, "c.source_project = ? AND sp.folder_id IS NULL", (ident,),
                                               archived, o, n)
        elif kind == "folder":
            folders = _sections(conn, "", None, ident, archived)
            query = lambda o, n: _source_chats(conn, "sp.folder_id = ?", (ident,), archived, o, n)
        else:
            raise ValueError("unknown node")
        return _combine(conn, folders, query, offset, limit, view)


def locate(lib: Library, view: str, conversation_id: str) -> list[str]:
    """Nodes from the top of a view down to the conversation, to expand after a view change."""
    with lib.read() as conn:
        path = [f"chat:{conversation_id}"]
        current, seen = conversation_id, {conversation_id}
        structural = "structural_local" if view == "project" else "structural_source"
        while True:  # structural parents, iteratively
            if view == "project":
                placed = conn.execute("SELECT placed FROM local_chats WHERE id = ?", (current,)).fetchone()
                if placed and placed[0]:
                    break
            row = conn.execute(f"SELECT k.parent FROM {structural} k JOIN conversations p ON p.id = k.parent "
                               f"WHERE k.chat = ? AND p.trashed IS NULL", (current,)).fetchone()
            if not row or row[0] in seen:
                break
            current = row[0]
            seen.add(current)
            path.append(f"chat:{current}")
        if view == "project":
            row = conn.execute("SELECT project, folder FROM local_chats WHERE id = ?", (current,)).fetchone()
            if not row:
                raise KeyError("unknown conversation")
            folder, folders = row[1], set()
            while folder and folder not in folders:
                folders.add(folder)
                path.append(f"folder:{folder}")
                folder = conn.execute("SELECT parent FROM local_folders WHERE id = ?", (folder,)).fetchone()[0]
            path.append(f"project:{row[0]}" if row[0] else "unassigned")
        else:
            row = conn.execute("SELECT so.connection_id, c.source_project, sp.folder_id FROM conversations c "
                               "JOIN source_objects so ON so.local_kind = 'conversation' AND so.local_id = c.id "
                               "LEFT JOIN placements sp ON sp.conversation_id = c.id AND sp.view = 'source' "
                               "WHERE c.id = ?", (current,)).fetchone()
            if not row:
                raise KeyError("unknown conversation")
            folder, folders = row[2], set()
            while folder and folder not in folders:
                folders.add(folder)
                path.append(f"folder:{folder}")
                folder = conn.execute("SELECT parent_id FROM folders WHERE id = ?", (folder,)).fetchone()[0]
            if row[1]:
                path.append(f"sproject:{row[1]}")
            path.append(f"connection:{row[0]}")
        return list(reversed(path))


def details(lib: Library, conversation_id: str) -> dict:
    """Everything the Details pane shows: project and roots, original name and place, source facts,
    observed usage, omissions, relations and the last successful refresh."""
    with lib.read() as conn:
        c = conn.execute("SELECT id, origin, title, local_title, project_id, created, last_activity, availability, "
                         "retention, pinned, archived, source_archived, trashed, details, source_project "
                         "FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        if not c:
            raise KeyError("unknown conversation")
        facts = json.loads(c[13] or "{}")
        project = conn.execute("SELECT id, coalesce(local_name, name), name FROM projects WHERE id = ?",
                               (c[4],)).fetchone() if c[4] else None
        roots = [{"path": r[0], "online": bool(r[1])} for r in conn.execute(
            "SELECT display_path, online FROM roots WHERE project_id = ? ORDER BY position", (c[4],))] if c[4] else []
        source = conn.execute(
            "SELECT so.connector, so.scope, so.native_id, so.state, so.source_revision, so.seen, cn.label, cn.state, "
            "cn.id FROM source_objects so JOIN connections cn ON cn.id = so.connection_id WHERE so.local_kind = "
            "'conversation' AND so.local_id = ? AND so.kind = 'chat'", (conversation_id,)).fetchone()
        original_project = conn.execute("SELECT so.native_id, p.name FROM source_objects so LEFT JOIN projects p "
                                        "ON p.id = so.local_id WHERE so.id = ?", (c[14],)).fetchone() if c[14] else None
        section, folder = [], conn.execute("SELECT folder_id FROM placements WHERE conversation_id = ? AND "
                                           "view = 'source'", (conversation_id,)).fetchone()
        folder, seen = (folder[0] if folder else None), set()
        while folder and folder not in seen:
            seen.add(folder)
            row = conn.execute("SELECT name, parent_id FROM folders WHERE id = ?", (folder,)).fetchone()
            section.append(row[0])
            folder = row[1]
        refreshed = conn.execute("SELECT max(updated) FROM jobs WHERE kind = 'sync' AND state = 'completed' AND "
                                 "json_extract(payload, '$.connection') = ?", (source[8],)).fetchone()[0] \
            if source else None
        relations = [{"kind": r[0], "origin": r[1], "status": r[2], "direction": r[3], "other": r[4],
                      "other_title": r[5], "evidence": json.loads(r[6] or "{}")} for r in conn.execute(
            "SELECT r.kind, r.origin, r.status, 'parent', r.target_id, coalesce(t.local_title, t.title), r.evidence "
            "FROM relations r LEFT JOIN conversations t ON t.id = r.target_id WHERE r.source_id = ? "
            "UNION ALL SELECT r.kind, r.origin, r.status, 'child', r.source_id, coalesce(s.local_title, s.title), "
            "r.evidence FROM relations r JOIN conversations s ON s.id = r.source_id WHERE r.target_id = ?",
            (conversation_id, conversation_id))]
        usage = conn.execute("SELECT usage FROM messages WHERE conversation_id = ? AND usage IS NOT NULL",
                             (conversation_id,)).fetchall()
        observed: dict = {}
        for (raw,) in usage:
            for key, value in json.loads(raw).items():
                if isinstance(value, (int, float)) and not isinstance(value, bool):
                    observed[key] = observed.get(key, 0) + value
        return {
            "id": c[0], "origin": c[1], "title": c[3] or c[2], "original_title": c[2], "created": c[5],
            "last_activity": c[6], "availability": c[7], "retention": c[8], "pinned": bool(c[9]),
            "archived": bool(c[10]), "source_archived": bool(c[11]), "trashed": c[12],
            "project": {"id": project[0], "name": project[1], "original_name": project[2]} if project else None,
            "roots": roots,
            "source": {"connector": source[0], "scope": source[1], "native_id": source[2], "state": source[3],
                       "revision": source[4], "seen": source[5], "connection": source[6],
                       "connection_state": source[7]} if source else None,
            "original_project": {"native_id": original_project[0], "name": original_project[1]}
            if original_project else None,
            "original_section": list(reversed(section)),
            "branch": facts.get("branch"), "model": facts.get("model"),
            "source_version": facts.get("cli_version") or facts.get("version"),
            "usage": observed or None,
            "omissions": {k: facts[k] for k in ("gaps", "problem", "inline_sidechain") if facts.get(k)},
            "last_refresh": refreshed, "relations": relations, "facts": facts,
        }
