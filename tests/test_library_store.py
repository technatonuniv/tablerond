"""Library catalogue: schema, single writer, priorities, recovery and backups (docs/CHAT_EXCHANGE.md §12)."""
from pathlib import Path
import sqlite3
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from tablerond import config, library_schema, library_store
from tablerond.library_store import Busy, Library, Priority, new_id
from tablerond.library_writer import Conflict, QueueFull, WriterHalted, expect_revision


def add_project(name="p"):
    def op(conn):
        pid = new_id()
        conn.execute("INSERT INTO projects(id, name, created, updated) VALUES (?, ?, ?, ?)",
                     (pid, name, time.time(), time.time()))
        return pid
    return op


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.root = Path(self.tmp.name).resolve()
        self.saved = config.SETTINGS_PATH, dict(config.CFG)
        config.SETTINGS_PATH = self.root / "data" / "settings.json"
        config.CFG.clear()
        self.libs = []

    def open(self, **options):
        lib = Library(**options)
        self.libs.append(lib)
        return lib

    def tearDown(self):
        for lib in self.libs:
            lib.close()
        config.SETTINGS_PATH = self.saved[0]
        config.CFG.clear()
        config.CFG.update(self.saved[1])
        self.tmp.cleanup()

    def gate(self, lib):
        """Occupy the writer thread until the returned event is set."""
        entered, release = threading.Event(), threading.Event()

        def hold(conn):
            entered.set()
            release.wait(10)
        future = lib.submit(hold, priority=Priority.CRITICAL)
        self.assertTrue(entered.wait(5))
        return release, future


class Storage(Base):
    def test_schema_and_separate_demo_catalogue(self):
        lib = self.open()
        self.assertEqual(lib.path, self.root / "data" / "library" / "live" / "catalog.sqlite")
        with lib.read() as conn:
            self.assertEqual(library_schema.version(conn), library_schema.SCHEMA_VERSION)
            self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0], "wal")
            self.assertEqual(conn.execute("PRAGMA foreign_keys").fetchone()[0], 1)
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("DELETE FROM projects")  # readers are query-only
        demo = self.open(demo=True)
        self.assertEqual(demo.folder.name, "demo")
        lib.write(add_project())
        with demo.read() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM projects").fetchone()[0], 0)

    def test_single_writer_and_read_only_view(self):
        lib = self.open()
        lib.write(add_project())
        with self.assertRaises(Busy):
            Library()
        view = self.open(writable=False)
        self.assertTrue(view.read_only)
        with self.assertRaises(PermissionError):
            view.write(add_project())
        with view.read() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM projects").fetchone()[0], 1)
        lib.close()
        again = self.open()  # the lock is released with the handle, as after a crash
        self.assertFalse(again.read_only)

    def test_read_only_view_needs_an_existing_catalogue(self):
        with self.assertRaises(FileNotFoundError):
            Library(writable=False)

    def test_constraints(self):
        lib = self.open()
        bad = lambda conn: conn.execute("INSERT INTO connections(id, connector, profile_ns, label, created, updated)"
                                        " VALUES ('c', 'nowhere', 'x', 'x', 0, 0)")
        with self.assertRaises(sqlite3.IntegrityError):
            lib.write(bad)
        orphan = lambda conn: conn.execute("INSERT INTO roots(id, project_id, display_path) VALUES ('r', 'none', '/')")
        with self.assertRaises(sqlite3.IntegrityError):
            lib.write(orphan)


