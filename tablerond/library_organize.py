"""Local organization of the library: folders, moves, names, pins, archive, trash, undo (docs/CHAT_EXCHANGE.md §2).

Everything here changes the By project layout only. The source layout (source folders, source placements,
original titles) stays as discovered, so Reset to source layout is always possible and a refresh never
overwrites a manual choice. No operation renames, moves or deletes an external conversation; emptying the
Trash removes catalogue entries and suppresses their source keys so a refresh does not bring them back.

Every action records the rows it changes in `undo_log` within its own transaction, so undo restores exactly
the organization columns it touched and leaves later source updates (titles, availability) alone.
"""
from __future__ import annotations

import json
import time

from .library_store import Library, Priority, new_id

KINDS = ("conversation", "folder", "project")
FLAGS = ("pinned", "archived")
STRUCTURAL = ("agent_of", "fork_of", "continued_from", "derived_from")
# Columns an organization action may change; a full row is kept only for rows an action creates or deletes.
ORG_COLUMNS = {
    "conversations": ("local_title", "project_id", "pinned", "archived", "trashed"),
    "projects": ("local_name", "pinned", "archived"),
    "folders": ("local_name", "moved", "local_parent_id", "local_project_id", "position", "pinned", "archived",
                "trashed", "parent_id", "project_id"),
    "roots": ("project_id", "display_path", "canonical", "volume", "file_id", "position", "online"),
    "source_objects": ("local_id",),
    "relations": ("status", "target_id", "evidence"),
}
KEYS = {"placements": ("conversation_id", "view"), "project_mappings": ("connector", "profile_ns", "native_id"),
        "suppressions": ("connector", "profile_ns", "kind", "scope", "native_id")}
KEY = "organize"


def _now() -> float:
    return time.time()


class Journal:
    """Rows as they were before an action. `keep` must run before the row is changed."""

    def __init__(self, conn, label: str):
        self.conn = conn
        self.label = label
        self.rows: list[dict] = []
        self._seen: set[tuple] = set()

    def keep(self, table: str, key: dict, *, full: bool = False) -> None:
        ident = (table, tuple(sorted(key.items())))
        if ident in self._seen:
            return
        self._seen.add(ident)
        where = " AND ".join(f"{k} = ?" for k in key)
        cursor = self.conn.execute(f"SELECT * FROM {table} WHERE {where}", tuple(key.values()))
        row = cursor.fetchone()
        if row is not None:
            names = [d[0] for d in cursor.description]
            data = dict(zip(names, row))
            if not full and table in ORG_COLUMNS:
                data = {k: data[k] for k in ORG_COLUMNS[table]}
            row = data
        self.rows.append({"table": table, "key": key, "row": row, "full": full or table not in ORG_COLUMNS})

    def keep_many(self, table: str, column: str, values, *, full: bool = False) -> None:
        for value in values:
            self.keep(table, {column: value}, full=full)

    def commit(self) -> int | None:
        if not self.rows:
            return None
        return self.conn.execute("INSERT INTO undo_log(label, rows, created) VALUES (?, ?, ?)",
                                 (self.label, json.dumps(self.rows), _now())).lastrowid


def _restore(conn, rows: list[dict]) -> None:
    # Foreign keys are checked at commit, so restoring order inside the transaction does not matter.
    conn.execute("PRAGMA defer_foreign_keys = ON")
    for entry in rows:
        table, key, row = entry["table"], entry["key"], entry["row"]
        where = " AND ".join(f"{k} = ?" for k in key)
        if row is None:
            continue
        exists = conn.execute(f"SELECT 1 FROM {table} WHERE {where}", tuple(key.values())).fetchone()
        if exists:
            columns = [c for c in row if c not in key]
            if columns:
                conn.execute(f"UPDATE {table} SET {', '.join(f'{c} = ?' for c in columns)} WHERE {where}",
                             (*[row[c] for c in columns], *key.values()))
        elif entry["full"]:
            conn.execute(f"INSERT INTO {table}({', '.join(row)}) VALUES ({', '.join('?' for _ in row)})",
                         tuple(row.values()))
    for entry in reversed(rows):
        if entry["row"] is None:  # created by the action
            where = " AND ".join(f"{k} = ?" for k in entry["key"])
            conn.execute(f"DELETE FROM {entry['table']} WHERE {where}", tuple(entry["key"].values()))


def journaled(lib: Library, label: str, fn):
    """Run `fn(conn, journal)` as one high-priority write and record its undo entry."""
    def op(conn):
        journal = Journal(conn, label)
        result = fn(conn, journal)
        journal.commit()
        return result
    return lib.write(op, priority=Priority.HIGH, key=KEY)


