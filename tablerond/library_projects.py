"""Logical projects across sources: resolution, suggestions, owner mappings, merges and root remapping
(docs/CHAT_EXCHANGE.md §5).

Resolution order for a source project: an owner mapping, then the exact source project already recorded in
the same profile, then a confirmed match to an existing root by canonical path and volume/file identity.
Anything weaker (same path without verified identity, the same Git repository in another checkout or
worktree, the same repository name) becomes a suggestion the owner accepts or rejects. Nothing is merged by
drive letter, folder name, remote URL or path prefix alone. The library keeps no project permissions, so a
remapping or merge never carries permissions anywhere.
"""
from __future__ import annotations

import json
import os
from pathlib import Path, PurePath
import secrets
import time

from .library_organize import journaled
from .library_sources import SourceProject, SourceRoot
from .library_store import Library, new_id

MAX_GITFILE = 4096


def _now() -> float:
    return time.time()


def identify(display_path: str) -> dict:
    """Canonical spelling and volume/file identity of a root that is reachable now."""
    try:
        resolved = Path(display_path).resolve(strict=True)
        info = resolved.stat()
    except (OSError, RuntimeError, ValueError):
        return {"canonical": None, "volume": None, "file_id": None, "online": False}
    return {"canonical": os.path.normcase(str(resolved)), "volume": str(info.st_dev),
            "file_id": str(info.st_ino) if info.st_ino else None, "online": True}


def git_common(path: str) -> str | None:
    """The shared Git directory of a checkout or worktree, read from `.git` without running Git."""
    dot = Path(path) / ".git"
    try:
        if dot.is_dir():
            common = dot
        elif dot.is_file():
            text = dot.read_bytes()[:MAX_GITFILE].decode("utf-8", "replace").strip()
            if not text.startswith("gitdir:"):
                return None
            gitdir = (Path(path) / text[7:].strip()).resolve()
            pointer = gitdir / "commondir"
            common = (gitdir / pointer.read_text(encoding="utf-8").strip()).resolve() if pointer.is_file() else gitdir
        else:
            return None
        return os.path.normcase(str(common.resolve()))
    except OSError:
        return None


def _roots(conn, project_id=None):
    sql = "SELECT id, project_id, display_path, canonical, volume, file_id FROM roots"
    return conn.execute(sql + (" WHERE project_id = ?" if project_id else ""),
                        (project_id,) if project_id else ()).fetchall()


def inspect_roots(project: SourceProject) -> list[dict]:
    """Identity of each root, read from the file system outside any write transaction."""
    roots = []
    for root in project.roots:
        found = identify(root.display_path) if root.display_path else {"online": False}
        roots.append({"root": root, **{k: found.get(k) for k in ("canonical", "volume", "file_id", "online")}})
    return roots


def resolve(conn, connector: str, profile_ns: str, project: SourceProject, recorded: str | None,
            roots: list[dict]) -> tuple[str, bool]:
    """Local project for a source project during sync, and whether it was created now."""
    mapped = conn.execute("SELECT project_id FROM project_mappings WHERE connector = ? AND profile_ns = ? AND "
                          "native_id = ?", (connector, profile_ns, project.native_id)).fetchone()
    if mapped:
        return mapped[0], False
    if recorded:
        return recorded, False
    for item in roots:
        if not (item["canonical"] and item["volume"] and item["file_id"]):
            continue
        match = conn.execute("SELECT project_id FROM roots WHERE canonical = ? AND volume = ? AND file_id = ? "
                             "ORDER BY position LIMIT 1",
                             (item["canonical"], item["volume"], item["file_id"])).fetchone()
        if match:
            return match[0], False
    local = new_id()
    conn.execute("INSERT INTO projects(id, name, created, updated) VALUES (?, ?, ?, ?)",
                 (local, project.name, _now(), _now()))
    return local, True


def store_roots(conn, project_id: str, roots: list[dict]) -> None:
    for position, item in enumerate(roots):
        root: SourceRoot = item["root"]
        exists = conn.execute("SELECT id FROM roots WHERE project_id = ? AND (display_path = ? OR (canonical = ? AND "
                              "volume IS ? AND file_id IS ?))", (project_id, root.display_path, item["canonical"],
                                                                 item["volume"], item["file_id"])).fetchone()
        canonical = item["canonical"] or root.canonical
        if exists:
            conn.execute("UPDATE roots SET canonical = coalesce(?, canonical), volume = coalesce(?, volume), "
                         "file_id = coalesce(?, file_id), online = ? WHERE id = ?",
                         (canonical, item["volume"], item["file_id"], int(bool(item["online"])), exists[0]))
        else:
            count = conn.execute("SELECT count(*) FROM roots WHERE project_id = ?", (project_id,)).fetchone()[0]
            conn.execute("INSERT INTO roots(id, project_id, display_path, canonical, volume, file_id, position, "
                         "online) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                         (new_id(), project_id, root.display_path, canonical, item["volume"], item["file_id"],
                          count + position, int(bool(item["online"]))))