class Writing(Base):
    def test_idempotent_retry_returns_first_result(self):
        lib = self.open()
        first = lib.write(add_project(), idem="create-1")
        self.assertEqual(lib.write(add_project(), idem="create-1"), first)
        with lib.read() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM projects").fetchone()[0], 1)

    def test_failed_operation_does_not_affect_its_batch(self):
        lib = self.open()
        release, held = self.gate(lib)
        good = [lib.submit(add_project(str(i)), priority=Priority.BACKGROUND) for i in range(3)]
        bad = lib.submit(lambda conn: 1 / 0, priority=Priority.BACKGROUND)
        later = lib.submit(add_project("later"), priority=Priority.BACKGROUND)
        release.set()
        for future in good + [later]:
            future.result(5)
        with self.assertRaises(ZeroDivisionError):
            bad.result(5)
        with lib.read() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM projects").fetchone()[0], 4)

    def test_expected_revision(self):
        lib = self.open()
        pid = lib.write(add_project())
        lib.write(lambda conn: expect_revision(conn, "projects", pid, 1))
        with self.assertRaises(Conflict):
            lib.write(lambda conn: expect_revision(conn, "projects", pid, 1))

    def test_critical_first_and_per_object_order(self):
        lib = self.open()
        release, held = self.gate(lib)
        order = []
        mark = lambda name: (lambda conn: order.append(name))
        lib.submit(mark("bg-a1"), priority=Priority.BACKGROUND, key="a")
        lib.submit(mark("normal"), priority=Priority.NORMAL)
        lib.submit(mark("high-a2"), priority=Priority.HIGH, key="a")  # must not pass bg-a1 on the same object
        lib.submit(mark("bg-b"), priority=Priority.BACKGROUND, key="b")
        last = lib.submit(mark("critical"), priority=Priority.CRITICAL)
        release.set()
        last.result(5)
        lib.write(lambda conn: None, priority=Priority.BACKGROUND)
        self.assertEqual(order[0], "critical")
        self.assertLess(order.index("bg-a1"), order.index("high-a2"))
        self.assertLess(order.index("bg-a1"), order.index("normal"))  # lifted by the urgent successor
        self.assertEqual(order[-1], "bg-b")
        self.assertGreaterEqual(lib.writer.stats()["promoted"], 1)

    def test_background_is_not_starved(self):
        lib = self.open(max_wait=0.05)
        release, held = self.gate(lib)
        order = []
        lib.submit(lambda conn: order.append("bg"), priority=Priority.BACKGROUND)
        time.sleep(0.1)
        futures = [lib.submit(lambda conn, i=i: order.append(i), priority=Priority.HIGH) for i in range(20)]
        release.set()
        for future in futures:
            future.result(5)
        self.assertEqual(order[0], "bg")

    def test_capacity_reserved_for_critical_work(self):
        lib = self.open(max_queue=8, critical_reserve=2, background_limit=4)
        release, held = self.gate(lib)
        for _ in range(4):
            lib.submit(lambda conn: None, priority=Priority.BACKGROUND)
        with self.assertRaises(QueueFull):
            lib.submit(lambda conn: None, priority=Priority.BACKGROUND, timeout=0.05)
        lib.submit(lambda conn: None, priority=Priority.NORMAL)
        with self.assertRaises(QueueFull):
            lib.submit(lambda conn: None, priority=Priority.HIGH, timeout=0.05)
        urgent = [lib.submit(lambda conn: None, priority=Priority.CRITICAL, timeout=0.05) for _ in range(2)]
        self.assertGreaterEqual(lib.writer.stats()["throttled"], 2)
        release.set()
        for future in urgent:
            future.result(5)

    def test_coalesced_background_work(self):
        lib = self.open()
        release, held = self.gate(lib)
        calls = []
        first = lib.submit(lambda conn: calls.append(1) or 1, priority=Priority.BACKGROUND, coalesce="index:x")
        second = lib.submit(lambda conn: calls.append(2) or 2, priority=Priority.BACKGROUND, coalesce="index:x")
        self.assertIs(first, second)
        release.set()
        self.assertEqual(first.result(5), 2)
        self.assertEqual(calls, [2])
        with self.assertRaises(ValueError):
            lib.submit(lambda conn: None, priority=Priority.HIGH, coalesce="index:x")

    def test_storage_failure_halts_without_losing_committed_work(self):
        lib = self.open()
        lib.write(add_project("kept"))
        release, held = self.gate(lib)

        def full(conn):
            raise sqlite3.OperationalError("database or disk is full")
        failing = lib.submit(full, priority=Priority.HIGH)
        queued = lib.submit(add_project("queued"), priority=Priority.NORMAL)
        release.set()
        for future in (failing, queued):
            with self.assertRaises(WriterHalted):
                future.result(5)
        with self.assertRaises(WriterHalted):
            lib.submit(add_project())
        self.assertIn("disk is full", lib.writer.stats()["halted"])
        with lib.read() as conn:
            self.assertEqual([r[0] for r in conn.execute("SELECT name FROM projects")], ["kept"])

    def test_eight_producers_320_writes_survive_restart(self):
        priorities = list(Priority)
        for run in range(5):
            with self.subTest(run=run):
                folder = self.root / f"run{run}"
                lib = Library(folder, max_wait=0.2)
                lib.write(lambda conn: conn.execute("CREATE TABLE log (producer INTEGER, n INTEGER, p INTEGER)"))
                errors = []

                def produce(producer):
                    try:
                        futures = []
                        for n in range(40):
                            p = priorities[(producer + n) % 4]
                            futures.append(lib.submit(
                                lambda conn, n=n, p=p: conn.execute("INSERT INTO log VALUES (?, ?, ?)",
                                                                    (producer, n, int(p))),
                                priority=p, key=f"producer-{producer}"))
                        for future in futures:
                            future.result(30)
                    except BaseException as exc:  # reported below; a thread cannot fail the test itself
                        errors.append(exc)
                threads = [threading.Thread(target=produce, args=(i,)) for i in range(8)]
                for thread in threads:
                    thread.start()
                for thread in threads:
                    thread.join(60)
                self.assertEqual(errors, [])
                stats = lib.writer.stats()
                self.assertTrue(lib.close())
                self.assertEqual(stats["committed"], 321)
                again = Library(folder)
                try:
                    with again.read() as conn:
                        rows = conn.execute("SELECT producer, n FROM log ORDER BY rowid").fetchall()
                finally:
                    again.close()
                self.assertEqual(len(rows), 320)
                for producer in range(8):  # per-object causal order holds across priorities
                    self.assertEqual([n for p, n in rows if p == producer], list(range(40)))