def undo(lib: Library, entry: int | None = None) -> dict | None:
    """Undo the latest (or the given) organization action that is not undone yet."""
    def op(conn):
        row = conn.execute("SELECT id, label, rows FROM undo_log WHERE state = 'done' AND (? IS NULL OR id = ?) "
                           "ORDER BY id DESC LIMIT 1", (entry, entry)).fetchone()
        if not row:
            return None
        _restore(conn, json.loads(row[2]))
        conn.execute("UPDATE undo_log SET state = 'undone' WHERE id = ?", (row[0],))
        return {"id": row[0], "label": row[1]}
    return lib.write(op, priority=Priority.HIGH, key=KEY)


def history(lib: Library, limit: int = 50) -> list[dict]:
    with lib.read() as conn:
        return [{"id": r[0], "label": r[1], "created": r[2], "state": r[3]} for r in conn.execute(
            "SELECT id, label, created, state FROM undo_log ORDER BY id DESC LIMIT ?", (limit,))]


# -- the local layout ----------------------------------------------------------------------------------

def folder_place(conn, folder_id: str) -> tuple[str | None, str | None]:
    """(project, parent) of a folder in the By project layout."""
    row = conn.execute("SELECT project, parent FROM local_folders WHERE id = ?", (folder_id,)).fetchone()
    if not row:
        raise KeyError("unknown folder")
    return row[0], row[1]


def subtree(conn, folder_id: str) -> list[str]:
    """The folder and all its descendants in the By project layout, iteratively (no depth limit)."""
    found, queue = [folder_id], [folder_id]
    seen = {folder_id}
    while queue:
        current = queue.pop()
        for (child,) in conn.execute("SELECT id FROM local_folders WHERE parent = ?", (current,)):
            if child not in seen:
                seen.add(child)
                found.append(child)
                queue.append(child)
    return found


def _check_target(conn, project_id, folder_id):
    if project_id is not None and not conn.execute("SELECT 1 FROM projects WHERE id = ?", (project_id,)).fetchone():
        raise KeyError("unknown project")
    if folder_id is not None:
        project, _ = folder_place(conn, folder_id)
        if project != project_id:
            raise ValueError("the folder belongs to another project")


def _place_chat(conn, journal, chat_id, project_id, folder_id, position):
    journal.keep("conversations", {"id": chat_id})
    journal.keep("placements", {"conversation_id": chat_id, "view": "local"}, full=True)
    if not conn.execute("UPDATE conversations SET project_id = ?, revision = revision + 1 WHERE id = ?",
                        (project_id, chat_id)).rowcount:
        raise KeyError("unknown conversation")
    conn.execute("INSERT INTO placements(conversation_id, view, folder_id, position) VALUES (?, 'local', ?, ?) "
                 "ON CONFLICT(conversation_id, view) DO UPDATE SET folder_id = excluded.folder_id, "
                 "position = excluded.position", (chat_id, folder_id, position))


def _place_folder(conn, journal, folder, project_id, parent_id, position):
    tree = subtree(conn, folder)
    marks = ",".join("?" * len(tree))
    # Read the layout before changing it: an unmoved chat follows its folder only within one project.
    chats = conn.execute(f"SELECT id, folder, position FROM local_chats WHERE folder IN ({marks})", tree).fetchall()
    inner = {f: folder_place(conn, f)[1] for f in tree[1:]}
    journal.keep("folders", {"id": folder})
    if not conn.execute("UPDATE folders SET moved = 1, local_parent_id = ?, local_project_id = ?, position = ?, "
                        "revision = revision + 1 WHERE id = ?", (parent_id, project_id, position, folder)).rowcount:
        raise KeyError("unknown folder")
    for child, parent in inner.items():  # folders inside keep their place relative to it
        journal.keep("folders", {"id": child})
        conn.execute("UPDATE folders SET moved = 1, local_parent_id = ?, local_project_id = ? WHERE id = ?",
                     (parent, project_id, child))
    for chat, place, order in chats:
        _place_chat(conn, journal, chat, project_id, place, order)


def create_folder(lib: Library, name: str, project_id: str | None = None, parent_id: str | None = None) -> str:
    name = _clean(name)

    def fn(conn, journal):
        _check_target(conn, project_id, parent_id)
        folder = new_id()
        position = conn.execute("SELECT coalesce(max(position) + 1, 0) FROM local_folders WHERE project IS ? AND "
                                "parent IS ?", (project_id, parent_id)).fetchone()[0]
        conn.execute("INSERT INTO folders(id, project_id, parent_id, name, position, origin) "
                     "VALUES (?, ?, ?, ?, ?, 'local')", (folder, project_id, parent_id, name, position))
        journal.keep("folders", {"id": folder})
        journal.rows[-1]["row"] = None  # created by this action: undo removes it
        return folder
    return journaled(lib, f"Create folder {name}", fn)