def suggest(lib: Library, project_ids: list[str]) -> int:
    """Record weak matches of these projects' roots against every other project. Git files are read outside
    the write; a rejected suggestion stays rejected."""
    with lib.read() as conn:
        roots = _roots(conn)
    git = {r[0]: git_common(r[2]) for r in roots}
    found = []
    for project_id in project_ids:
        mine = [r for r in roots if r[1] == project_id]
        my_git = {git[r[0]] for r in mine if git[r[0]]}
        for other in (r for r in roots if r[1] != project_id):
            same_id = lambda a, b: bool(a[4] and a[5] and a[4] == b[4] and a[5] == b[5])
            for root in mine:
                if root[3] and root[3] == other[3] and not same_id(root, other):
                    found.append((project_id, other[1], "same folder, identity not verified", root[2], other[2]))
                elif same_id(root, other) and root[3] != other[3]:
                    found.append((project_id, other[1], "same folder at another path", root[2], other[2]))
            other_git = git[other[0]]
            if other_git and other_git in my_git:
                found.append((project_id, other[1], "same Git repository in another checkout", None, other[2]))
            elif other_git and my_git and Path(other_git).parent.name in {Path(g).parent.name for g in my_git}:
                found.append((project_id, other[1], "same repository name", None, other[2]))

    def op(conn):
        added = 0
        for project, other, reason, path, other_path in found:
            first, second = sorted((project, other))
            added += conn.execute("INSERT OR IGNORE INTO project_suggestions(id, project_id, candidate_id, reason, "
                                  "evidence, created) VALUES (?, ?, ?, ?, ?, ?)",
                                  (new_id(), first, second, reason,
                                   json.dumps({"path": path, "other": other_path}), _now())).rowcount
        return added
    return lib.write(op) if found else 0


def suggestions(lib: Library, status: str = "pending") -> list[dict]:
    with lib.read() as conn:
        return [{"id": r[0], "project": r[1], "candidate": r[2], "reason": r[3], "evidence": json.loads(r[4]),
                 "status": r[5]} for r in conn.execute(
            "SELECT id, project_id, candidate_id, reason, evidence, status FROM project_suggestions WHERE status = ? "
            "ORDER BY created", (status,))]


def _merge(conn, journal, keep: str, absorb: str) -> None:
    if keep == absorb:
        raise ValueError("choose two different projects")
    for table, column in (("roots", "project_id"), ("conversations", "project_id"), ("folders", "project_id"),
                          ("folders", "local_project_id")):
        for (row,) in conn.execute(f"SELECT id FROM {table} WHERE {column} = ?", (absorb,)).fetchall():
            journal.keep(table, {"id": row})
        conn.execute(f"UPDATE {table} SET {column} = ? WHERE {column} = ?", (keep, absorb))
    for (row,) in conn.execute("SELECT id FROM source_objects WHERE local_kind = 'project' AND local_id = ?",
                               (absorb,)).fetchall():
        journal.keep("source_objects", {"id": row})
    conn.execute("UPDATE source_objects SET local_id = ? WHERE local_kind = 'project' AND local_id = ?", (keep, absorb))
    for key in conn.execute("SELECT connector, profile_ns, native_id FROM project_mappings WHERE project_id = ?",
                            (absorb,)).fetchall():
        journal.keep("project_mappings", dict(zip(("connector", "profile_ns", "native_id"), key)), full=True)
    conn.execute("UPDATE project_mappings SET project_id = ? WHERE project_id = ?", (keep, absorb))
    for (row,) in conn.execute("SELECT id FROM project_suggestions WHERE project_id = ? OR candidate_id = ?",
                               (absorb, absorb)).fetchall():
        journal.keep("project_suggestions", {"id": row}, full=True)
    journal.keep("projects", {"id": absorb}, full=True)
    conn.execute("DELETE FROM projects WHERE id = ?", (absorb,))


def merge(lib: Library, keep: str, absorb: str) -> None:
    """Join two logical projects. Every root, conversation and folder keeps its identity; undo separates them."""
    journaled(lib, "Merge projects", lambda conn, journal: _merge(conn, journal, keep, absorb))


def decide(lib: Library, suggestion_id: str, accept: bool) -> None:
    def fn(conn, journal):
        row = conn.execute("SELECT project_id, candidate_id, status FROM project_suggestions WHERE id = ?",
                           (suggestion_id,)).fetchone()
        if not row or row[2] != "pending":
            raise KeyError("no pending suggestion")
        journal.keep("project_suggestions", {"id": suggestion_id}, full=True)
        conn.execute("UPDATE project_suggestions SET status = ? WHERE id = ?",
                     ("accepted" if accept else "rejected", suggestion_id))
        if accept:
            _merge(conn, journal, row[0], row[1])
    journaled(lib, "Accept project match" if accept else "Reject project match", fn)


