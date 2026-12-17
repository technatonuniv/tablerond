"""Exact, meaning and hybrid search over the library (§6, §13; A13–A16)."""
from unittest import mock

from test_library_organize import Fake, root
from test_library_store import Base
from tablerond import library_organize as org, library_search as search, library_sync
from tablerond.library_sources import SourceChat, SourceMessage, SourceProject

TEXTS = {
    "keys": "Reducing keystrokes when typing notes on the keyboard.\n\nWe agreed on chords.",
    "ru": "Решили ускорить ввод нот с КЛАВИАТУРЫ без мыши.",
    "ja": "日本語の検索テストです。",
    "code": "The bug is in src/parser/lexer.py where parse_tokens() drops tabs.",
    "weather": "Weather forecast for tomorrow: rain. Code ab12 noted.",
    "live": "Live forecast from the source: sunny.",
}
WORDS = {"speed": "fast", "faster": "fast", "quick": "fast", "reduce": "fewer", "reducing": "fewer",
         "keystrokes": "keys", "keyboard": "keys", "note": "note", "notes": "note", "entry": "input",
         "typing": "input", "input": "input", "weather": "sky", "rain": "sky"}
AXES = ["fast", "fewer", "keys", "note", "input", "sky"]


class Concepts:
    """A stand-in embedder: synonyms share an axis, so wording can differ and meaning still match."""
    config = {"model": "stand-in", "version": "1", "tokenizer": "words", "dimension": len(AXES), "normalization": "l2"}

    def encode(self, texts, kind):
        out = []
        for text in texts:
            vector = [0.0] * len(AXES)
            for word in search.TOKEN.findall(text.lower()):
                if word in WORDS:
                    vector[AXES.index(WORDS[word])] += 1.0
            out.append(vector)
        return out


class Messages(Fake):
    def read(self, chat, cancel=None):
        text = TEXTS[chat.native_id.split("-")[0]]
        yield SourceMessage("q", 0, "Question about " + chat.title, author="owner", role="user")
        yield SourceMessage("a", 1, text, author="codex:gpt-test", role="assistant")
        yield SourceMessage("t", 2, f"tool output {chat.native_id}", author="tool", role="tool", kind="tool_result")