def _clean(name: str) -> str:
    name = " ".join(str(name).split())
    if not name or len(name) > 200:
        raise ValueError("a name needs 1 to 200 characters")
    return name


def rename(lib: Library, kind: str, object_id: str, name: str | None) -> None:
    """Local name; an empty name returns to the original source name (shown in Details either way)."""
    if kind not in KINDS:
        raise ValueError("unknown kind")
    value = _clean(name) if name and name.strip() else None
    table, column = {"conversation": ("conversations", "local_title"), "folder": ("folders", "local_name"),
                     "project": ("projects", "local_name")}[kind]

    def fn(conn, journal):
        journal.keep(table, {"id": object_id})
        if not conn.execute(f"UPDATE {table} SET {column} = ?, revision = revision + 1 WHERE id = ?",
                            (value, object_id)).rowcount:
            raise KeyError(f"unknown {kind}")
    journaled(lib, f"Rename {kind}", fn)


def move(lib: Library, items: list[tuple[str, str]], project_id: str | None, folder_id: str | None = None,
         index: int | None = None) -> None:
    """Move conversations and folders to a project (None: Unassigned) and optional folder, at `index`
    among that folder's items (end by default). A native chat changes placement only."""
    def fn(conn, journal):
        _check_target(conn, project_id, folder_id)
        chats = [i for k, i in items if k == "conversation"]
        folders = [i for k, i in items if k == "folder"]
        if len(chats) + len(folders) != len(items):
            raise ValueError("only conversations and folders can be moved")
        for folder in folders:
            if folder_id is not None and folder_id in subtree(conn, folder):
                raise ValueError("a folder cannot move into itself")
        siblings = [r[0] for r in conn.execute(
            "SELECT id FROM local_chats WHERE project IS ? AND folder IS ? ORDER BY position, id",
            (project_id, folder_id)) if r[0] not in chats]
        at = len(siblings) if index is None else max(0, min(index, len(siblings)))
        order = siblings[:at] + chats + siblings[at:]
        for position, chat in enumerate(order):
            if chat in chats:
                _place_chat(conn, journal, chat, project_id, folder_id, position)
            else:
                journal.keep("placements", {"conversation_id": chat, "view": "local"}, full=True)
                current = conn.execute("SELECT position FROM local_chats WHERE id = ?", (chat,)).fetchone()[0]
                if current != position:
                    _place_chat(conn, journal, chat, project_id, folder_id, position)
        folder_siblings = [r[0] for r in conn.execute(
            "SELECT id FROM local_folders WHERE project IS ? AND parent IS ? ORDER BY position, id",
            (project_id, folder_id)) if r[0] not in folders]
        at = len(folder_siblings) if index is None else max(0, min(index, len(folder_siblings)))
        for position, folder in enumerate(folder_siblings[:at] + folders + folder_siblings[at:]):
            if folder in folders:
                _place_folder(conn, journal, folder, project_id, folder_id, position)
            else:
                journal.keep("folders", {"id": folder})
                conn.execute("UPDATE folders SET position = ? WHERE id = ?", (position, folder))
    journaled(lib, f"Move {len(items)} item(s)", fn)


def set_flag(lib: Library, kind: str, ids: list[str], flag: str, value: bool) -> None:
    """Pin or archive locally. A source's own archive state is kept separately and never changed here."""
    if kind not in KINDS or flag not in FLAGS:
        raise ValueError("unknown kind or flag")
    table = {"conversation": "conversations", "folder": "folders", "project": "projects"}[kind]

    def fn(conn, journal):
        for object_id in ids:
            journal.keep(table, {"id": object_id})
            if not conn.execute(f"UPDATE {table} SET {flag} = ?, revision = revision + 1 WHERE id = ?",
                                (int(bool(value)), object_id)).rowcount:
                raise KeyError(f"unknown {kind}")
    journaled(lib, f"{'Set' if value else 'Clear'} {flag}", fn)


