"""Tablerond's own chats in the library: discovery, preview, confirm, refresh, hide and reading (§3, §4.5)."""
import json
import threading

from library_fixtures import native_chat, native_project
from test_library_store import Base
from tablerond import config, library_sync
from tablerond.library_native import NativeAdapter
from tablerond.library_sources import Cancelled


class Native(Base):
    def setUp(self):
        super().setUp()
        self.project = native_project(self.root)
        self.adapter = NativeAdapter([self.project])
        self.lib = self.open()

    def snapshot(self):
        before = {p: p.read_bytes() for p in self.project.rglob("*") if p.is_file()}
        return before

    def test_discovery_reads_without_writing(self):
        before = self.snapshot()
        found = self.adapter.discover()
        self.assertEqual(self.snapshot(), before)
        self.assertEqual([p.name for p in found.projects], ["alpha"])
        by_name = {c.native_id: c for c in found.chats}
        self.assertEqual(set(by_name), {"20260101-100000", "20260102-100000", "20260103-100000"})  # no .trash
        self.assertEqual(by_name["20260103-100000"].availability, "unavailable")
        self.assertEqual(len(found.problems), 1)
        self.assertEqual(by_name["20260102-100000"].kind, "fork")
        [fork] = found.relations
        self.assertEqual((fork.kind, fork.chat, fork.target, fork.anchor), ("fork_of", "20260102-100000",
                                                                            "20260101-100000", "1"))
        self.assertEqual(fork.target_scope, by_name["20260101-100000"].scope)
        messages = list(self.adapter.read(by_name["20260101-100000"]))
        self.assertEqual([m.role for m in messages], ["user", "assistant", "assistant"])
        self.assertEqual(messages[0].attachments[0].status, "local")
        self.assertEqual(self.adapter.probe()["capabilities"]["read_text"]["available"], True)

    def test_preview_changes_nothing_and_apply_needs_selection(self):
        cid = library_sync.connect(self.lib, self.adapter, "This installation")
        plan = library_sync.preview(self.lib, cid, self.adapter)
        self.assertEqual(plan.counts, {"add": 3, "problems": 1})
        self.assertFalse(plan.projects[0]["selected"])
        with self.lib.read() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM conversations").fetchone()[0], 0)
        with self.assertRaises(ValueError):
            library_sync.apply(self.lib, plan, self.adapter, ["not-in-preview"])
        report = library_sync.apply(self.lib, plan, self.adapter, [plan.projects[0]["native_id"]])
        self.assertEqual((report["added"], report["state"]), (3, "partial"))
        with self.lib.read() as conn:
            rows = dict(conn.execute("SELECT title, availability FROM conversations"))
            self.assertEqual(rows["Storage design"], "readable")
            self.assertEqual(rows["20260103-100000"], "unavailable")  # stays visible with a reason
            # Index in place: no message text is retained by default.
            self.assertEqual(conn.execute("SELECT count(*) FROM messages").fetchone()[0], 0)
            [(status, target)] = conn.execute("SELECT status, target_id FROM relations").fetchall()
            self.assertEqual(status, "resolved")
            self.assertEqual(conn.execute("SELECT count(*) FROM projects").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT state FROM jobs").fetchone()[0], "partial")

    def apply_all(self, retention="index"):
        cid = library_sync.connect(self.lib, self.adapter, "This installation", retention=retention)
        plan = library_sync.preview(self.lib, cid, self.adapter)
        library_sync.apply(self.lib, plan, self.adapter, [p["native_id"] for p in plan.projects])
        return cid

    def conversation(self, title):
        with self.lib.read() as conn:
            return conn.execute("SELECT id FROM conversations WHERE title = ?", (title,)).fetchone()[0]

    def test_refresh_is_stable_and_tracks_changes(self):
        cid = self.apply_all()
        again = library_sync.refresh(self.lib, cid, self.adapter)
        self.assertEqual((again["added"], again["updated"], again["unchanged"]), (0, 0, 3))
        native_chat(self.project, "20260104-100000", "New chat", [("owner", "FACT-NEW")])
        path = config.chat_root(self.project) / "20260101-100000" / "chat.json"
        state = json.loads(path.read_text(encoding="utf-8"))
        state["title"] = "Storage design v2"
        path.write_text(json.dumps(state), encoding="utf-8")
        report = library_sync.refresh(self.lib, cid, self.adapter)
        self.assertEqual((report["added"], report["updated"]), (1, 1))
        with self.lib.read() as conn:
            titles = {r[0] for r in conn.execute("SELECT title FROM conversations")}
            self.assertIn("Storage design v2", titles)
            self.assertEqual(conn.execute("SELECT count(*) FROM conversations").fetchone()[0], 4)

    def test_deleted_source_is_marked_missing_never_erased(self):
        cid = self.apply_all("snapshot")
        kept = self.conversation("Storage design")
        fork = self.conversation("Storage design (fork)")
        for name in ("20260101-100000", "20260102-100000"):
            folder = config.chat_root(self.project) / name
            for child in sorted(folder.rglob("*"), reverse=True):
                child.unlink() if child.is_file() else child.rmdir()
            folder.rmdir()
        report = library_sync.refresh(self.lib, cid, self.adapter)
        self.assertEqual(report["missing"], 2)
        timeline = library_sync.timeline(self.lib, kept, {})
        self.assertIn("FACT-STORE-1", timeline[0]["text"])  # the retained copy stays readable
        with self.lib.read() as conn:
            self.assertEqual(conn.execute("SELECT availability FROM conversations WHERE id = ?", (fork,)).fetchone()[0],
                             "readable")
            self.assertEqual(conn.execute("SELECT count(*) FROM source_objects WHERE state = 'missing'").fetchone()[0], 2)

    def test_incomplete_scan_does_not_infer_deletions(self):
        cid = self.apply_all()
        other = self.root / "gone"
        other.mkdir()
        adapter = NativeAdapter([self.project, other])
        other.rmdir()
        plan = library_sync.preview(self.lib, cid, adapter)
        self.assertFalse(plan.discovery.complete)
        self.assertNotIn("missing", plan.counts)

    def test_snapshot_reads_offline_and_index_streams_from_source(self):
        cid = self.apply_all()
        chat = self.conversation("Storage design")
        texts = [m["text"] for m in library_sync.timeline(self.lib, chat, {cid: self.adapter})]
        self.assertEqual(texts[0], "Which store? FACT-STORE-1")
        library_sync.disconnect(self.lib, cid)
        with self.assertRaises(PermissionError):
            library_sync.timeline(self.lib, chat, {cid: self.adapter})
        with self.assertRaises(PermissionError):
            library_sync.refresh(self.lib, cid, self.adapter)

    def test_hidden_chat_is_not_resurrected(self):
        cid = self.apply_all()
        chat = self.conversation("Storage design")
        library_sync.hide(self.lib, chat)
        plan = library_sync.preview(self.lib, cid, self.adapter)
        self.assertEqual(plan.counts.get("skipped"), 1)
        library_sync.refresh(self.lib, cid, self.adapter)
        with self.lib.read() as conn:
            self.assertIsNotNone(conn.execute("SELECT trashed FROM conversations WHERE id = ?", (chat,)).fetchone()[0])

    def test_fork_parent_outside_selection_is_unresolved_then_reattached(self):
        other = self.root / "beta"
        other.mkdir()
        native_chat(other, "20260105-100000", "Beta fork", [("owner", "x")],
                    forked_from={"chat": f"{config.project_id(self.project)}/20260101-100000", "id": 0})
        adapter = NativeAdapter([self.project, other])
        cid = library_sync.connect(self.lib, adapter, "Both")
        plan = library_sync.preview(self.lib, cid, adapter)
        beta = next(p["native_id"] for p in plan.projects if p["name"] == "beta")
        alpha = next(p["native_id"] for p in plan.projects if p["name"] == "alpha")
        library_sync.apply(self.lib, plan, adapter, [beta])
        with self.lib.read() as conn:
            self.assertEqual(conn.execute("SELECT status FROM relations").fetchone()[0], "unresolved")
        plan = library_sync.preview(self.lib, cid, adapter)
        library_sync.apply(self.lib, plan, adapter, [alpha])
        with self.lib.read() as conn:
            rows = conn.execute("SELECT status, count(*) FROM relations GROUP BY status").fetchall()
        self.assertEqual(rows, [("resolved", 2)])

    def test_cancel_keeps_committed_units(self):
        cid = library_sync.connect(self.lib, self.adapter, "x")
        plan = library_sync.preview(self.lib, cid, self.adapter)
        cancel = threading.Event()
        cancel.set()
        report = library_sync.apply(self.lib, plan, self.adapter, [plan.projects[0]["native_id"]], cancel)
        self.assertTrue(report["cancelled"])
        with self.lib.read() as conn:
            self.assertEqual(conn.execute("SELECT state FROM jobs").fetchone()[0], "cancelled")
        with self.assertRaises(Cancelled):
            self.adapter.discover(cancel)
        later = library_sync.apply(self.lib, library_sync.preview(self.lib, cid, self.adapter), self.adapter,
                                   [plan.projects[0]["native_id"]])
        self.assertEqual(later["added"], 3)