def map_source_project(lib: Library, source_object_id: str, project_id: str | None) -> str:
    """Owner mapping of a source project to a logical project (None: a new project of its own). Wins over
    every automatic rule and survives refreshes. Conversations the owner placed by hand stay where they are."""
    def fn(conn, journal):
        row = conn.execute("SELECT connector, profile_ns, native_id, local_id FROM source_objects WHERE id = ? AND "
                           "kind = 'project'", (source_object_id,)).fetchone()
        if not row:
            raise KeyError("unknown source project")
        target = project_id
        if target is None:
            target = new_id()
            name = conn.execute("SELECT name FROM projects WHERE id = ?", (row[3],)).fetchone()
            conn.execute("INSERT INTO projects(id, name, created, updated) VALUES (?, ?, ?, ?)",
                         (target, name[0] if name else row[2], _now(), _now()))
            journal.keep("projects", {"id": target}, full=True)
            journal.rows[-1]["row"] = None
        elif not conn.execute("SELECT 1 FROM projects WHERE id = ?", (target,)).fetchone():
            raise KeyError("unknown project")
        key = {"connector": row[0], "profile_ns": row[1], "native_id": row[2]}
        journal.keep("project_mappings", key, full=True)
        conn.execute("INSERT INTO project_mappings(connector, profile_ns, native_id, project_id, created) "
                     "VALUES (?, ?, ?, ?, ?) ON CONFLICT DO UPDATE SET project_id = excluded.project_id",
                     (*row[:3], target, _now()))
        journal.keep("source_objects", {"id": source_object_id})
        conn.execute("UPDATE source_objects SET local_id = ? WHERE id = ?", (target, source_object_id))
        for (chat,) in conn.execute(
                "SELECT c.id FROM conversations c WHERE c.source_project = ? AND c.project_id IS ? AND NOT EXISTS "
                "(SELECT 1 FROM placements p WHERE p.conversation_id = c.id AND p.view = 'local')",
                (source_object_id, row[3])).fetchall():
            journal.keep("conversations", {"id": chat})
            conn.execute("UPDATE conversations SET project_id = ? WHERE id = ?", (target, chat))
        for (folder,) in conn.execute("SELECT id FROM folders WHERE project_id IS ? AND origin = 'source' AND id IN "
                                      "(SELECT local_id FROM source_objects WHERE local_kind = 'folder' AND "
                                      "connection_id = (SELECT connection_id FROM source_objects WHERE id = ?) "
                                      "AND scope = ?)", (row[3], source_object_id, row[2])).fetchall():
            journal.keep("folders", {"id": folder})
            conn.execute("UPDATE folders SET project_id = ? WHERE id = ?", (target, folder))
        return target
    return journaled(lib, "Map source project", fn)


# -- roots on portable drives -------------------------------------------------------------------------

def revalidate(lib: Library) -> dict:
    """Recheck every root: a missing folder or a changed identity is offline until revalidated."""
    with lib.read() as conn:
        roots = conn.execute("SELECT id, display_path, volume, file_id, online FROM roots").fetchall()
    changes = []
    for root_id, path, volume, file_id, online in roots:
        found = identify(path)
        same = found["online"] and (not (volume and file_id) or (found["volume"], found["file_id"]) == (volume, file_id))
        if bool(online) != bool(same):
            changes.append((int(bool(same)), root_id))

    def fn(conn, journal):
        for value, root_id in changes:
            journal.keep("roots", {"id": root_id})
            conn.execute("UPDATE roots SET online = ? WHERE id = ?", (value, root_id))
        return {"checked": len(roots), "online": sum(v for v, _ in changes), "offline": sum(1 - v for v, _ in changes)}
    return journaled(lib, "Revalidate roots", fn) if changes else {"checked": len(roots), "online": 0, "offline": 0}


def remap_preview(lib: Library, old: str, new: str) -> dict:
    """Bulk remapping of roots from `old` to `new` (both chosen by the owner), with every match listed."""
    old_path, new_path = PurePath(old), PurePath(new)
    rows, exceptions = [], []
    with lib.read() as conn:
        roots = conn.execute("SELECT id, project_id, display_path FROM roots").fetchall()
        taken = {r[0] for r in conn.execute("SELECT canonical FROM roots WHERE canonical IS NOT NULL")}
    for root_id, project, display in roots:
        current = PurePath(display)
        if current != old_path and not current.is_relative_to(old_path):
            continue
        target = new_path / current.relative_to(old_path)
        found = identify(str(target))
        entry = {"root": root_id, "project": project, "old": display, "new": str(target), **found}
        if not found["online"]:
            entry["problem"] = "not found at the new location"
            exceptions.append(entry)
        elif found["canonical"] in taken:
            entry["problem"] = "already a root in the library"
            exceptions.append(entry)
        else:
            rows.append(entry)
    return {"old": old, "new": new, "matches": rows, "exceptions": exceptions,
            "count": len(rows), "token": secrets.token_hex(8)}


def remap_apply(lib: Library, plan: dict, exclude: list[str] = ()) -> int:
    chosen = [r for r in plan["matches"] if r["root"] not in set(exclude)]

    def fn(conn, journal):
        for entry in chosen:
            journal.keep("roots", {"id": entry["root"]})
            conn.execute("UPDATE roots SET display_path = ?, canonical = ?, volume = ?, file_id = ?, online = 1 "
                         "WHERE id = ?", (entry["new"], entry["canonical"], entry["volume"], entry["file_id"],
                                          entry["root"]))
        return len(chosen)
    return journaled(lib, "Remap roots", fn)
