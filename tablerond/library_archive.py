"""The portable history archive `tablerond.chat-library`, schema 1 (docs/CHAT_EXCHANGE.md §10).

Writing streams a collected bundle into a ZIP64 file; every entry's uncompressed SHA-256, size and record
count goes into `manifest.json`. Restoring first inspects: names, member types, sizes, free space,
expansion ratio, hashes, the manifest schema and mandatory features, duplicate IDs, references and folder
cycles are all checked while entries are copied into private staging under internal names, before anything
is published. The owner then restores into new projects or maps onto existing ones; matching uses portable
IDs and versions, a repeated restore adds nothing, and rollback removes only objects nobody touched since.
Restored content is inert history: the archive connection starts disconnected and grants nothing.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import time
import unicodedata
import uuid
import zipfile

from . import library_blobs, library_versions
from .config import VERSION
from .library_export import html_export
from .library_schema import NODE_KINDS
from .library_sources import SourceMessage
from .library_store import Library, Priority, new_id, unpack_text

FORMAT = "tablerond.chat-library"
SCHEMA = 1
SUPPORTED_FEATURES = {"knowledge", "blobs", "index"}
PART = 1000
MAX_LINE = 64 * 1024 * 1024
MAX_ENTRIES = 250_000
MAX_TOTAL = 256 * 1024 ** 3
MAX_RATIO = 400
ID = r"[A-Za-z0-9_-]{1,64}"
MEMBERS = re.compile(rf"(manifest\.json|projects\.jsonl|folders\.jsonl|chats\.jsonl|relations\.jsonl|knowledge\.jsonl|"
                     rf"attachments\.jsonl|index\.html|messages/{ID}/\d{{4}}\.jsonl|blobs/sha256/[0-9a-f]{{64}})")
CONFLICTS = ("keep_local", "keep_both", "add_revision")


class ArchiveError(ValueError):
    """The archive is corrupt, unsafe or of an unsupported version."""


def _pid(value: str) -> str:
    """A portable ID: the archive's own or an opaque local UUID, never a path or a session reference."""
    value = str(value)
    return value if re.fullmatch(ID, value) else hashlib.sha256(value.encode()).hexdigest()[:32]


# -- writing -------------------------------------------------------------------------------------------

class _Writer:
    def __init__(self, archive: zipfile.ZipFile):
        self.archive, self.entries = archive, []

    def add(self, name: str, data: bytes, kind: str, records: int | None = None):
        info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        with self.archive.open(info, "w", force_zip64=True) as handle:
            handle.write(data)
        self.entries.append({"name": name, "type": kind, "bytes": len(data), "records": records,
                             "sha256": hashlib.sha256(data).hexdigest()})

    def add_file(self, name: str, source, kind: str):
        info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
        info.compress_type = zipfile.ZIP_DEFLATED
        h, size = hashlib.sha256(), 0
        with self.archive.open(info, "w", force_zip64=True) as handle:
            while block := source.read(1024 * 1024):
                h.update(block)
                size += len(block)
                handle.write(block)
        self.entries.append({"name": name, "type": kind, "bytes": size, "records": None, "sha256": h.hexdigest()})


def _jsonl(rows) -> bytes:
    return "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows).encode("utf-8")