def trash(lib: Library, conversations: list[str] = (), folders: list[str] = ()) -> None:
    """Move to Trash; a folder takes its whole subtree and the conversations placed in it."""
    def fn(conn, journal):
        moment = _now()
        chats = list(conversations)
        for folder in folders:
            tree = subtree(conn, folder)
            for inner in tree:
                journal.keep("folders", {"id": inner})
                conn.execute("UPDATE folders SET trashed = coalesce(trashed, ?) WHERE id = ?", (moment, inner))
            chats += [r[0] for r in conn.execute("SELECT id FROM local_chats WHERE folder IN (%s)" % ",".join(
                "?" * len(tree)), tree)]
        for chat in chats:
            journal.keep("conversations", {"id": chat})
            if not conn.execute("UPDATE conversations SET trashed = coalesce(trashed, ?), revision = revision + 1 "
                                "WHERE id = ?", (moment, chat)).rowcount:
                raise KeyError("unknown conversation")
    journaled(lib, "Move to Trash", fn)


def restore(lib: Library, conversations: list[str] = (), folders: list[str] = ()) -> None:
    def fn(conn, journal):
        for folder in folders:
            for inner in subtree(conn, folder):
                journal.keep("folders", {"id": inner})
                conn.execute("UPDATE folders SET trashed = NULL WHERE id = ?", (inner,))
            # A folder restored inside a trashed parent comes back at the top of its project.
            project, parent = folder_place(conn, folder)
            if parent and conn.execute("SELECT trashed FROM folders WHERE id = ?", (parent,)).fetchone()[0]:
                conn.execute("UPDATE folders SET moved = 1, local_parent_id = NULL, local_project_id = ? "
                             "WHERE id = ?", (project, folder))
            for (chat,) in conn.execute("SELECT id FROM local_chats WHERE folder IN (%s)" % ",".join(
                    "?" * len(subtree(conn, folder))), subtree(conn, folder)).fetchall():
                journal.keep("conversations", {"id": chat})
                conn.execute("UPDATE conversations SET trashed = NULL WHERE id = ?", (chat,))
        for chat in conversations:
            journal.keep("conversations", {"id": chat})
            conn.execute("UPDATE conversations SET trashed = NULL, revision = revision + 1 WHERE id = ?", (chat,))
    journaled(lib, "Restore from Trash", fn)


def remove_folder(lib: Library, folder_id: str, mode: str) -> None:
    """`lift`: children move up to the folder's parent and the empty folder goes to Trash.
    `trash`: the folder and its subtree go to Trash. A missing parent never removes children."""
    if mode == "trash":
        trash(lib, folders=[folder_id])
        return
    if mode != "lift":
        raise ValueError("choose lift or trash")

    def fn(conn, journal):
        project, parent = folder_place(conn, folder_id)
        for (child,) in conn.execute("SELECT id FROM local_folders WHERE parent = ?", (folder_id,)).fetchall():
            journal.keep("folders", {"id": child})
            conn.execute("UPDATE folders SET moved = 1, local_parent_id = ?, local_project_id = ? WHERE id = ?",
                         (parent, project, child))
        for chat, position in conn.execute("SELECT id, position FROM local_chats WHERE folder = ?",
                                           (folder_id,)).fetchall():
            _place_chat(conn, journal, chat, project, parent, position)
        journal.keep("folders", {"id": folder_id})
        conn.execute("UPDATE folders SET trashed = ? WHERE id = ?", (_now(), folder_id))
    journaled(lib, "Remove folder", fn)


def reset_layout(lib: Library, project_id: str | None = None) -> int:
    """Reset to source layout for one project (or everything): local names, moves and placements go;
    logical projects return to the source project resolution. Pins, archive and Trash stay."""
    def fn(conn, journal):
        chats = [r[0] for r in conn.execute(
            "SELECT id FROM conversations WHERE ? IS NULL OR project_id = ? OR id IN "
            "(SELECT c.id FROM conversations c JOIN source_objects s ON s.id = c.source_project WHERE s.local_id = ?)",
            (project_id, project_id, project_id))]
        for chat in chats:
            journal.keep("conversations", {"id": chat})
            journal.keep("placements", {"conversation_id": chat, "view": "local"}, full=True)
        conn.executemany("DELETE FROM placements WHERE conversation_id = ? AND view = 'local'", [(c,) for c in chats])
        conn.executemany(
            "UPDATE conversations SET local_title = NULL, project_id = coalesce((SELECT local_id FROM source_objects "
            "WHERE id = conversations.source_project), project_id), revision = revision + 1 WHERE id = ?",
            [(c,) for c in chats])
        folders = [r[0] for r in conn.execute(
            "SELECT id FROM folders WHERE ? IS NULL OR project_id = ? OR local_project_id = ?",
            (project_id, project_id, project_id))]
        for folder in folders:
            journal.keep("folders", {"id": folder})
        conn.executemany("UPDATE folders SET local_name = NULL, moved = 0, local_parent_id = NULL, "
                         "local_project_id = NULL WHERE id = ?", [(f,) for f in folders])
        for (project,) in conn.execute("SELECT id FROM projects WHERE ? IS NULL OR id = ?",
                                       (project_id, project_id)).fetchall():
            journal.keep("projects", {"id": project})
            conn.execute("UPDATE projects SET local_name = NULL WHERE id = ?", (project,))
        return len(chats)
    return journaled(lib, "Reset to source layout", fn)