class Recovery(Base):
    def test_newer_schema_is_refused(self):
        lib = self.open()
        lib.write(lambda conn: None)
        lib.close()
        conn = sqlite3.connect(lib.path)
        conn.execute(f"PRAGMA user_version = {library_schema.SCHEMA_VERSION + 1}")
        conn.close()
        with self.assertRaises(library_schema.Incompatible):
            Library()
        with self.assertRaises(library_schema.Incompatible):
            Library(writable=False)

    def test_migration_copies_first_and_failure_keeps_previous_version(self):
        lib = self.open()
        lib.write(add_project("before"))
        lib.close()
        base = library_schema.SCHEMA_VERSION
        broken = library_schema.MIGRATIONS + ("CREATE TABLE extra (x); CREATE TABLE projects (y);",)
        with patch.object(library_schema, "MIGRATIONS", broken), \
                patch.object(library_schema, "SCHEMA_VERSION", len(broken)):
            with self.assertRaises(sqlite3.OperationalError):
                Library()
        view = self.open(writable=False)
        with view.read() as conn:
            self.assertEqual(library_schema.version(conn), base)
            self.assertIsNone(conn.execute("SELECT 1 FROM sqlite_master WHERE name = 'extra'").fetchone())
        view.close()
        good = library_schema.MIGRATIONS + ("CREATE TABLE extra (x);",)
        with patch.object(library_schema, "MIGRATIONS", good), patch.object(library_schema, "SCHEMA_VERSION", len(good)):
            upgraded = self.open()
            self.assertIsNotNone(upgraded.recovery_copy)
            copy = sqlite3.connect(upgraded.recovery_copy)
            self.assertEqual(copy.execute("SELECT name FROM projects").fetchall(), [("before",)])
            self.assertEqual(library_schema.version(copy), base)
            copy.close()

    def test_a_first_catalogue_with_text_copies_in_its_index_is_compacted(self):
        from tablerond import library_search
        with patch.object(library_schema, "MIGRATIONS", library_schema.MIGRATIONS[:1]), \
                patch.object(library_schema, "SCHEMA_VERSION", 1):
            old = self.open()
            old.write(add_project("kept"))

            def fragment(conn):
                conn.execute("INSERT INTO conversations(id, origin, title) VALUES ('c1', 'tablerond', 'T')")
                conn.execute("INSERT INTO fragments(conversation_id, kind, start, end, text, norm, digest) VALUES "
                             "('c1', 'title', 0, 1, 'T', 't', 'd')")
                conn.execute("CREATE VIRTUAL TABLE fragments_words USING fts5(norm, content='fragments', "
                             "content_rowid='id')")
                conn.execute("INSERT INTO index_state VALUES ('c1', 'r', 'd', 1, 0)")
            old.write(fragment)
            old.close()
        library_search._ENSURED.clear()
        lib = self.open()
        self.assertIsNotNone(lib.recovery_copy)
        with lib.read() as conn:
            columns = [r[1] for r in conn.execute("PRAGMA table_info(fragments)")]
            self.assertIn("body", columns)
            self.assertNotIn("norm", columns)
            self.assertEqual(conn.execute("SELECT count(*) FROM index_state").fetchone()[0], 0)  # reindexed
            self.assertEqual(conn.execute("SELECT name FROM projects").fetchall(), [("kept",)])
        self.assertTrue(library_search.ensure(lib)["fts5"])

    def test_interrupted_jobs_are_reconciled_not_replayed(self):
        lib = self.open()

        def jobs(conn):
            for jid, resumable in (("resume", 1), ("paid", 0)):
                conn.execute("INSERT INTO jobs(id, kind, state, resumable, created, updated) "
                             "VALUES (?, 'sync', 'running', ?, 0, 0)", (jid, resumable))
        lib.write(jobs)
        lib.close()
        again = self.open()
        self.assertEqual(again.reconciled["resumed"], 1)
        with again.read() as conn:
            states = dict(conn.execute("SELECT id, state FROM jobs"))
        self.assertEqual(states, {"resume": "queued", "paid": "unknown"})

    def test_backup_is_verified_and_tampering_detected(self):
        lib = self.open()
        lib.write(add_project("saved"))
        target = self.root / "backup"
        manifest = library_store.backup(lib, target)
        self.assertEqual(manifest["schema"], library_schema.SCHEMA_VERSION)
        self.assertEqual(library_store.verify_backup(target)["files"], manifest["files"])
        with self.assertRaises(FileExistsError):
            library_store.backup(lib, target)
        with (target / "catalog.sqlite").open("r+b") as stream:
            stream.seek(200)
            stream.write(b"\xff")
        with self.assertRaises(ValueError):
            library_store.verify_backup(target)


if __name__ == "__main__":
    unittest.main()