def write(lib: Library, bundle: dict, folder: Path, name: str = "tablerond-library", *,
          readable_index: bool = True) -> dict:
    """Write the bundle as a portable archive in `folder` (never overwriting). Returns the receipt."""
    archive_id = str(uuid.uuid4())
    pid = {c["id"]: _pid(c["portable"]) for c in bundle["chats"]}
    projects = [{"id": _pid(p["id"]), "name": p["name"], "roots": [Path(r).name for r in p["roots"]], "order": n}
                for n, p in enumerate(bundle["projects"].values())]
    folders = [{"id": _pid(f["id"]), "project": _pid(f["project"]) if f["project"] else None,
                "parent": _pid(f["parent"]) if f["parent"] else None, "name": f["name"], "order": f["order"]}
               for f in bundle["folders"].values()]
    attachments_by_message: dict = {}
    for a in bundle["attachments"]:
        attachments_by_message.setdefault((a["chat"], a["message"]), []).append(_pid(a["id"]))
    folder.mkdir(parents=True, exist_ok=True)
    temp = folder / f".{name}-{secrets.token_hex(4)}.partial"
    counts = {"projects": len(projects), "folders": len(folders), "chats": 0, "messages": 0, "relations": 0,
              "attachments": 0, "blobs": 0}
    try:
        with zipfile.ZipFile(temp, "x", zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
            out = _Writer(archive)
            out.add("projects.jsonl", _jsonl(projects), "projects", len(projects))
            out.add("folders.jsonl", _jsonl(folders), "folders", len(folders))
            chats = []
            for chat in bundle["chats"]:
                parts = []
                messages = chat["messages"]
                for n in range(0, max(len(messages), 1), PART):
                    chunk = messages[n:n + PART]
                    if not chunk:
                        break
                    part_name = f"messages/{pid[chat['id']]}/{n // PART + 1:04d}.jsonl"
                    rows = [{"id": f"m{m['seq']}", "native": m.get("id"), "seq": m["seq"], "author": m.get("author"),
                             "role": m.get("role"), "kind": m.get("kind") or "message", "t": m.get("t"),
                             "text": m.get("text") or "", "state": m.get("state") or "final",
                             "superseded": bool(m.get("superseded")), "usage": m.get("usage"),
                             "files": attachments_by_message.get((chat["id"], m.get("id")), [])} for m in chunk]
                    out.add(part_name, _jsonl(rows), "messages", len(rows))
                    parts.append({"name": part_name, "first": chunk[0]["seq"], "last": chunk[-1]["seq"],
                                  "count": len(chunk)})
                version = message_version([(m["seq"], m.get("text"), m.get("author"), m.get("role"))
                                           for m in messages])
                chats.append({"id": pid[chat["id"]], "source": chat["origin"], "title": chat["title"],
                              "original_title": chat["original_title"], "created": chat["created"],
                              "last_activity": chat["last_activity"], "status": chat["availability"],
                              "archived": chat["archived"], "pinned": chat["pinned"],
                              "placement": {"project": _pid(chat["project"]) if chat["project"] else None,
                                            "folder": _pid(chat["folder"]) if chat["folder"] else None,
                                            "order": chat["order"]},
                              "version": version, "parts": parts, "complete": chat["complete"]})
                counts["messages"] += len(messages)
            counts["chats"] = len(chats)
            out.add("chats.jsonl", _jsonl(chats), "chats", len(chats))
            relations = [{"source": pid[r["source"]], "target": pid.get(r["target"]) if r["target"] else None,
                          "kind": r["kind"], "anchor": r["anchor"], "evidence": r["evidence"],
                          "unresolved": r["unresolved"] or r["target"] not in pid} for r in bundle["relations"]
                         if r["source"] in pid]
            counts["relations"] = len(relations)
            out.add("relations.jsonl", _jsonl(relations), "relations", len(relations))
            files, blobs = [], set()
            for a in bundle["attachments"]:
                blob = a["blob"] if a.get("blob") and library_blobs.exists(lib, a["blob"]) else None
                files.append({"id": _pid(a["id"]), "chat": pid.get(a["chat"]), "message": a["message"],
                              "name": a["name"], "size": a["size"], "kind": a["media"], "digest": a["digest"] or blob,
                              "availability": "included" if blob else a["status"],
                              "blob": f"blobs/sha256/{blob}" if blob else None})
                if blob and blob not in blobs:
                    blobs.add(blob)
                    with library_blobs.open_blob(lib, blob) as handle:
                        out.add_file(f"blobs/sha256/{blob}", handle, "blob")
            counts["attachments"], counts["blobs"] = len(files), len(blobs)
            out.add("attachments.jsonl", _jsonl(files), "attachments", len(files))
            features = ["blobs"] if blobs else []
            if bundle.get("knowledge"):
                k = bundle["knowledge"]
                rows = ([{"type": "node", **{**n, "id": _pid(n["id"]),
                                             "ref": pid.get(n["ref"]) if n["kind"] == "conversation" else None}}
                         for n in k["nodes"]] +
                        [{"type": "edge", **{**e, "id": _pid(e["id"]), "source": _pid(e["source"]),
                                             "target": _pid(e["target"])}} for e in k["edges"]] +
                        [{"type": "evidence", **{**v, "edge": _pid(v["edge"]) if v["edge"] else None,
                                                 "node": _pid(v["node"]) if v["node"] else None,
                                                 "conversation": pid.get(v["conversation"])}} for v in k["evidence"]] +
                        [{"type": "history", **{**h, "object": _pid(h["object"])}} for h in k["history"]])
                out.add("knowledge.jsonl", _jsonl(rows), "knowledge", len(rows))
            if readable_index:
                out.add("index.html", html_export(bundle)["index.html"], "index")
            manifest = {
                "format": FORMAT, "schema": SCHEMA, "archive": archive_id, "writer": f"Tablerond {VERSION}",
                "created": time.time(), "mandatory": features, "optional": ["knowledge"] if bundle.get("knowledge") else [],
                "selection": {"preset": bundle["preset"], "replacements": bundle.get("replacements", 0)},
                "coverage": {"gaps": bundle["gaps"], "skipped": bundle["skipped"]},
                "complete": not bundle["gaps"] and all(c["complete"] for c in bundle["chats"]),
                "counts": counts, "entries": out.entries}
            info = zipfile.ZipInfo("manifest.json", date_time=(1980, 1, 1, 0, 0, 0))
            archive.writestr(info, json.dumps(manifest, ensure_ascii=False, indent=1), zipfile.ZIP_DEFLATED)
        final = folder / f"{name}.zip"
        n = 1
        while final.exists():
            n += 1
            final = folder / f"{name} ({n}).zip"
        temp.rename(final)  # the name was free; the archive is complete before it gets its final name
    finally:
        temp.unlink(missing_ok=True)
    data_hash = hashlib.sha256()
    with open(final, "rb") as handle:
        while block := handle.read(1024 * 1024):
            data_hash.update(block)
    return {"path": str(final), "archive": archive_id, "bytes": final.stat().st_size, "sha256": data_hash.hexdigest(),
            "counts": counts, "complete": manifest["complete"], "state": "verified"}


# -- inspecting ----------------------------------------------------------------------------------------

def _check_name(name: str, seen: set) -> None:
    if not name or name.startswith(("/", "\\")) or "\\" in name or ":" in name or "\0" in name:
        raise ArchiveError(f"unsafe member name: {name!r}")
    parts = PurePosixPath(name).parts
    if any(p in ("..", ".") for p in parts):
        raise ArchiveError(f"path traversal in member: {name!r}")
    key = unicodedata.normalize("NFC", name).casefold()
    if key in seen:
        raise ArchiveError(f"duplicate member name: {name!r}")
    seen.add(key)
    if not MEMBERS.fullmatch(name):
        raise ArchiveError(f"unexpected member: {name!r}")


def _lines(path: Path):
    with open(path, "rb") as handle:
        for raw in iter(lambda: handle.readline(MAX_LINE + 1), b""):
            if len(raw) > MAX_LINE:
                raise ArchiveError("record too long")
            if raw.strip():
                try:
                    value = json.loads(raw)
                except ValueError as exc:
                    raise ArchiveError("malformed record") from exc
                if not isinstance(value, dict):
                    raise ArchiveError("malformed record")
                yield value


def inspect(lib: Library, path: Path) -> dict:
    """Validate the whole archive into private staging and return the restore preview."""
    staging_root = lib.folder / "staging"
    staging_root.mkdir(parents=True, exist_ok=True)
    stage_id = new_id()
    stage = staging_root / stage_id
    stage.mkdir()
    try:
        return _inspect(lib, Path(path), stage, stage_id)
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise


def _inspect(lib: Library, path: Path, stage: Path, stage_id: str) -> dict:
    whole = hashlib.sha256()
    with open(path, "rb") as handle:
        while block := handle.read(1024 * 1024):
            whole.update(block)
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise ArchiveError("not a readable ZIP archive") from exc
    with archive:
        infos = archive.infolist()
        if len(infos) > MAX_ENTRIES:
            raise ArchiveError("too many entries")
        seen, total = set(), 0
        for info in infos:
            _check_name(info.filename, seen)
            mode = info.external_attr >> 16
            if info.is_dir() or (mode and (mode & 0o170000) not in (0, 0o100000)):
                raise ArchiveError(f"links and special files are not allowed: {info.filename!r}")
            if info.flag_bits & 0x1:
                raise ArchiveError("encrypted ZIP members are not supported; decrypt the archive first")
            total += info.file_size
            if info.file_size > 1024 * 1024 and info.file_size > MAX_RATIO * max(info.compress_size, 1):
                raise ArchiveError(f"unsafe expansion ratio: {info.filename!r}")
        if total > MAX_TOTAL or total * 1.1 > shutil.disk_usage(stage).free:
            raise ArchiveError("not enough free space to restore this archive")
        try:
            manifest = json.loads(archive.read("manifest.json"))
        except KeyError as exc:
            raise ArchiveError("no manifest") from exc
        except ValueError as exc:
            raise ArchiveError("malformed manifest") from exc
        if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
            raise ArchiveError("not a Tablerond chat library archive")
        if not isinstance(manifest.get("schema"), int):
            raise ArchiveError("missing schema version")
        if manifest["schema"] > SCHEMA:
            raise ArchiveError(f"this archive uses schema {manifest['schema']}; this version reads schema {SCHEMA}")
        unknown = set(manifest.get("mandatory") or []) - SUPPORTED_FEATURES
        if unknown:
            raise ArchiveError(f"unsupported mandatory features: {', '.join(sorted(unknown))}")
        listed = {e["name"]: e for e in manifest.get("entries") or [] if isinstance(e, dict) and "name" in e}
        present = {i.filename for i in infos} - {"manifest.json"}
        if present != set(listed):
            raise ArchiveError("the manifest does not match the archive members")
        staged = {}
        for n, info in enumerate(i for i in infos if i.filename != "manifest.json"):
            entry, h, size = listed[info.filename], hashlib.sha256(), 0
            target = stage / f"{n:06d}"
            with archive.open(info) as source, open(target, "xb") as sink:
                while block := source.read(1024 * 1024):
                    size += len(block)
                    if size > info.file_size:
                        raise ArchiveError("member larger than declared")
                    h.update(block)
                    sink.write(block)
            if size != entry.get("bytes") or h.hexdigest() != entry.get("sha256"):
                raise ArchiveError(f"checksum mismatch: {info.filename!r}")
            staged[info.filename] = target.name
    def records(name):
        return list(_lines(stage / staged[name])) if name in staged else []
    projects, folders, chats = records("projects.jsonl"), records("folders.jsonl"), records("chats.jsonl")
    relations, files, knowledge = records("relations.jsonl"), records("attachments.jsonl"), records("knowledge.jsonl")
    for kind, rows in (("project", projects), ("folder", folders), ("chat", chats)):
        ids = [r.get("id") for r in rows]
        if any(not isinstance(i, str) or not re.fullmatch(ID, i) for i in ids):
            raise ArchiveError(f"invalid {kind} ID")
        if len(ids) != len(set(ids)):
            raise ArchiveError(f"duplicate {kind} ID")
    project_ids, folder_ids, chat_ids = {p["id"] for p in projects}, {f["id"] for f in folders}, {c["id"] for c in chats}
    parents = {f["id"]: f.get("parent") for f in folders}
    for f in folders:
        if f.get("project") not in project_ids | {None} or f.get("parent") not in folder_ids | {None}:
            raise ArchiveError("a folder refers to a missing parent")
        seen_chain, current = set(), f["id"]
        while current:
            if current in seen_chain:
                raise ArchiveError("folders form a cycle")
            seen_chain.add(current)
            current = parents.get(current)
    for c in chats:
        place = c.get("placement") or {}
        if place.get("project") not in project_ids | {None} or place.get("folder") not in folder_ids | {None}:
            raise ArchiveError("a chat refers to a missing project or folder")
        for part in c.get("parts") or []:
            if part.get("name") not in staged or not part["name"].startswith(f"messages/{c['id']}/"):
                raise ArchiveError("a chat refers to a missing message part")
    for r in relations:
        if r.get("source") not in chat_ids or (r.get("target") is not None and r["target"] not in chat_ids):
            raise ArchiveError("a relation refers to a missing chat")
    for a in files:
        if a.get("blob") and a["blob"] not in staged:
            raise ArchiveError("an attachment refers to missing bytes")
    # Conflicts with what the library already holds, by portable ID and version.
    with lib.read() as conn:
        plan = []
        for c in chats:
            local = _existing(conn, c["id"])
            if local is None:
                action = "add"
            else:
                action = "same" if _version(conn, local) == c["version"] else "conflict"
            plan.append({"id": c["id"], "title": c.get("title"), "action": action, "local": local,
                         "complete": c.get("complete", True)})
        previous = conn.execute("SELECT id, state FROM restores WHERE archive = ? AND digest = ?",
                                (manifest["archive"], whole.hexdigest())).fetchone()
    preview = {"stage": stage_id, "archive": manifest["archive"], "digest": whole.hexdigest(),
               "schema": manifest["schema"], "writer": manifest.get("writer"), "complete": manifest.get("complete"),
               "coverage": manifest.get("coverage"), "counts": manifest.get("counts"), "staged": staged,
               "tree": {"projects": [{"id": p["id"], "name": p["name"]} for p in projects],
                        "folders": [{"id": f["id"], "name": f["name"], "project": f.get("project"),
                                     "parent": f.get("parent")} for f in folders]},
               "chats": plan, "conflicts": [p for p in plan if p["action"] == "conflict"],
               "unchanged": sum(1 for p in plan if p["action"] == "same"),
               "already_restored": previous[0] if previous and previous[1] == "restored" else None,
               "has_knowledge": bool(knowledge)}
    (stage / "preview.json").write_text(json.dumps(preview), encoding="utf-8")
    return preview


def _existing(conn, portable: str) -> str | None:
    row = conn.execute("SELECT local_id FROM source_objects WHERE connector = 'archive' AND kind = 'chat' AND "
                       "native_id = ?", (portable,)).fetchone()
    if row:
        return row[0]
    row = conn.execute("SELECT id FROM conversations WHERE id = ?", (portable,)).fetchone()  # exported from here
    return row[0] if row else None


def message_version(rows) -> str:
    """Portable version of a timeline: the same formula on export and on comparison."""
    return hashlib.sha256(json.dumps([list(r) for r in rows], ensure_ascii=False).encode()).hexdigest()


def _version(conn, local: str) -> str | None:
    row = conn.execute("SELECT json_extract(details, '$.portable_version') FROM conversations WHERE id = ?",
                       (local,)).fetchone()
    if row and row[0]:
        return row[0]
    rows = [(r[0], unpack_text(r[1]), r[2], r[3]) for r in conn.execute(
        "SELECT seq, text, author, role FROM messages WHERE conversation_id = ? ORDER BY seq", (local,))]
    return message_version(rows) if rows else None


def clean_staging(lib: Library, older_than: float = 24 * 3600) -> int:
    """Remove staging left by an interrupted inspection or restore, and unfinished blob files."""
    removed, limit = 0, time.time() - older_than
    for folder in (lib.folder / "staging", lib.folder / "blobs" / "staging"):
        if not folder.is_dir():
            continue
        for item in folder.iterdir():
            if item.stat().st_mtime < limit and not item.is_symlink():
                shutil.rmtree(item, ignore_errors=True) if item.is_dir() else item.unlink(missing_ok=True)
                removed += 1
    return removed


def discard(lib: Library, stage_id: str) -> None:
    if re.fullmatch(r"[0-9a-f]{32}", stage_id):
        shutil.rmtree(lib.folder / "staging" / stage_id, ignore_errors=True)


# -- restoring -----------------------------------------------------------------------------------------

def _connection(conn) -> str:
    row = conn.execute("SELECT id FROM connections WHERE connector = 'archive' AND profile_ns = 'portable'").fetchone()
    if row:
        return row[0]
    cid = new_id()
    conn.execute("INSERT INTO connections(id, connector, profile_ns, label, state, storage, options, created, updated) "
                 "VALUES (?, 'archive', 'portable', 'Restored archives', 'disconnected', 'copy', '{}', ?, ?)",
                 (cid, time.time(), time.time()))
    return cid


def _key(conn, cid, kind, native, local_kind, local_id, revision=None):
    conn.execute("INSERT INTO source_objects(id, connection_id, connector, profile_ns, kind, scope, native_id, "
                 "local_kind, local_id, state, source_revision, seen) VALUES (?, ?, 'archive', 'portable', ?, '', ?, "
                 "?, ?, 'present', ?, ?) ON CONFLICT(connector, profile_ns, kind, scope, native_id) DO UPDATE SET "
                 "local_id = excluded.local_id, source_revision = excluded.source_revision, seen = excluded.seen",
                 (new_id(), cid, kind, native, local_kind, local_id, revision, time.time()))


def _local(conn, kind, native):
    row = conn.execute("SELECT local_id FROM source_objects WHERE connector = 'archive' AND profile_ns = 'portable' AND "
                       "kind = ? AND scope = '' AND native_id = ?", (kind, native)).fetchone()
    return row[0] if row else None


def restore(lib: Library, stage_id: str, *, projects: dict | None = None, conflicts: dict | None = None,
            knowledge: bool = True, proposals: bool = False) -> dict:
    """Publish a staged archive. `projects` maps portable project IDs to existing local projects (others
    become new projects); `conflicts` chooses keep_local (default), keep_both or add_revision per chat."""
    if not re.fullmatch(r"[0-9a-f]{32}", stage_id):
        raise ValueError("bad staging ID")
    stage = lib.folder / "staging" / stage_id
    preview = json.loads((stage / "preview.json").read_text(encoding="utf-8"))
    staged = preview["staged"]
    choices = {k: v for k, v in (conflicts or {}).items()}
    if any(v not in CONFLICTS for v in choices.values()):
        raise ValueError("unknown conflict choice")

    def rows(name):
        return list(_lines(stage / staged[name])) if name in staged else []
    archive_projects, archive_folders, chats = rows("projects.jsonl"), rows("folders.jsonl"), rows("chats.jsonl")
    files = {}
    for a in rows("attachments.jsonl"):
        files.setdefault((a.get("chat"), a.get("message")), []).append(a)
    blobs = {}
    for a in [a for group in files.values() for a in group if a.get("blob")]:
        if a["blob"] not in blobs:
            digest = a["blob"].rsplit("/", 1)[1]
            blobs[a["blob"]] = library_blobs.put_file(lib, stage / staged[a["blob"]], expected=digest)[0]
    created = {"conversations": {}, "projects": {}, "folders": {}, "relations": [], "nodes": [], "edges": [],
               "revisions": {}}

    def begin(conn):
        previous = conn.execute("SELECT id, state FROM restores WHERE archive = ? AND digest = ?",
                                (preview["archive"], preview["digest"])).fetchone()
        if previous and previous[1] == "restored":
            return previous[0]
        cid = _connection(conn)
        if previous:
            conn.execute("DELETE FROM restores WHERE id = ?", (previous[0],))
        rid = new_id()
        conn.execute("INSERT INTO restores(id, archive, digest, connection_id, created, at) VALUES (?, ?, ?, ?, '{}', ?)",
                     (rid, preview["archive"], preview["digest"], cid, time.time()))
        return rid, cid
    started = lib.write(begin, priority=Priority.HIGH, key="restore")
    if isinstance(started, str):
        return {"restore": started, "added": 0, "repeated": True}
    rid, cid = started

    def structure(conn):
        mapping = projects or {}
        for p in archive_projects:
            local = mapping.get(p["id"]) or _local(conn, "project", p["id"])
            if local is None:
                local = new_id()
                conn.execute("INSERT INTO projects(id, name, created, updated) VALUES (?, ?, ?, ?)",
                             (local, p["name"], time.time(), time.time()))
                created["projects"][local] = 1
            elif not conn.execute("SELECT 1 FROM projects WHERE id = ?", (local,)).fetchone():
                raise KeyError("unknown project in the mapping")
            _key(conn, cid, "project", p["id"], "project", local)
        pending = list(archive_folders)
        while pending:  # parents first; the archive was checked for cycles
            progressed = False
            for f in list(pending):
                if f.get("parent") and _local(conn, "folder", f["parent"]) is None:
                    continue
                local = _local(conn, "folder", f["id"])
                if local is None:
                    local = new_id()
                    conn.execute("INSERT INTO folders(id, project_id, parent_id, name, position, origin) VALUES "
                                 "(?, ?, ?, ?, ?, 'local')", (local, _local(conn, "project", f["project"]) if
                                                               f.get("project") else None,
                                                               _local(conn, "folder", f["parent"]) if f.get("parent")
                                                               else None, f["name"], f.get("order") or 0))
                    created["folders"][local] = 1
                    _key(conn, cid, "folder", f["id"], "folder", local)
                pending.remove(f)
                progressed = True
            if not progressed:
                raise ArchiveError("folders could not be ordered")
    lib.write(structure, priority=Priority.HIGH, key="restore")
    added = skipped = revised = 0
    for chat in chats:
        messages = []
        for part in chat.get("parts") or []:
            messages += [SourceMessage(m.get("native") or m["id"], m["seq"], m.get("text") or "",
                                       author=m.get("author"), role=m.get("role"), kind=m.get("kind") or "message",
                                       t=m.get("t"), state=m.get("state") if m.get("state") in
                                       ("final", "draft", "interrupted", "unknown") else "unknown",
                                       superseded=bool(m.get("superseded")), usage=m.get("usage"))
                         for m in _lines(stage / staged[part["name"]])]

        def op(conn, chat=chat, messages=messages):
            existing = _existing(conn, chat["id"])
            if existing:
                if _version(conn, existing) == chat["version"]:
                    return "skipped"
                choice = choices.get(chat["id"], "keep_local")
                if choice == "keep_local":
                    return "skipped"
                if choice == "add_revision":
                    library_versions.add_revision(conn, existing, messages, f"archive:{preview['archive']}")
                    conn.execute("UPDATE conversations SET details = json_set(details, '$.portable_version', ?) "
                                 "WHERE id = ?", (chat["version"], existing))
                    created["revisions"][existing] = library_versions.current(conn, existing)[0]
                    return "revised"
            local = new_id()
            place = chat.get("placement") or {}
            project = _local(conn, "project", place["project"]) if place.get("project") else None
            folder = _local(conn, "folder", place["folder"]) if place.get("folder") else None
            details = {"portable_version": chat["version"], "restored_from": preview["archive"],
                       "original_source": chat.get("source"), "original_title": chat.get("original_title")}
            conn.execute("INSERT INTO conversations(id, origin, title, project_id, created, last_activity, availability, "
                         "retention, pinned, archived, details) VALUES (?, 'archive', ?, ?, ?, ?, ?, 'snapshot', ?, ?, ?)",
                         (local, chat.get("title") or "", project, chat.get("created"), chat.get("last_activity"),
                          "readable" if chat.get("complete", True) else "partial", int(bool(chat.get("pinned"))),
                          int(bool(chat.get("archived"))), json.dumps(details)))
            conn.execute("INSERT INTO placements(conversation_id, view, folder_id, position) VALUES (?, 'local', ?, ?)",
                         (local, folder, place.get("order") or 0))
            library_versions.start(conn, local, messages, f"archive:{preview['archive']}")
            for (chat_id, message), group in files.items():
                if chat_id != chat["id"]:
                    continue
                mid = conn.execute("SELECT id FROM messages WHERE conversation_id = ? AND native_id = ?",
                                   (local, message)).fetchone() if message else None
                for a in group:
                    blob = blobs.get(a.get("blob"))
                    conn.execute("INSERT INTO attachments(id, conversation_id, message_id, name, media, size, source, "
                                 "digest, status, blob) VALUES (?, ?, ?, ?, ?, ?, 'archive', ?, ?, ?)",
                                 (new_id(), local, mid[0] if mid else None, a.get("name") or "file", a.get("kind"),
                                  a.get("size"), a.get("digest"), "local" if blob else "missing", blob))
            native = chat["id"] if not existing else f"{chat['id']}~{preview['archive'][:8]}"
            _key(conn, cid, "chat", native, "conversation", local, chat["version"])
            created["conversations"][local] = 1
            return "added"
        result = lib.write(op, priority=Priority.NORMAL, key="restore")
        added += result == "added"
        skipped += result == "skipped"
        revised += result == "revised"

    def links(conn):
        for r in rows("relations.jsonl"):
            source = _local(conn, "chat", r["source"]) or _existing(conn, r["source"])
            target = (_local(conn, "chat", r["target"]) or _existing(conn, r["target"])) if r.get("target") else None
            if not source or source not in created["conversations"]:
                continue
            relation = new_id()
            conn.execute("INSERT OR IGNORE INTO relations(id, source_id, target_id, kind, origin, status, evidence, "
                         "created) VALUES (?, ?, ?, ?, 'source', ?, ?, ?)",
                         (relation, source, target, r["kind"], "resolved" if target else "unresolved",
                          json.dumps({"archive": preview["archive"], **(r.get("evidence") or {})}), time.time()))
            created["relations"].append(relation)
        if knowledge:
            _restore_knowledge(conn, rows("knowledge.jsonl"), preview["archive"], proposals, created)
        for local in created["conversations"]:
            created["conversations"][local] = conn.execute("SELECT revision FROM conversations WHERE id = ?",
                                                           (local,)).fetchone()[0]
        conn.execute("UPDATE restores SET created = ? WHERE id = ?", (json.dumps(created), rid))
    lib.write(links, priority=Priority.HIGH, key="restore")
    discard(lib, stage_id)
    return {"restore": rid, "added": added, "skipped": skipped, "revised": revised, "repeated": False,
            "connection": cid}


def _restore_knowledge(conn, rows: list[dict], archive: str, proposals: bool, created: dict) -> None:
    """Records with provenance only: a restored approval stays history and activates nothing."""
    nodes = {}
    for r in rows:
        if r.get("type") != "node" or r.get("kind") not in NODE_KINDS:
            continue
        ref = _local(conn, "chat", r["ref"]) if r.get("kind") == "conversation" and r.get("ref") else None
        if r.get("kind") in ("conversation", "project") and not ref:
            continue
        node = new_id()
        conn.execute("INSERT OR IGNORE INTO nodes(id, kind, ref, scope, title, state, origin, details, created, updated) "
                     "VALUES (?, ?, ?, NULL, ?, ?, ?, ?, ?, ?)",
                     (node, r["kind"], ref, r.get("title") or "", r.get("state"),
                      "owner" if r.get("origin") == "owner" else "system",
                      json.dumps({"restored_from": archive, "original_origin": r.get("origin")}), time.time(), time.time()))
        found = conn.execute("SELECT id FROM nodes WHERE id = ? OR (kind = ? AND ref IS ? AND ref IS NOT NULL)",
                             (node, r["kind"], ref)).fetchone()
        nodes[r["id"]] = found[0]
        if found[0] == node:
            created["nodes"].append(node)
    for r in rows:
        if r.get("type") != "edge" or r.get("source") not in nodes or r.get("target") not in nodes:
            continue
        if r.get("origin") == "suggested" and not proposals:
            continue
        edge = new_id()
        conn.execute("INSERT INTO edges(id, source, target, type, origin, status, anchor, author, rationale, created) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (edge, nodes[r["source"]], nodes[r["target"]], r["type"],
                      "suggested" if r.get("origin") == "suggested" else "owner",
                      "pending" if r.get("origin") == "suggested" else "active", r.get("anchor"),
                      f"restored from {archive}", r.get("rationale"), time.time()))
        created["edges"].append(edge)


