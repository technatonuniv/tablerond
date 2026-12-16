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