def empty_trash(lib: Library) -> dict:
    """Remove trashed entries from the catalogue. External conversations are untouched; their source keys
    are suppressed so a refresh does not resurrect them. Not undoable: the caller confirms with counts."""
    def op(conn):
        chats = [r[0] for r in conn.execute("SELECT id FROM conversations WHERE trashed IS NOT NULL")]
        for chat in chats:
            for row in conn.execute("SELECT connector, profile_ns, kind, scope, native_id FROM source_objects "
                                    "WHERE local_kind = 'conversation' AND local_id = ?", (chat,)).fetchall():
                conn.execute("INSERT OR IGNORE INTO suppressions(connector, profile_ns, kind, scope, native_id, "
                             "created) VALUES (?, ?, ?, ?, ?, ?)", (*row, _now()))
            conn.execute("DELETE FROM source_objects WHERE local_kind = 'conversation' AND local_id = ?", (chat,))
            conn.execute("DELETE FROM conversations WHERE id = ?", (chat,))
        removed = 0
        # Local folders only; a source folder stays as the source layout and is just hidden while trashed.
        for (folder,) in conn.execute("SELECT id FROM folders WHERE trashed IS NOT NULL AND origin = 'local' "
                                      "ORDER BY trashed DESC").fetchall():
            conn.execute("UPDATE folders SET parent_id = NULL WHERE parent_id = ?", (folder,))
            conn.execute("DELETE FROM folders WHERE id = ?", (folder,))
            removed += 1
        return {"conversations": len(chats), "folders": removed}
    return lib.write(op, priority=Priority.HIGH, key=KEY)


# -- owner relations and cycles --------------------------------------------------------------------------

def link(lib: Library, chat: str, target: str, kind: str, anchor: str | None = None) -> str:
    """A confirmed manual relationship for the By project view. A cycle is refused."""
    if kind not in STRUCTURAL + ("related_to",):
        raise ValueError("unknown relation")

    def fn(conn, journal):
        if chat == target:
            raise ValueError("a conversation cannot relate to itself")
        if kind in STRUCTURAL and _reaches(conn, target, chat):
            raise ValueError("this link would create a cycle")
        relation = new_id()
        conn.execute("INSERT INTO relations(id, source_id, target_id, kind, origin, status, anchor_message, evidence, "
                     "created) VALUES (?, ?, ?, ?, 'owner', 'resolved', ?, '{}', ?)",
                     (relation, chat, target, kind, anchor, _now()))
        journal.keep("relations", {"id": relation}, full=True)
        journal.rows[-1]["row"] = None
        return relation
    return journaled(lib, "Link conversations", fn)


def _reaches(conn, start: str, goal: str) -> bool:
    """True when `goal` is a structural ancestor of `start` (iterative walk, any depth)."""
    seen, current = set(), start
    while current and current not in seen:
        if current == goal:
            return True
        seen.add(current)
        row = conn.execute("SELECT parent FROM structural_local WHERE chat = ?", (current,)).fetchone()
        current = row[0] if row else None
    return False


def break_cycles(conn) -> int:
    """Source evidence can form a cycle (two chats naming each other). Each cycle keeps a visible
    unresolved link on its newest relation instead of hiding both chats under each other."""
    broken = 0
    parents = dict(conn.execute("SELECT chat, parent FROM structural_source").fetchall())
    for start in list(parents):
        if start not in parents:  # its link was the one just marked unresolved
            continue
        path, current = [], start
        while current in parents and current not in path:
            path.append(current)
            current = parents[current]
        if current == start:
            newest = conn.execute(
                "SELECT id FROM relations WHERE source_id IN (%s) AND origin = 'source' AND status = 'resolved' "
                "ORDER BY created DESC, id DESC LIMIT 1" % ",".join("?" * len(path)), path).fetchone()
            conn.execute("UPDATE relations SET status = 'unresolved', evidence = json_set(evidence, '$.cycle', 1) "
                         "WHERE id = ?", (newest[0],))
            parents = dict(conn.execute("SELECT chat, parent FROM structural_source").fetchall())
            broken += 1
    return broken
