"""The chat library behind the page: one service object with the HTTP handlers of `/api/library/*`.

The page never sends a path the server reads as history unless the owner chose it for a connection, an
export folder or an archive. Previews (sync plans, export selections, continuation packets) stay on the
server under a token; a confirmation sends the token and the digest the owner saw, so what is applied is
exactly what was reviewed. Long work (apply, refresh, indexing) runs in background threads, one per kind
of job, and reports through `status`. Nothing here calls a model except an approved first send in Open in.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import secrets
import shutil
import threading
import time

from . import (config, library_archive, library_continue, library_crypto, library_exchange, library_export,
               library_graph, library_open, library_organize, library_projects, library_search, library_sync,
               library_tree, library_versions, packages, semantic)
from .library_sources import Cancelled
from .library_store import Library, Priority

TOKEN_TTL = 3600
MAX_TOKENS = 64
RETENTIONS = library_sync.RETENTION


def _take(data: dict, required: str, optional: str = "") -> dict:
    if not isinstance(data, dict):
        raise ValueError("libraryRequest")
    allowed = set(required.split()) | set(optional.split())
    if not set(required.split()) <= set(data) or not set(data) <= allowed:
        raise ValueError("libraryRequest")
    return data


def _ids(value, limit: int = 1000) -> list[str]:
    if not isinstance(value, list) or len(value) > limit or not all(isinstance(v, str) and 0 < len(v) <= 200
                                                                     for v in value):
        raise ValueError("libraryRequest")
    return value


def _folder(value) -> Path:
    path = Path(str(value or "")).expanduser()
    if not path.is_absolute():
        raise ValueError("libraryFolder")
    return path


class JobStop(threading.Event):
    """A job's Stop, and its progress for readers that only pass a checkpoint per item (`check`): each item
    counts, and the count is published at most five times a second."""

    def __init__(self, progress):
        super().__init__()
        self.progress, self.count, self.shown = progress, 0, 0.0
        self.explicit = False  # set once the job reports its own progress (chats of a sync): that one wins

    def tick(self) -> None:
        self.count += 1
        if self.explicit:
            return
        now = time.monotonic()
        if now - self.shown > 0.2:
            self.shown = now
            self.progress(self.count, 0, "", "items")


class LibraryService:
    def __init__(self, room):
        self.room = room
        self._lib: Library | None = None
        self.lock = threading.Lock()
        self.tokens: dict[str, tuple[str, float, object]] = {}
        self.adapters: dict[str, object] = {}
        self.jobs: dict[str, dict] = {}
        self.cancel = threading.Event()
        self._embedder = None
        self._embedder_tried = False
        self._reindex = False
        self._job_cancel: dict[str, threading.Event] = {}

    # -- plumbing ------------------------------------------------------------------------------------

    @property
    def lib(self) -> Library:
        with self.lock:
            if self._lib is None:
                self._lib = Library(demo=bool(config.CFG.get("demo")))
            return self._lib

    def close(self) -> None:
        self.cancel.set()
        with self.lock:
            for stop in self._job_cancel.values():
                stop.set()  # every running job stops at its next checkpoint
        with self.lock:
            if self._lib is not None:
                self._lib.close()
                self._lib = None

    def _keep(self, kind: str, value) -> str:
        now = time.time()
        with self.lock:
            for key in [k for k, (_, t, _) in self.tokens.items() if now - t > TOKEN_TTL]:
                del self.tokens[key]
            while len(self.tokens) >= MAX_TOKENS:
                del self.tokens[min(self.tokens, key=lambda k: self.tokens[k][1])]
            token = secrets.token_hex(16)
            self.tokens[token] = (kind, now, value)
        return token

    def _get(self, kind: str, token) -> object:
        with self.lock:
            item = self.tokens.get(str(token))
        if not item or item[0] != kind:
            raise ValueError("libraryExpired")
        return item[2]

    @property
    def embedder(self):
        """The local model when the semantic component is installed; loaded once, on first use."""
        with self.lock:
            if not self._embedder_tried:
                self._embedder_tried = True
                self._embedder = semantic.load(packages.model_dir())
            return self._embedder

    def _index_all(self, limit: int = 100000, progress=None, cancel=None) -> dict:
        """Text index for everything pending, then vectors when the model is installed. Repeats while a
        sync asked for another pass during this one."""
        readers = self.readers()
        report = {"indexed": 0, "embedded": 0}
        while True:
            with self.lock:
                self._reindex = False
            while report["indexed"] < limit:
                done = library_search.index_pending(
                    self.lib, lambda cid: library_sync.stream(self.lib, cid, readers, cancel), cancel, 200)
                report["indexed"] += done
                if progress:
                    progress(report["indexed"], 0, "", "items")
                if not done:
                    break
            if self.embedder is not None:
                report["embedded"] += library_search.embed_pending(self.lib, self.embedder, cancel,
                                                                   limit=limit).get("encoded", 0)
            with self.lock:
                if not self._reindex:
                    break
        library_search.compact(self.lib)
        # Give the space of a large pass back: the WAL returns to its size limit once nothing reads it.
        self.lib.checkpoint()
        return report

    def _schedule_index(self) -> None:
        """Called after a change that adds searchable text: start indexing, or ask the running job for one
        more pass. Indexing never needs a separate click."""
        try:
            self._job("index", lambda progress, cancel: self._index_all(progress=progress, cancel=cancel), steps=True)
        except ValueError:
            with self.lock:
                self._reindex = True

    def _job(self, kind: str, work, *, steps: bool = False) -> str:
        """Run `work` in a thread. With `steps`, it is called as work(progress, cancel): `progress(done,
        total, label)` shows in status and `cancel` is set by `/api/library/job-cancel`."""
        with self.lock:
            if any(j["kind"] == kind and j["state"] == "running" for j in self.jobs.values()):
                raise ValueError("libraryBusy")
            job = secrets.token_hex(8)
            self.jobs[job] = {"kind": kind, "state": "running", "started": time.time(), "report": None}

        def publish(done, total, label="", unit="bytes"):
            with self.lock:
                self.jobs[job]["progress"] = {"done": done, "total": total, "label": str(label)[:200], "unit": unit}

        def progress(done, total, label="", unit="bytes"):
            stop.explicit = True
            publish(done, total, label, unit)

        stop = JobStop(publish)
        with self.lock:
            self._job_cancel[job] = stop
            if self.cancel.is_set():
                stop.set()

        def run():
            try:
                report = work(progress, stop) if steps else work()
                state = "done"
            except Cancelled:  # the owner pressed Stop: nothing failed, the library stays as it was
                report, state = {"cancelled": True}, "done"
            except Exception as exc:  # reported to the page; the library itself stays consistent
                report, state = {"error": str(exc)[:300]}, "failed"
            with self.lock:
                self.jobs[job].update(state=state, report=report, finished=time.time())
                self._job_cancel.pop(job, None)
        threading.Thread(target=run, daemon=True, name=f"library-{kind}").start()
        return job

    def job_cancel(self, d):
        _take(d, "job")
        with self.lock:
            event = self._job_cancel.get(str(d["job"]))
        if event:
            event.set()
        return {"cancelled": bool(event)}

    # -- optional components ---------------------------------------------------------------------------

    def components(self, q):
        return {"components": packages.status(), "encryption": library_crypto.available(),
                "semantic": self.embedder is not None}

    def component(self, d):
        """Install (download by default, or from a folder the owner chose), remove or roll back."""
        _take(d, "op group", "folder")
        group, op = str(d["group"]), d["op"]
        if op == "install":
            folder = _folder(d["folder"]) if d.get("folder") else None

            def work(progress, cancel):
                try:
                    result = packages.install(group, folder) if folder else packages.fetch(group, progress, cancel)
                except packages.Cancelled:
                    return {"group": group, "cancelled": True}
                if group == "semantic":
                    with self.lock:
                        self._embedder_tried = False  # load the new model on next use
                    self._schedule_index()  # build vectors for what is already indexed
                return result
            return {"job": self._job("component", work, steps=True)}
        if op == "remove":
            return packages.remove(group)
        if op == "rollback":
            return packages.rollback(group)
        raise ValueError("libraryRequest")

    # -- connections ---------------------------------------------------------------------------------

    def _make(self, connector: str, settings: dict):
        from .library_antigravity import AntigravityAdapter
        from .library_claude import ClaudeAdapter
        from .library_codex import CodexAdapter
        from .library_gemini import GeminiAppsAdapter, GeminiCliAdapter
        from .library_native import NativeAdapter
        projects = [p["path"] for p in self.room.projects()]
        if connector == "tablerond":
            return NativeAdapter(projects)
        if connector == "codex":
            return CodexAdapter(settings.get("path") or None)
        if connector == "claude":
            return ClaudeAdapter(settings.get("path") or None)
        if connector == "gemini_cli":
            return GeminiCliAdapter(settings.get("path") or None, known_roots=projects)
        if connector == "gemini_apps":
            return GeminiAppsAdapter(_folder(settings.get("path")))
        if connector == "antigravity":
            profile = settings.get("profile") or "cli"
            return AntigravityAdapter(profile, settings.get("path") or None, executable=shutil.which("agy"))
        raise ValueError("libraryConnector")

    def adapter(self, connection_id: str):
        if connection_id in self.adapters:
            return self.adapters[connection_id]
        with self.lib.read() as conn:
            row = conn.execute("SELECT connector, options, state FROM connections WHERE id = ?",
                               (connection_id,)).fetchone()
        if not row or row[2] != "connected" or row[0] == "archive":
            raise LookupError("libraryDisconnected")
        adapter = self._make(row[0], json.loads(row[1]).get("adapter") or {})
        self.adapters[connection_id] = adapter
        return adapter

    def readers(self) -> dict:
        with self.lib.read() as conn:
            ids = [r[0] for r in conn.execute("SELECT id FROM connections WHERE state = 'connected' AND connector != "
                                              "'archive'")]
        out = {}
        for cid in ids:
            try:
                out[cid] = self.adapter(cid)
            except (LookupError, OSError, ValueError):
                continue
        return out

    def connect(self, d):
        _take(d, "connector", "path profile label retention")
        connector, retention = d["connector"], d.get("retention", "index")
        if retention not in RETENTIONS:
            raise ValueError("libraryRequest")
        settings = {k: str(d[k])[:4096] for k in ("path", "profile") if d.get(k)}
        adapter = self._make(connector, settings)
        cid = library_sync.connect(self.lib, adapter, str(d.get("label") or connector)[:200], retention=retention)

        def op(conn):
            options = json.loads(conn.execute("SELECT options FROM connections WHERE id = ?", (cid,)).fetchone()[0])
            options["adapter"] = settings  # local folders on this computer; the catalogue stays in data/
            conn.execute("UPDATE connections SET options = ? WHERE id = ?", (json.dumps(options), cid))
        self.lib.write(op, priority=Priority.HIGH)
        self.adapters[cid] = adapter
        return {"connection": cid, "probe": adapter.probe()}

    def reconnect(self, d):
        """Resume a disconnected source with its saved settings; reading starts only with a preview."""
        _take(d, "connection", "retention")
        cid = d["connection"]
        retention = d.get("retention")
        if retention is not None and retention not in RETENTIONS:
            raise ValueError("libraryRequest")
        library_sync.reconnect(self.lib, cid, retention)
        self.adapters.pop(cid, None)
        return {"connection": cid, "probe": self.adapter(cid).probe()}

    def disconnect(self, d):
        _take(d, "connection")
        library_sync.disconnect(self.lib, d["connection"])
        self.adapters.pop(d["connection"], None)

    def preview(self, d):
        """The plan of a sync. With `job`, the scan runs as a job with progress and Stop, and its report is the
        plan: a large source takes a while to read."""
        _take(d, "connection", "job")
        adapter = self.adapter(d["connection"])

        def scan(cancel):
            plan = library_sync.preview(self.lib, d["connection"], adapter, cancel)
            token = self._keep("plan", plan)
            return {"token": token, "counts": plan.counts, "projects": plan.projects, "items": plan.items[:500],
                    "problems": plan.discovery.problems[:100], "complete": plan.discovery.complete}
        if d.get("job"):
            return {"job": self._job("scan", lambda progress, cancel: scan(cancel), steps=True)}
        return scan(self.cancel)

    def apply(self, d):
        _take(d, "token projects")
        plan = self._get("plan", d["token"])
        chosen = "all" if d["projects"] == "all" else _ids(d["projects"])
        adapter = self.adapter(plan.connection_id)
        return {"job": self._job("sync", self._then_index(
            lambda progress, cancel: library_sync.apply(self.lib, plan, adapter, chosen, cancel, progress)), steps=True)}

    def _then_index(self, work):
        def run(progress, cancel):
            report = work(progress, cancel)
            self._schedule_index()
            return report
        return run

    def refresh(self, d):
        _take(d, "connection")
        adapter = self.adapter(d["connection"])
        return {"job": self._job("sync", self._then_index(
            lambda progress, cancel: library_sync.refresh(self.lib, d["connection"], adapter, cancel, progress)),
            steps=True)}

    def text_index(self, d):
        """The owner's reversible choice to keep a local text index of a source read in place."""
        _take(d, "connection enabled")
        library_search.set_text_index(self.lib, d["connection"], bool(d["enabled"]))
        if d["enabled"]:
            self._schedule_index()

    def index(self, d):
        _take(d, "", "limit")
        limit = max(1, min(100000, int(d.get("limit") or 100000)))
        try:
            return {"job": self._job("index", lambda progress, cancel: self._index_all(limit, progress, cancel),
                                     steps=True)}
        except ValueError:
            # Already indexing (sync starts it by itself): ask that job for one more pass and follow it.
            with self.lock:
                self._reindex = True
                running = [k for k, j in self.jobs.items() if j["kind"] == "index" and j["state"] == "running"]
            if not running:
                return self.index(d)
            return {"job": running[0]}

    # -- reading -------------------------------------------------------------------------------------

    def status(self, q):
        lib = self.lib
        with lib.read() as conn:
            connections = [{"id": r[0], "connector": r[1], "label": r[2], "state": r[3], "retention": r[4],
                            "text_index": bool(json.loads(r[5]).get("text_index"))}
                           for r in conn.execute("SELECT id, connector, label, state, storage, options FROM "
                                                 "connections ORDER BY created")]
        with self.lock:
            jobs = {k: dict(v) for k, v in self.jobs.items()}
        return {"connections": connections, "counts": library_tree.counts(lib), "jobs": jobs,
                "search": library_search.status(lib), "encryption": library_crypto.available(),
                "semantic": self.embedder is not None, "components": packages.status(),
                "suggestions": len(library_projects.suggestions(lib)), "review": len(library_graph.review_queue(lib))}

    def tree(self, q):
        view = q.get("view", "project")
        archived = q.get("archived") == "1"
        if not q.get("node"):
            return {"nodes": library_tree.roots(self.lib, view, archived=archived)}
        return library_tree.children(self.lib, view, q["node"], int(q.get("offset", 0) or 0), archived=archived)

    def special(self, q):
        return library_tree.special(self.lib, q.get("name", ""), int(q.get("offset", 0) or 0),
                                    project=q.get("project") or None)

    def chat(self, q):
        cid = q.get("id", "")
        info = library_tree.details(self.lib, cid)
        offset = max(0, int(q.get("offset", 0) or 0))
        focus = q.get("message")
        page = None
        try:
            if q.get("revision"):
                messages = library_versions.read_revision(self.lib, cid, int(q["revision"]))
            else:
                page = library_sync.copy_page(self.lib, cid, offset, 200, focus)
                messages = page[0] if page else library_sync.timeline(self.lib, cid, self.readers(), self.cancel)
            problem = None
        except (LookupError, PermissionError, OSError, ValueError) as exc:
            messages, problem = [], str(exc)
        if page:
            messages, total, offset = page
        else:
            if focus:
                # Open at a search hit: the page holding it, with some messages of context before it.
                at = next((i for i, m in enumerate(messages) if m.get("id") == focus), None)
                if at is not None:
                    offset = max(0, at - 20)
            total = len(messages)
            messages = messages[offset:offset + 200]
        return {"details": info, "messages": messages, "total": total, "offset": offset,
                "problem": problem, "revisions": library_versions.revisions(self.lib, cid),
                "path": library_tree.locate(self.lib, q.get("view", "project"), cid)}

    def search(self, q):
        filters = json.loads(q.get("filters") or "{}")
        if not isinstance(filters, dict):
            raise ValueError("libraryRequest")
        return library_search.search(self.lib, q.get("q", ""), mode=q.get("mode", "hybrid"), filters=filters,
                                     embedder=self.embedder,
                                     limit=max(1, min(200, int(q.get("limit", 50) or 50))))

    # -- organizing ----------------------------------------------------------------------------------

    def organize(self, d):
        op = d.get("op") if isinstance(d, dict) else None
        lib = self.lib
        if op == "folder":
            _take(d, "op name", "project parent")
            return {"folder": library_organize.create_folder(lib, str(d["name"]), d.get("project"), d.get("parent"))}
        if op == "rename":
            _take(d, "op kind id", "name")
            return library_organize.rename(lib, d["kind"], d["id"], d.get("name"))
        if op == "move":
            _take(d, "op items", "project folder index")
            items = [(str(k), str(i)) for k, i in d["items"]][:500]
            return library_organize.move(lib, items, d.get("project"), d.get("folder"), d.get("index"))
        if op == "flag":
            _take(d, "op kind ids flag value")
            return library_organize.set_flag(lib, d["kind"], _ids(d["ids"]), d["flag"], bool(d["value"]))
        if op in ("trash", "restore"):
            _take(d, "op", "conversations folders")
            fn = library_organize.trash if op == "trash" else library_organize.restore
            return fn(lib, _ids(d.get("conversations") or []), _ids(d.get("folders") or []))
        if op == "remove-folder":
            _take(d, "op id mode")
            return library_organize.remove_folder(lib, d["id"], d["mode"])
        if op == "undo":
            _take(d, "op", "entry")
            return {"undone": library_organize.undo(lib, d.get("entry"))}
        if op == "empty-trash":
            _take(d, "op")
            return library_organize.empty_trash(lib)
        if op == "hide":
            _take(d, "op id")
            return library_sync.hide(lib, d["id"])
        if op == "link":
            _take(d, "op chat target kind", "anchor")
            return {"relation": library_organize.link(lib, d["chat"], d["target"], d["kind"], d.get("anchor"))}
        raise ValueError("libraryRequest")

    def projects(self, d):
        op = d.get("op") if isinstance(d, dict) else None
        if op == "decide":
            _take(d, "op id accept")
            return library_projects.decide(self.lib, d["id"], bool(d["accept"]))
        if op == "merge":
            _take(d, "op keep absorb")
            return library_projects.merge(self.lib, d["keep"], d["absorb"])
        if op == "map":
            _take(d, "op source", "project")
            return {"project": library_projects.map_source_project(self.lib, d["source"], d.get("project"))}
        raise ValueError("libraryRequest")

    def suggestions(self, q):
        return {"suggestions": library_projects.suggestions(self.lib)}

    def copy(self, d):
        op = d.get("op") if isinstance(d, dict) else None
        if op == "keep":
            _take(d, "op id", "mode")
            return library_sync.keep_copy(self.lib, d["id"], self.readers(), d.get("mode") or "snapshot")
        if op == "drop":
            _take(d, "op id digest")
            return library_sync.drop_copy(self.lib, d["id"], str(d["digest"]))
        if op == "files":
            _take(d, "op id", "names")
            names = _ids(d["names"], 100) if d.get("names") is not None else None
            return library_sync.copy_files(self.lib, d["id"], self.readers(), names)
        raise ValueError("libraryRequest")

    # -- knowledge -----------------------------------------------------------------------------------

    def graph(self, q):
        node = q.get("node") or library_graph.node_for(self.lib, q.get("kind", "conversation"), q.get("ref", ""))
        if not node:
            return {"nodes": [], "edges": [], "more": False}
        return library_graph.neighbourhood(self.lib, node, depth=max(1, min(6, int(q.get("depth", 1) or 1))))

    def review(self, d):
        if not d:
            return {"queue": library_graph.review_queue(self.lib)}
        _take(d, "edge action", "changes")
        return library_graph.review(self.lib, d["edge"], d["action"], changes=d.get("changes"))

    # -- export, archive, restore --------------------------------------------------------------------

    def select(self, d):
        _take(d, "scope", "archived agents ancestors descendants")
        frozen = library_exchange.freeze(self.lib, d["scope"], archived=bool(d.get("archived")),
                                         agents=d.get("agents", True) is not False,
                                         ancestors=bool(d.get("ancestors")), descendants=bool(d.get("descendants")))
        return {"token": self._keep("selection", frozen), "digest": frozen["digest"], "counts": frozen["counts"],
                "skipped": frozen["skipped"][:200]}

    def _frozen(self, d) -> dict:
        frozen = self._get("selection", d["selection"])
        if d.get("digest") != frozen["digest"]:
            raise ValueError("libraryChanged")
        return frozen

    def export(self, d):
        _take(d, "selection digest format folder", "preset files knowledge replacements missing password")
        frozen = self._frozen(d)
        folder = _folder(d["folder"])
        replacements = d.get("replacements") or []
        if not isinstance(replacements, list) or len(replacements) > 50:
            raise ValueError("libraryRequest")
        preset = d.get("preset") or "private"
        readers = self.readers()

        def work():
            bundle = library_exchange.collect(self.lib, frozen, readers, preset=preset, files=bool(d.get("files")),
                                              knowledge=bool(d.get("knowledge")), replacements=replacements,
                                              missing=d.get("missing") or "partial", cancel=self.cancel)
            if d["format"] == "archive":
                receipt = library_archive.write(self.lib, bundle, folder)
                if d.get("password"):
                    source = Path(receipt["path"])
                    sealed = library_crypto.encrypt(source, source.with_suffix(".trenc"),
                                                    str(d["password"]).encode("utf-8"))
                    source.unlink()
                    # The receipt describes the file on disk: the hash of the protected file, not of the
                    # plain archive that was sealed into it.
                    digest = hashlib.sha256()
                    with open(sealed["path"], "rb") as f:
                        for block in iter(lambda: f.read(1 << 20), b""):
                            digest.update(block)
                    receipt = {**receipt, "path": sealed["path"], "bytes": sealed["bytes"], "protected": True,
                               "sha256": digest.hexdigest(), "archive_sha256": receipt.get("sha256")}
                return receipt
            return library_export.export(bundle, d["format"], folder)
        if d["format"] not in library_export.FORMATS + ("archive",):
            raise ValueError("libraryRequest")
        if d.get("password") and not library_crypto.available():
            raise ValueError("libraryEncryption")
        return {"job": self._job("export", work)}

    def inspect(self, d):
        _take(d, "path", "password")
        path = _folder(d["path"])
        if library_crypto.is_encrypted(path):
            if not d.get("password"):
                return {"protected": True}
            opened = self.lib.folder / "staging" / f"{secrets.token_hex(8)}.zip"
            opened.parent.mkdir(parents=True, exist_ok=True)
            try:
                library_crypto.decrypt(path, opened, str(d["password"]).encode("utf-8"))
                return library_archive.inspect(self.lib, opened)
            finally:
                opened.unlink(missing_ok=True)
        return library_archive.inspect(self.lib, path)

    def restore(self, d):
        _take(d, "stage", "projects conflicts knowledge proposals")
        return library_archive.restore(self.lib, str(d["stage"]), projects=d.get("projects") or None,
                                       conflicts=d.get("conflicts") or None, knowledge=d.get("knowledge", True) is not False,
                                       proposals=bool(d.get("proposals")))

    def rollback(self, d):
        _take(d, "restore")
        return library_archive.rollback(self.lib, d["restore"])

    # -- continue, Team, Open in ---------------------------------------------------------------------

    def packet(self, d):
        _take(d, "selection digest", "next decisions questions order brief preset replacements rules limits")
        frozen = self._frozen(d)
        packet = library_continue.packet(self.lib, frozen, self.readers(), next_request=str(d.get("next") or "")[:20000],
                                         decisions=_ids(d.get("decisions") or [], 200),
                                         questions=_ids(d.get("questions") or [], 200),
                                         order=_ids(d["order"]) if d.get("order") is not None else None,
                                         preset=d.get("preset") or "handoff", brief=str(d.get("brief") or "")[:20000],
                                         replacements=d.get("replacements") or [])
        size = library_continue.measure(packet, rules=str(d.get("rules") or ""), limits=d.get("limits") or None)
        return {"token": self._keep("packet", packet), "digest": packet["digest"], "size": size,
                "text": library_continue.render(packet), "outline": library_continue.outline(packet),
                "threads": [{k: t[k] for k in ("conversation", "title", "source", "complete")} | {
                    "messages": len(t["messages"])} for t in packet["threads"]], "gaps": packet["gaps"]}

    def _packet(self, d) -> dict:
        packet = self._get("packet", d["packet"])
        if d.get("digest") != packet["digest"]:
            raise ValueError("libraryChanged")
        return packet

    def continue_here(self, d):
        _take(d, "packet digest project members", "title first mode roles budget lang")
        packet = self._packet(d)
        members = d["members"]
        return library_continue.continue_here(self.room, self.lib, packet, str(d["project"]), title=d.get("title"),
                                              members=members, first=d.get("first") or members[0],
                                              mode=d.get("mode") or "discuss", roles=d.get("roles"),
                                              budget=d.get("budget"), lang=d.get("lang") or "en")

    def team_input(self, selection) -> list[dict]:
        """Library items for a Team brief: `{"packet", "digest"}` from a reviewed packet preview."""
        if selection is None:
            return []
        _take(selection, "packet digest")
        return library_continue.team_selected(self.lib, self._packet(selection))

    def _exe(self, destination: str) -> str | None:
        if destination in ("codex", "claude"):
            from .clis import AGENT_INFO
            return (AGENT_INFO.get(destination) or {}).get("exe")
        if destination == "gemini":
            return shutil.which("gemini")
        if destination == "antigravity":
            return shutil.which("agy")
        return None

    def _workspace(self, conversations: list[str], cwd) -> Path:
        if cwd:
            path = _folder(cwd)
        else:
            with self.lib.read() as conn:
                row = conn.execute("SELECT r.display_path FROM roots r JOIN conversations c ON c.project_id = "
                                   "r.project_id WHERE c.id = ? ORDER BY r.position LIMIT 1",
                                   (conversations[0],)).fetchone() if conversations else None
            path = Path(row[0]) if row else Path.home()
        if not path.is_dir():
            raise ValueError("libraryFolder")
        return path

    def open_options(self, d):
        _take(d, "conversations destination")
        conversations = _ids(d["conversations"], 100)
        caps = library_open.probe(d["destination"], self._exe(d["destination"]))
        return {"options": library_open.options(self.lib, conversations, d["destination"], caps),
                "desktop": library_open.environment_ok()}

    def open_prepare(self, d):
        _take(d, "conversations destination result", "packet digest native")
        conversations = _ids(d["conversations"], 100)
        packet = self._packet(d) if d["result"] == "context" else None
        native = None
        if d["result"] != "context":
            caps = library_open.probe(d["destination"], self._exe(d["destination"]))
            choice = next(o for o in library_open.options(self.lib, conversations, d["destination"], caps)
                          if o["result"] == d["result"])
            if not choice["available"]:
                raise ValueError(choice["reason"])
            native = choice["native"]
        return library_open.prepare(self.lib, d["destination"], d["result"], conversations, packet=packet,
                                    native=native)

    def open_launch(self, d):
        _take(d, "launch", "cwd")
        current = library_open.get(self.lib, d["launch"])
        exe = self._exe(current["destination"]) or ""
        if not exe and current["destination"] != "gemini-apps":
            raise ValueError("libraryClient")
        return library_open.open_launch(self.lib, d["launch"], exe,
                                        self._workspace(current["conversations"], d.get("cwd")))

    def open_send(self, d):
        _take(d, "launch packet digest approved", "cwd")
        current = library_open.get(self.lib, d["launch"])
        packet = self._packet(d)
        exe = self._exe(current["destination"])
        if not exe:
            raise ValueError("libraryClient")
        return library_open.send(self.lib, d["launch"], exe, self._workspace(current["conversations"], d.get("cwd")),
                                 packet, approved_digest=str(d["approved"]))

    def open_step(self, d):
        _take(d, "launch action", "native")
        if d["action"] == "confirm":
            return library_open.confirm_open(self.lib, d["launch"])
        if d["action"] == "cancel":
            return library_open.cancel(self.lib, d["launch"])
        if d["action"] == "reconcile":
            return library_open.reconcile(self.lib, d["launch"], d.get("native"))
        raise ValueError("libraryRequest")

    def packet_text(self, q):
        """The rendered packet for an explicit Copy click in the page (never copied automatically)."""
        packet = self._get("packet", q.get("packet"))
        if q.get("digest") != packet["digest"]:
            raise ValueError("libraryChanged")
        return {"text": library_continue.render(packet)}

    # -- routes --------------------------------------------------------------------------------------

    def routes(self) -> tuple[dict, dict]:
        get = {"/api/library/status": self.status, "/api/library/tree": self.tree,
               "/api/library/special": self.special, "/api/library/chat": self.chat,
               "/api/library/search": self.search, "/api/library/suggestions": self.suggestions,
               "/api/library/graph": self.graph, "/api/library/packet-text": self.packet_text,
               "/api/library/review": lambda q: self.review(None), "/api/library/components": self.components}
        post = {"/api/library/connect": self.connect, "/api/library/disconnect": self.disconnect,
                "/api/library/preview": self.preview, "/api/library/apply": self.apply,
                "/api/library/refresh": self.refresh, "/api/library/index": self.index,
                "/api/library/text-index": self.text_index, "/api/library/component": self.component,
                "/api/library/job-cancel": self.job_cancel, "/api/library/reconnect": self.reconnect,
                "/api/library/organize": self.organize, "/api/library/projects": self.projects,
                "/api/library/copy": self.copy, "/api/library/review": self.review,
                "/api/library/select": self.select, "/api/library/export": self.export,
                "/api/library/inspect": self.inspect, "/api/library/restore": self.restore,
                "/api/library/rollback": self.rollback, "/api/library/packet": self.packet,
                "/api/library/continue": self.continue_here, "/api/library/open-options": self.open_options,
                "/api/library/open-prepare": self.open_prepare, "/api/library/open": self.open_launch,
                "/api/library/open-send": self.open_send, "/api/library/open-step": self.open_step}
        return ({k: _answer(v) for k, v in get.items()}, {k: _answer(v) for k, v in post.items()})


def _answer(handler):
    """A missing source, a refused permission or a missing package is the owner's to resolve: answer 4xx."""
    def wrapped(data):
        try:
            return handler(data)
        except (LookupError, PermissionError, library_crypto.Unavailable, library_crypto.DecryptError) as exc:
            raise ValueError(str(exc) or type(exc).__name__) from exc
        except OSError as exc:
            raise ValueError(exc.strerror or str(exc)) from exc
    return wrapped
