"""Export, the portable archive, restore and password protection (§9, §10; A21–A27)."""
import hashlib
import hmac
import json
from pathlib import Path
import zipfile

from test_library_organize import root
from test_library_search import Messages
from test_library_store import Base
from tablerond import library_archive as archive, library_blobs as blobs, library_crypto as crypto
from tablerond import library_exchange as exchange, library_export as export, library_organize as org
from tablerond import library_sync, library_versions
from tablerond.library_sources import SourceChat, SourceProject, SourceRelation


class Stand(Messages):
    """Readable timelines with an HTML-looking line, a tool call and a replaced alternative."""
    def read(self, chat, cancel=None):
        from tablerond.library_sources import SourceMessage
        base = getattr(self, "texts", {}).get(chat.native_id, f"Answer for {chat.native_id}")
        yield SourceMessage("q", 0, f"Question <script>alert(1)</script> in {chat.title}", author="owner", role="user")
        yield SourceMessage("old", 1, "Replaced draft", author="codex:m", role="assistant", superseded=True)
        yield SourceMessage("a", 2, base + "\n\n```\ncode block\n```", author="codex:m", role="assistant")
        yield SourceMessage("t", 3, "tool details /home/someone/secret", author="tool", role="tool", kind="tool_result")


class AEAD:
    """Test double with the AES-GCM interface: keyed stream cipher plus HMAC tag. Tests only."""
    def __init__(self, key):
        self.key = key

    def _stream(self, nonce, size):
        out, n = b"", 0
        while len(out) < size:
            out += hashlib.sha256(self.key + nonce + n.to_bytes(4, "big")).digest()
            n += 1
        return out[:size]

    def encrypt(self, nonce, data, aad):
        body = bytes(a ^ b for a, b in zip(data, self._stream(nonce, len(data))))
        return body + hmac.new(self.key, nonce + aad + body, "sha256").digest()[:16]

    def decrypt(self, nonce, sealed, aad):
        body, tag = sealed[:-16], sealed[-16:]
        if not hmac.compare_digest(tag, hmac.new(self.key, nonce + aad + body, "sha256").digest()[:16]):
            raise ValueError("tag")
        return bytes(a ^ b for a, b in zip(body, self._stream(nonce, len(body))))


class ExchangeBase(Base):
    """Fixture shared with the continuation tests: three Codex-like chats, one attachment."""
    def setUp(self):
        super().setUp()
        self.lib = self.open()
        work = self.root / "work"
        work.mkdir()
        self.src = Stand("codex", "c1", [SourceProject("p", "work", (root(work),))],
                         [SourceChat("main", "p", "Main chat", revision="1", section=("Design",)),
                          SourceChat("agent", "p", "Agent", kind="agent", scope="main", revision="1"),
                          SourceChat("fork", "p", "Fork", revision="1", archived=True)],
                         [SourceRelation("agent_of", "agent", "main", chat_scope="main"),
                          SourceRelation("fork_of", "fork", "main")])
        self.cid = library_sync.connect(self.lib, self.src, "Codex", retention="snapshot")
        library_sync.apply(self.lib, library_sync.preview(self.lib, self.cid, self.src), self.src, "all")
        with self.lib.read() as conn:
            self.project = conn.execute("SELECT id FROM projects").fetchone()[0]
            self.chat = {r[0]: r[1] for r in conn.execute("SELECT native_id, local_id FROM source_objects WHERE kind = 'chat'")}
        attached = self.root / "notes.txt"
        attached.write_bytes(b"attached bytes")
        digest, size = blobs.put_file(self.lib, attached)
        self.lib.write(lambda conn: conn.execute(
            "INSERT INTO attachments(id, conversation_id, name, media, size, digest, status, blob) VALUES "
            "('att1', ?, 'notes.txt', 'text/plain', ?, ?, 'local', ?)", (self.chat["main"], size, digest, digest)))
        self.out = self.root / "out"

    def bundle(self, **kw):
        frozen = exchange.freeze(self.lib, {"projects": [self.project]}, archived=kw.pop("archived", True))
        return exchange.collect(self.lib, frozen, {}, **kw)


