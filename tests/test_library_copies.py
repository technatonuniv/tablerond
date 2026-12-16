"""Retained copies: snapshot, mirror with version history, promotion, explicit drop and file bytes (§3, §6)."""
from dataclasses import dataclass, field

from test_library_organize import Fake, root
from test_library_store import Base
from tablerond import library_blobs as blobs, library_sync, library_versions
from tablerond.library_sources import SourceAttachment, SourceChat, SourceMessage, SourceProject


@dataclass
class Versions(Fake):
    """A source whose text and files the test changes between refreshes."""
    text: dict = field(default_factory=dict)
    files: dict = field(default_factory=dict)

    def read(self, chat, cancel=None):
        yield SourceMessage("q", 0, "Question", author="owner", role="user",
                            attachments=(SourceAttachment("notes.txt", "local", source="notes.txt"),))
        yield SourceMessage("a", 1, self.text.get(chat.native_id, "First answer"), author="codex", role="assistant")

    def open_attachment(self, chat, source):
        if source not in self.files:
            raise LookupError("not available")
        return self.files[source]


class Copies(Base):
    def setUp(self):
        super().setUp()
        self.lib = self.open()
        work = self.root / "work"
        work.mkdir()
        self.notes = self.root / "notes.txt"
        self.notes.write_bytes(b"file bytes")
        self.src = Versions("codex", "c1", [SourceProject("p", "work", (root(work),))],
                            [SourceChat("one", "p", "One", revision="1")], files={"notes.txt": self.notes})

    def sync(self, retention):
        self.cid = library_sync.connect(self.lib, self.src, "Codex", retention=retention)
        library_sync.apply(self.lib, library_sync.preview(self.lib, self.cid, self.src), self.src, "all")
        with self.lib.read() as conn:
            self.conv = conn.execute("SELECT local_id FROM source_objects WHERE kind = 'chat'").fetchone()[0]

    def change(self, text, revision):
        self.src.text = {"one": text}
        self.src.chats = [SourceChat("one", "p", "One", revision=revision)]
        library_sync.refresh(self.lib, self.cid, self.src)

    def answer(self):
        return library_sync.timeline(self.lib, self.conv, {})[1]["text"]

    def test_snapshot_stays_fixed_and_mirror_keeps_versions(self):
        self.sync("snapshot")
        self.change("Second answer", "2")
        self.assertEqual(self.answer(), "First answer")  # a snapshot is fixed
        library_sync.keep_copy(self.lib, self.conv, {self.cid: self.src}, "mirror")
        self.assertEqual(self.answer(), "Second answer")
        self.change("Third answer", "3")
        self.assertEqual(self.answer(), "Third answer")
        history = library_versions.revisions(self.lib, self.conv)
        self.assertEqual([r["revision"] for r in history], [1, 2, 3])
        self.assertEqual(library_versions.read_revision(self.lib, self.conv, 1)[1]["text"], "First answer")
        # The source disappears: the mirror keeps every version and stays readable.
        self.src.chats = []
        library_sync.refresh(self.lib, self.cid, self.src)
        with self.lib.read() as conn:
            self.assertEqual(conn.execute("SELECT availability, retention FROM conversations").fetchone(),
                             ("readable", "mirror"))
        self.assertEqual(self.answer(), "Third answer")

    def test_promote_index_and_drop_explicitly(self):
        self.sync("index")
        with self.assertRaises(LookupError):
            library_sync.keep_copy(self.lib, self.conv, {})  # no reader: nothing to keep
        library_sync.keep_copy(self.lib, self.conv, {self.cid: self.src})
        with self.lib.read() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM conversations").fetchone()[0], 1)  # same identity
            number, digest = library_versions.current(conn, self.conv)
        self.assertEqual(number, 1)
        with self.assertRaises(ValueError):
            library_sync.drop_copy(self.lib, self.conv, "not the reviewed digest")
        library_sync.drop_copy(self.lib, self.conv, digest)
        with self.lib.read() as conn:
            self.assertEqual(conn.execute("SELECT retention, (SELECT count(*) FROM messages) FROM conversations")
                             .fetchone(), ("index", 0))

    def test_drop_refused_when_source_is_gone(self):
        self.sync("snapshot")
        with self.lib.read() as conn:
            digest = library_versions.current(conn, self.conv)[1]
        library_sync.disconnect(self.lib, self.cid)
        with self.assertRaises(PermissionError):
            library_sync.drop_copy(self.lib, self.conv, digest)

    def test_files_are_copied_on_request_and_follow_versions(self):
        self.sync("mirror")
        with self.lib.read() as conn:
            self.assertEqual(conn.execute("SELECT status, blob FROM attachments").fetchone(), ("excluded", None))
        report = library_sync.copy_files(self.lib, self.conv, {self.cid: self.src})
        self.assertEqual([c["name"] for c in report["copied"]], ["notes.txt"])
        with self.lib.read() as conn:
            blob = conn.execute("SELECT blob FROM attachments").fetchone()[0]
        with blobs.open_blob(self.lib, blob) as handle:
            self.assertEqual(handle.read(), b"file bytes")
        self.change("Second answer", "2")
        with self.lib.read() as conn:
            rows = conn.execute("SELECT status, blob, message_id IS NOT NULL FROM attachments").fetchall()
        self.assertEqual(rows, [("local", blob, 1)])  # the copied file moved to the new version
        self.notes.unlink()
        self.src.files = {}
        failed = library_sync.copy_files(self.lib, self.conv, {self.cid: self.src})
        self.assertEqual(failed, {"copied": [], "failed": []})  # nothing left to copy

    def test_unresolvable_file_is_reported(self):
        self.sync("snapshot")
        self.src.files = {}
        report = library_sync.copy_files(self.lib, self.conv, {self.cid: self.src})
        self.assertEqual(report["failed"][0]["name"], "notes.txt")
        removed = blobs.collect_garbage(self.lib)
        self.assertEqual(removed, 0)