def rollback(lib: Library, restore_id: str) -> dict:
    """Remove what a restore created, except objects changed or referenced since."""
    def op(conn):
        row = conn.execute("SELECT created, state FROM restores WHERE id = ?", (restore_id,)).fetchone()
        if not row or row[1] != "restored":
            raise KeyError("no restore to roll back")
        created = json.loads(row[0])
        removed, kept = 0, 0
        for edge in created.get("edges", []):
            conn.execute("DELETE FROM edges WHERE id = ?", (edge,))
        for node in created.get("nodes", []):
            if conn.execute("SELECT 1 FROM edges WHERE source = ? OR target = ?", (node, node)).fetchone():
                kept += 1
            else:
                conn.execute("DELETE FROM nodes WHERE id = ?", (node,))
        for local, revision in created.get("conversations", {}).items():
            current = conn.execute("SELECT revision, trashed FROM conversations WHERE id = ?", (local,)).fetchone()
            touched = (not current or current[0] != revision or conn.execute(
                "SELECT 1 FROM relations WHERE (source_id = ? OR target_id = ?) AND origin = 'owner'",
                (local, local)).fetchone())
            if current and not touched:
                for (blob,) in conn.execute("SELECT blob FROM attachments WHERE conversation_id = ? AND blob IS NOT "
                                            "NULL", (local,)).fetchall():
                    library_blobs.release(conn, blob)
                conn.execute("DELETE FROM source_objects WHERE local_kind = 'conversation' AND local_id = ?", (local,))
                conn.execute("DELETE FROM conversations WHERE id = ?", (local,))
                removed += 1
            elif current:
                kept += 1
        for folder in created.get("folders", {}):
            if not conn.execute("SELECT 1 FROM local_chats WHERE folder = ?", (folder,)).fetchone() and not \
                    conn.execute("SELECT 1 FROM folders WHERE parent_id = ? OR local_parent_id = ?", (folder, folder)).fetchone():
                conn.execute("DELETE FROM source_objects WHERE local_kind = 'folder' AND local_id = ?", (folder,))
                conn.execute("DELETE FROM folders WHERE id = ?", (folder,))
        for project in created.get("projects", {}):
            if not conn.execute("SELECT 1 FROM conversations WHERE project_id = ?", (project,)).fetchone() and not \
                    conn.execute("SELECT 1 FROM folders WHERE project_id = ?", (project,)).fetchone():
                conn.execute("DELETE FROM source_objects WHERE local_kind = 'project' AND local_id = ?", (project,))
                conn.execute("DELETE FROM projects WHERE id = ?", (project,))
        conn.execute("UPDATE restores SET state = 'rolled_back' WHERE id = ?", (restore_id,))
        return {"removed": removed, "kept": kept}
    return lib.write(op, priority=Priority.HIGH, key="restore")