class Exchange(ExchangeBase):
    def test_freeze_switches_and_digest(self):
        frozen = exchange.freeze(self.lib, {"conversations": [self.chat["main"]]})
        self.assertEqual(frozen["counts"]["conversations"], 2)  # the sub-agent travels along
        alone = exchange.freeze(self.lib, {"conversations": [self.chat["main"]]}, agents=False)
        self.assertEqual(alone["conversations"], [self.chat["main"]])
        down = exchange.freeze(self.lib, {"conversations": [self.chat["main"]]}, descendants=True)
        self.assertEqual(down["skipped"][0]["reason"], "archived")
        up = exchange.freeze(self.lib, {"conversations": [self.chat["fork"]]}, ancestors=True, archived=True)
        self.assertIn(self.chat["main"], up["conversations"])
        frozen["conversations"].append("tampered")
        with self.assertRaises(ValueError):
            exchange.collect(self.lib, frozen, {})

    def test_presets_and_replacements(self):
        shared = self.bundle(preset="sharing", replacements=[{"find": "Main chat", "replace": "Chat A"}])
        main = next(c for c in shared["chats"] if c["title"] == "Chat A")
        self.assertEqual([m["role"] for m in main["messages"]], ["user", "assistant"])
        self.assertEqual({m["author"] for m in main["messages"]}, {"User", "Assistant"})
        self.assertEqual(shared["attachments"], [])
        self.assertTrue(all(p["roots"] == [] for p in shared["projects"].values()))
        private = self.bundle()
        self.assertEqual(len(next(c for c in private["chats"] if c["title"] == "Main chat")["messages"]), 4)
        with self.lib.read() as conn:  # the library itself is unchanged
            self.assertEqual(conn.execute("SELECT title FROM conversations WHERE id = ?",
                                          (self.chat["main"],)).fetchone()[0], "Main chat")

    def test_readable_exports_and_receipts(self):
        bundle = self.bundle(preset="private")
        first = export.export(bundle, "html", self.out)
        second = export.export(bundle, "html", self.out)
        self.assertNotEqual(first["files"][0]["path"], second["files"][0]["path"])  # never overwritten
        saved = Path(first["files"][0]["path"])
        self.assertEqual(hashlib.sha256(saved.read_bytes()).hexdigest(), first["files"][0]["sha256"])
        with zipfile.ZipFile(saved) as z:
            names = z.namelist()
            page = next(z.read(n).decode() for n in names if n.startswith("chats/") and "main" in n)
            index = json.loads(z.read("export-index.json"))
        self.assertIn("index.html", names)
        self.assertNotIn("<script>alert", page)
        self.assertIn("&lt;script&gt;", page)
        self.assertIn("<pre><code>code block\n</code></pre>", page)
        self.assertNotIn("http", page.replace("http-equiv", ""))
        self.assertIn("Main chat", {f["display"] for f in index["files"]})
        md = export.render(bundle, "markdown")
        main_md = next(v.decode() for k, v in md.items() if "main" in k)
        self.assertIn("replaced alternative", main_md)
        self.assertIn("```\ncode block\n```", main_md)
        data = json.loads(export.render(bundle, "json")["export.json"])
        self.assertEqual((data["format"], data["version"]), ("tablerond.chat-export", 1))
        self.assertTrue(all(c["id"].startswith("c") for c in data["chats"]))

    def test_archive_round_trip_repeat_and_rollback(self):
        written = archive.write(self.lib, self.bundle(files=True, knowledge=True), self.out)
        self.assertTrue(written["complete"])
        target = self.open(folder=self.root / "second")
        preview = archive.inspect(target, Path(written["path"]))
        self.assertEqual((len(preview["chats"]), preview["conflicts"]), (3, []))
        result = archive.restore(target, preview["stage"])
        self.assertEqual(result["added"], 3)
        def snapshot(lib):
            with lib.read() as conn:
                return (sorted(conn.execute("SELECT title FROM conversations")),
                        sorted(r[0] for r in conn.execute("SELECT digest FROM messages")),
                        sorted(conn.execute("SELECT kind, status FROM relations")),
                        sorted(r[0] for r in conn.execute("SELECT digest FROM attachments")))
        self.assertEqual(snapshot(target), snapshot(self.lib))
        with target.read() as conn:
            self.assertEqual(conn.execute("SELECT state FROM connections WHERE connector = 'archive'").fetchone()[0],
                             "disconnected")
            blob = conn.execute("SELECT blob FROM attachments").fetchone()[0]
        with blobs.open_blob(target, blob) as handle:
            self.assertEqual(handle.read(), b"attached bytes")
        again = archive.restore(target, archive.inspect(target, Path(written["path"]))["stage"])
        self.assertTrue(again["repeated"])
        with target.read() as conn:
            moved = conn.execute("SELECT id FROM conversations WHERE title = 'Agent'").fetchone()[0]
        org.rename(target, "conversation", moved, "Kept by owner")  # touched after restore
        rolled = archive.rollback(target, result["restore"])
        self.assertEqual((rolled["removed"], rolled["kept"]), (2, 1))
        with target.read() as conn:
            self.assertEqual([r[0] for r in conn.execute("SELECT coalesce(local_title, title) FROM conversations")],
                             ["Kept by owner"])

    def test_changed_copy_conflicts(self):
        written = archive.write(self.lib, self.bundle(), self.out)
        target = self.open(folder=self.root / "second")
        archive.restore(target, archive.inspect(target, Path(written["path"]))["stage"])
        self.src.texts = {"main": "A revised answer"}
        replaced = self.src.chats[0]
        self.src.chats[0] = SourceChat("main", "p", "Main chat", revision="2", section=("Design",))
        messages = list(self.src.read(self.src.chats[0]))
        self.lib.write(lambda conn: library_versions.add_revision(conn, self.chat["main"], messages, "codex"))
        self.src.chats[0] = replaced
        newer = archive.write(self.lib, self.bundle(), self.out)
        preview = archive.inspect(target, Path(newer["path"]))
        self.assertEqual(len(preview["conflicts"]), 1)
        portable = preview["conflicts"][0]["id"]
        result = archive.restore(target, preview["stage"], conflicts={portable: "add_revision"})
        self.assertEqual(result["revised"], 1)
        local = preview["conflicts"][0]["local"]
        self.assertEqual([r["revision"] for r in library_versions.revisions(target, local)], [1, 2])
        self.assertIn("Answer for main", library_versions.read_revision(target, local, 1)[2]["text"])
        both = archive.restore(target, archive.inspect(target, Path(archive.write(
            self.lib, self.bundle(replacements=[{"find": "revised", "replace": "other"}]), self.out)["path"]))["stage"],
            conflicts={portable: "keep_both"})
        self.assertEqual(both["added"], 1)

    def test_inspection_rejects_unsafe_archives(self):
        good = Path(archive.write(self.lib, self.bundle(), self.out)["path"])
        target = self.open(folder=self.root / "second")

        def variant(name, change):
            path = self.root / f"{name}.zip"
            with zipfile.ZipFile(good) as src, zipfile.ZipFile(path, "w") as dst:
                manifest = json.loads(src.read("manifest.json"))
                for info in src.infolist():
                    if info.filename != "manifest.json":
                        dst.writestr(info, src.read(info))
                change(dst, manifest)
                dst.writestr("manifest.json", json.dumps(manifest))
            return path

        def traversal(dst, manifest):
            dst.writestr("../evil.jsonl", b"{}")
        def checksum(dst, manifest):
            manifest["entries"][0]["sha256"] = "0" * 64
        def newer(dst, manifest):
            manifest["schema"] = 2
        def mandatory(dst, manifest):
            manifest["mandatory"] = ["time-travel"]
        def link(dst, manifest):
            info = zipfile.ZipInfo("blobs/sha256/" + "a" * 64)
            info.external_attr = 0o120777 << 16
            dst.writestr(info, b"target")
            manifest["entries"].append({"name": info.filename, "bytes": 6, "sha256": hashlib.sha256(b"target").hexdigest()})
        for name, change, message in (("traversal", traversal, "traversal"), ("checksum", checksum, "checksum"),
                                      ("newer", newer, "schema 2"), ("mandatory", mandatory, "time-travel"),
                                      ("link", link, "links")):
            with self.assertRaises(archive.ArchiveError) as caught:
                archive.inspect(target, variant(name, change))
            self.assertIn(message, str(caught.exception))
        self.assertEqual(list((target.folder / "staging").iterdir()), [])  # nothing left in staging

    def test_password_protection(self):
        source = Path(archive.write(self.lib, self.bundle(), self.out)["path"])
        if not crypto.available():
            with self.assertRaises(crypto.Unavailable):
                crypto.encrypt(source, self.root / "plain.enc", b"pw")
            self.assertFalse((self.root / "plain.enc").exists())
        light = {"name": "scrypt", "n": 2 ** 10, "r": 8, "p": 1}
        sealed = self.root / "archive.trenc"
        original = crypto.BLOCK
        crypto.BLOCK = 4096  # several blocks in a small test archive
        try:
            crypto.encrypt(source, sealed, b"correct horse", aead=AEAD, kdf=light)
        finally:
            crypto.BLOCK = original
        self.assertTrue(crypto.is_encrypted(sealed))
        opened = self.root / "opened.zip"
        crypto.decrypt(sealed, opened, b"correct horse", aead=AEAD)
        self.assertEqual(opened.read_bytes(), source.read_bytes())
        with self.assertRaises(crypto.DecryptError):
            crypto.decrypt(sealed, self.root / "wrong.zip", b"wrong", aead=AEAD)
        raw = sealed.read_bytes()
        cut = self.root / "cut.trenc"
        cut.write_bytes(raw[:-100])
        with self.assertRaises(crypto.DecryptError):
            crypto.decrypt(cut, self.root / "cut.zip", b"correct horse", aead=AEAD)
        extra = self.root / "extra.trenc"
        extra.write_bytes(raw + raw[-200:])
        with self.assertRaises(crypto.DecryptError):
            crypto.decrypt(extra, self.root / "extra.zip", b"correct horse", aead=AEAD)
        for name in ("wrong.zip", "cut.zip", "extra.zip"):
            self.assertFalse((self.root / name).exists())