class Search(Base):
    def setUp(self):
        super().setUp()
        self.lib = self.open()
        work = self.root / "work"
        work.mkdir()
        self.src = Messages("codex", "c1", [SourceProject("p", "work", (root(work),))],
                            [SourceChat(name, "p", f"Chat {name}", revision="1") for name in TEXTS if name != "live"])
        self.cid = library_sync.connect(self.lib, self.src, "Codex", retention="snapshot")
        library_sync.apply(self.lib, library_sync.preview(self.lib, self.cid, self.src), self.src, "all")
        self.index()

    def index(self, adapters=None):
        return search.index_pending(self.lib, lambda cid: library_sync.timeline(self.lib, cid, adapters or {}))

    def titles(self, query, **kw):
        found = search.search(self.lib, query, **kw)
        return [r["title"] for r in found["results"]], found

    def test_words_phrases_scripts_and_substrings(self):
        self.assertEqual(self.titles("клавиатуры мыши")[0], ["Chat ru"])
        self.assertEqual(self.titles('"agreed on chords"', mode="exact")[0], ["Chat keys"])
        self.assertEqual(self.titles('"chords agreed"', mode="exact")[0], [])
        self.assertEqual(self.titles("検索テ")[0], ["Chat ja"])    # trigram, no spaces in the script
        self.assertEqual(self.titles("検索")[0], ["Chat ja"])      # two characters: literal scan
        self.assertEqual(self.titles("ab1")[0], ["Chat weather"])  # short substring inside a word

    def test_code_and_filename_matches_come_first(self):
        titles, found = self.titles("lexer.py tabs")
        self.assertEqual(titles[0], "Chat code")
        self.assertTrue(found["results"][0]["why"]["exact"])
        hit = found["results"][0]
        self.assertEqual(hit["excerpt"][hit["highlights"][0][0]:hit["highlights"][0][1]], "lexer.py")
        self.assertEqual((hit["message"], hit["role"]), ("a", "assistant"))
        self.assertEqual(self.titles("parse_tokens()")[0], ["Chat code"])

    def test_filters(self):
        self.assertEqual(len(self.titles("output", filters={"tool": True})[0]), len(TEXTS) - 1)
        self.assertEqual(self.titles("output", filters={"tool": False})[0], [])
        self.assertEqual(self.titles("question", filters={"participant": "owner"})[1]["results"][0]["role"], "user")
        self.assertEqual(self.titles("rain", filters={"model": "gpt-test"})[0], ["Chat weather"])
        self.assertEqual(self.titles("rain", filters={"project": "none"})[0], [])

    def test_trash_and_revisions_hide_hits_at_once(self):
        weather = self.titles("rain")[1]["results"][0]["conversation"]
        org.trash(self.lib, conversations=[weather])
        self.assertEqual(self.titles("rain")[0], [])
        org.restore(self.lib, conversations=[weather])
        self.assertEqual(self.titles("rain")[0], ["Chat weather"])
        # An indexed-in-place source: a new source revision hides old hits until reindexed.
        live = Messages("claude", "k1", [], [SourceChat("live-1", None, "Live", revision="1")])
        cid = library_sync.connect(self.lib, live, "Claude")
        library_sync.apply(self.lib, library_sync.preview(self.lib, cid, live), live, "all")
        # Without a text index the chat is found by its catalogue title only, never by message text.
        self.assertEqual(self.index({cid: live}), 0)
        self.assertNotIn("Live", self.titles("forecast")[0])
        found = self.titles("live")[1]
        self.assertEqual([(r["title"], r["kind"], r["message"]) for r in found["results"]], [("Live", "title", None)])
        self.assertIn("title", found["methods"])
        self.assertEqual(self.titles("live", filters={"participant": "owner"})[0], [])
        search.set_text_index(self.lib, cid, True)
        self.assertEqual(self.index({cid: live}), 1)
        self.assertIn("Live", self.titles("forecast")[0])
        live.chats[0] = SourceChat("live-1", None, "Live", revision="2")
        library_sync.refresh(self.lib, cid, live)
        self.assertNotIn("Live", self.titles("forecast")[0])
        self.assertEqual(self.index({cid: live}), 1)
        self.assertIn("Live", self.titles("forecast")[0])
        library_sync.disconnect(self.lib, cid)  # source-only results leave with the connection
        self.assertNotIn("Live", self.titles("forecast")[0])
        self.assertIn("Chat weather", self.titles("forecast")[0])
        coverage = {c["label"]: c for c in search.coverage(self.lib)}
        self.assertTrue(coverage["Claude"]["skipped"])
        self.assertEqual(coverage["Codex"]["indexed"], len(TEXTS) - 1)

    def test_meaning_and_hybrid(self):
        titles, found = self.titles("speed up keyboard note entry", mode="hybrid")
        self.assertIn("Hybrid used text only", found["notes"][0])
        embedder = Concepts()
        report = search.embed_pending(self.lib, embedder)
        self.assertEqual(report["missing"], 0)
        titles, found = self.titles("speed up keyboard note entry", mode="meaning", embedder=embedder)
        self.assertEqual(titles[0], "Chat keys")
        titles, found = self.titles("faster keyboard notes", mode="hybrid", embedder=embedder)
        self.assertEqual(titles[0], "Chat keys")
        self.assertIn("meaning", found["methods"])
        other = type("Other", (Concepts,), {"config": {**Concepts.config, "model": "other"}})()
        self.assertIn("still being built", self.titles("notes", mode="meaning", embedder=other)[1]["notes"][0])
        self.assertEqual(search.status(self.lib)["spaces"][0]["state"], "published")

    def test_unicode_fallback_without_fts5(self):
        with mock.patch.object(search, "_probe", return_value=False):
            lib = self.open(folder=self.root / "plain")
            src = Messages("codex", "c2", [], [SourceChat("ru-1", None, "Plain", revision="1")])
            cid = library_sync.connect(lib, src, "Codex", retention="snapshot")
            library_sync.apply(lib, library_sync.preview(lib, cid, src), src, "all")
            search.index_pending(lib, lambda c: library_sync.timeline(lib, c, {}))
            found = search.search(lib, "клавиатуры")
            self.assertEqual([r["title"] for r in found["results"]], ["Plain"])
            self.assertTrue(any("FTS5" in note for note in found["notes"]))
            self.assertFalse(search.status(lib)["fts5"])

    def test_text_is_stored_once_and_long_messages_are_packed(self):
        long = ("The parser keeps every record in order. " * 60) + "NEEDLE-LONG-7 at the end."
        src = Messages("codex", "c3", [], [SourceChat("code-9", None, "Packed", revision="1")])
        src.read = lambda chat, cancel=None: iter([SourceMessage("q", 0, long, author="owner", role="user")])
        cid = library_sync.connect(self.lib, src, "Packed", retention="snapshot")
        library_sync.apply(self.lib, library_sync.preview(self.lib, cid, src), src, "all")
        self.index()
        with self.lib.read() as conn:
            kind, size = conn.execute("SELECT typeof(text), length(text) FROM messages WHERE text IS NOT NULL "
                                      "ORDER BY length(CAST(text AS BLOB)) DESC LIMIT 1").fetchone()
            bodies = conn.execute("SELECT count(*) FROM fragments WHERE body IS NOT NULL AND kind != 'title'"
                                  ).fetchone()[0]
        self.assertEqual(kind, "blob")              # packed: far smaller than the text
        self.assertLess(size, len(long) // 5)
        self.assertEqual(bodies, 0)                 # every passage of a copy points into its message
        found = self.titles("needle-long-7")[1]["results"]
        self.assertEqual([r["title"] for r in found], ["Packed"])
        self.assertIn("NEEDLE-LONG-7", found[0]["excerpt"])
        chat = found[0]["conversation"]
        self.assertEqual(library_sync.timeline(self.lib, chat, {})[0]["text"], long)
        page, total, offset = library_sync.copy_page(self.lib, chat, 0, 10, focus="q")
        self.assertEqual((page[0]["text"], total, offset), (long, 1, 0))
        weather = self.titles("rain")[1]["results"][0]["conversation"]
        page, total, offset = library_sync.copy_page(self.lib, weather, 1, 1)
        self.assertEqual(([m["id"] for m in page], total, offset), (["a"], 3, 1))

    def test_a_large_transcript_is_stored_and_indexed_through_a_spilled_spool(self):
        # A spool of 1 KiB spills at once: the same rows must come back from the file, in order, and the file
        # must be gone afterwards, also when the library is opened after a crash left one behind.
        from tablerond import library_store
        messages = [SourceMessage(f"m{i}", i, f"Spooled line {i} NEEDLE-SP-{i} " + "filler words " * 40,
                                  author="owner" if i % 2 == 0 else "codex:gpt-test",
                                  role="user" if i % 2 == 0 else "assistant") for i in range(60)]
        src = Messages("codex", "c4", [], [SourceChat("code-8", None, "Spooled", revision="1")])
        src.read = lambda chat, cancel=None: iter(messages)
        spools = []

        def small():
            spool = library_store.Spool(lambda: library_store.safeio.directory(
                self.lib.folder / "spool", root=self.lib.folder, create=True), memory=1024)
            spools.append(spool)
            return spool
        with mock.patch.object(self.lib, "spool", small), mock.patch.object(library_sync, "STREAM_PAGE", 7), \
                mock.patch.object(search, "FTS_BATCH", 16), mock.patch.object(search, "INDEX_SLICE", 0):  # in slices
            cid = library_sync.connect(self.lib, src, "Spooled", retention="snapshot")
            library_sync.apply(self.lib, library_sync.preview(self.lib, cid, src), src, "all")
            self.index()
        self.assertTrue(spools and all(s.path is None for s in spools))
        self.assertTrue(any(s.count >= 60 for s in spools))
        self.assertEqual(list((self.lib.folder / "spool").glob("*.spool")), [])
        found = self.titles("needle-sp-41")[1]["results"]
        self.assertEqual([r["title"] for r in found], ["Spooled"])
        chat = found[0]["conversation"]
        self.assertEqual([m["text"] for m in library_sync.timeline(self.lib, chat, {})], [m.text for m in messages])
        with self.lib.read() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM fragments WHERE conversation_id = ? AND body IS NOT "
                                          "NULL AND kind != 'title'", (chat,)).fetchone()[0], 0)
        with self.lib.read() as conn:
            if search.ensure(self.lib)["delete"]:  # bulk replacement must not rewrite segments per batch
                self.assertEqual(conn.execute("SELECT v FROM fragments_words_config WHERE k = 'deletemerge'"
                                              ).fetchone(), (0,))
        (self.lib.folder / "spool" / "left.spool").write_bytes(b"x")
        self.lib.close()
        self.lib = self.open()
        self.assertFalse((self.lib.folder / "spool" / "left.spool").exists())

    def test_substring_candidates_are_confirmed_on_the_passage(self):
        self.assertEqual(self.titles("xer.py")[0], ["Chat code"])
        # Every trigram of "there " occurs in the code chat ("the bug", "where "), but the string does not:
        # the trigram index offers it as a candidate and the passage itself rejects it.
        self.assertEqual(self.titles('"there "', mode="exact")[0], [])
        self.assertEqual(self.titles('"parser/lexer"')[0], ["Chat code"])

    def test_ranked_word_window_matches_the_full_query(self):
        fts = search.ensure(self.lib)
        q = search.parse("tool output")
        with self.lib.read() as conn:
            where, args = search._filters({})
            fast, methods = search._text_hits(conn, q, where, args, fts, 3)
            with mock.patch.object(search, "_word_hits", return_value=(None, False)):
                full, _ = search._text_hits(conn, q, where, args, fts, 3)
            self.assertEqual(methods, ["words"])
            self.assertEqual(fast, full)
            # A filter that leaves fewer passages than asked: the window grows, then the full query decides.
            where, args = search._filters({"tool": False})
            self.assertEqual(search._word_hits(conn, ["output"], where, args, 3, False), (None, False))
            # A window smaller than the matches: newest first, and the search says it was cut short.
            with mock.patch.object(search, "WINDOW", 2):
                where, args = search._filters({})
                ids, cut = search._word_hits(conn, ["output"], where, args, 2, False)
                self.assertTrue(cut)
                self.assertEqual(len(ids), 2)
        with mock.patch.object(search, "WINDOW", 1), mock.patch.object(search, "MAX_RESULTS", 1):
            self.assertIn(search.COMMON, search.search(self.lib, "output", mode="exact")["notes"])

    def test_old_sqlite_without_contentless_delete(self):
        real = search._probe
        with mock.patch.object(search, "_probe", lambda conn, options="": "contentless_delete" not in options
                               and real(conn, options)):
            lib = self.open(folder=self.root / "old")
            src = Messages("codex", "c4", [], [SourceChat("weather-1", None, "Old", revision="1")])
            cid = library_sync.connect(lib, src, "Codex", retention="snapshot")
            library_sync.apply(lib, library_sync.preview(lib, cid, src), src, "all")
            search.index_pending(lib, lambda c: library_sync.timeline(lib, c, {}))
            self.assertFalse(search.status(lib)["delete"])
            chat = search.search(lib, "rain")["results"][0]["conversation"]
            with lib.read() as conn:
                revision = search._current_revision(conn, chat)
            for n in range(3):  # each reindex leaves orphans behind in the index; they never match
                search.index_conversation(lib, chat, [{"id": "x", "seq": 0, "role": "user", "author": "owner",
                                                       "text": f"version {n} snowfall"}], revision)
            self.assertEqual(search.search(lib, "rain")["results"], [])
            self.assertEqual(len(search.search(lib, "snowfall")["results"]), 1)
            with mock.patch.object(search, "max", lambda *a: 0, create=True):
                self.assertTrue(search.compact(lib))
            with lib.read() as conn:
                self.assertEqual(conn.execute("SELECT count(*) FROM fragments_words_docsize").fetchone()[0],
                                 conn.execute("SELECT count(*) FROM fragments").fetchone()[0])
            self.assertEqual(len(search.search(lib, "snowfall")["results"]), 1)

    def test_segments_and_duplicates(self):
        text = "intro\n\n```\ncode line\n\nstill code\n```\n\n" + "word " * 600
        ranges = search.segments(text, limit=400, overlap=50)
        fence = text.index("```")
        close = text.index("```", fence + 3) + 3
        self.assertTrue(any(a <= fence and b >= close for a, b in ranges))  # a code block is never cut
        self.assertTrue(all(b - a <= 400 for a, b in ranges))
        self.assertEqual(ranges[-1][1], len(text))
        conversation = self.titles("rain")[1]["results"][0]["conversation"]
        same = [{"id": f"m{i}", "seq": i, "role": "user", "author": "owner", "text": "repeated passage zeta"}
                for i in range(6)]
        with self.lib.read() as conn:
            revision = search._current_revision(conn, conversation)
        search.index_conversation(self.lib, conversation, same, revision)
        self.assertEqual(len(self.titles("zeta")[1]["results"]), 1)
