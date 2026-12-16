"""Codex history in the library: catalogue, compressed sessions, identity and decoding (§4.1, A02, A03)."""
import os
from unittest.mock import patch

from library_fixtures import CODEX_IDS, codex_home, codex_rollout, write_jsonl
from test_library_store import Base
from tablerond import library_files, library_sync
from tablerond.library_codex import CodexAdapter, resolve_home


class Codex(Base):
    def setUp(self):
        super().setUp()
        self.project = self.root / "parser"
        self.project.mkdir()
        self.home = codex_home(self.root, self.project)
        self.adapter = CodexAdapter(self.home)

    def chats(self):
        return {c.native_id: c for c in self.adapter.discover().chats}

    def test_home_resolution_order(self):
        with patch.dict(os.environ, {"CODEX_HOME": str(self.home)}):
            self.assertEqual(resolve_home(), self.home)
            self.assertEqual(resolve_home(self.root), self.root)
        with patch.dict(os.environ, {"CODEX_HOME": ""}), \
                patch("tablerond.library_codex.windows_value", return_value=""):
            self.assertEqual(resolve_home().name, ".codex")

    def test_catalogue_projects_sections_pins_and_agents(self):
        before = {p: p.stat().st_mtime_ns for p in self.home.rglob("*") if p.is_file()}
        found = self.adapter.discover()
        self.assertEqual({p: p.stat().st_mtime_ns for p in self.home.rglob("*") if p.is_file()}, before)
        chats = {c.native_id: c for c in found.chats}
        self.assertEqual(len(chats), 6)
        first = chats[CODEX_IDS[0]]
        self.assertEqual((first.title, first.section, first.pinned, first.position), ("Parser plan", ("Design",), True, 1))
        self.assertEqual(first.project, "project:p1")
        self.assertEqual(chats[CODEX_IDS[2]].title, "Old format chat")  # session_index hint
        self.assertTrue(chats[CODEX_IDS[3]].archived)
        self.assertTrue(chats[CODEX_IDS[3]].project.startswith("cwd:"))
        self.assertEqual(chats[CODEX_IDS[4]].kind, "agent")
        self.assertEqual(chats[CODEX_IDS[5]].availability, "metadata")  # a catalogue row stays visible
        agents = [(r.chat, r.target) for r in found.relations if r.kind == "agent_of"]
        self.assertEqual(agents, [(CODEX_IDS[4], CODEX_IDS[0])])  # edge table and source field agree once
        names = {p.native_id: p.name for p in found.projects}
        self.assertEqual(names["project:p1"], "Parser")

    def test_plain_and_compressed_copies_are_one_thread(self):
        chat = self.chats()[CODEX_IDS[1]]
        self.assertNotIn("variants", chat.details)
        plain = [m.text for m in self.adapter.read(chat)]
        self.assertEqual(len(plain), 5)
        # Recompress: the plain copy disappears and the same identity reads the same history.
        day = self.home / "sessions" / "2026" / "05" / "01"
        (day / f"rollout-2026-05-01T11-00-00-{CODEX_IDS[1]}.jsonl").unlink()
        again = CodexAdapter(self.home)
        chat = {c.native_id: c for c in again.discover().chats}[CODEX_IDS[1]]
        self.assertTrue(chat.details["compressed"])
        self.assertEqual([m.text for m in again.read(chat)], plain)

    def test_diverging_copies_keep_the_longer_history(self):
        day = self.home / "sessions" / "2026" / "05" / "01"
        longer = codex_rollout(CODEX_IDS[1], str(self.project), extra=[
            {"type": "response_item", "payload": {"type": "message", "id": "late", "role": "assistant",
                                                  "content": [{"type": "output_text", "text": "Late reply"}]}}])
        write_jsonl(day / f"rollout-2026-05-01T11-00-00-{CODEX_IDS[1]}.jsonl", longer)
        chat = self.chats()[CODEX_IDS[1]]
        self.assertEqual(chat.details["variants"], 2)
        self.assertEqual([m.text for m in self.adapter.read(chat)][-1], "Late reply")

    def test_decoding_hides_instructions_and_pairs_tools(self):
        messages = list(self.adapter.read(self.chats()[CODEX_IDS[0]]))
        texts = " ".join(m.text for m in messages)
        for secret in ("SECRET-DEV", "SECRET-ENV", "SECRET-REASONING"):
            self.assertNotIn(secret, texts)
        self.assertEqual([(m.role, m.kind) for m in messages], [
            ("user", "message"), ("assistant", "message"), ("tool", "tool_call"), ("tool", "tool_result"),
            ("user", "message")])
        self.assertEqual(messages[0].text, messages[4].text)  # equal text in two turns stays two turns
        self.assertEqual(messages[3].parent, messages[2].native_id)
        self.assertEqual(messages[1].author, "codex:gpt-test")
        self.assertEqual([m.seq for m in messages], list(range(5)))

    def test_old_event_format_and_partial_tail(self):
        messages = list(self.adapter.read(self.chats()[CODEX_IDS[2]]))
        self.assertEqual([m.role for m in messages], ["user", "assistant"])  # the unfinished line is deferred

    def test_missing_decoder_is_reported_not_omitted(self):
        with patch.object(library_files, "zstd", None):
            found = CodexAdapter(self.home).discover()
        self.assertFalse(found.complete)
        self.assertEqual(sum("Zstandard" in p["reason"] for p in found.problems), 2)

    def test_sync_into_the_library(self):
        lib = self.open()
        cid = library_sync.connect(lib, self.adapter, "Codex", retention="snapshot")
        plan = library_sync.preview(lib, cid, self.adapter)
        report = library_sync.apply(lib, plan, self.adapter, "all")
        self.assertEqual(report["added"], 6)
        with lib.read() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM folders WHERE origin = 'source'").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT kind, status FROM relations").fetchall(), [("agent_of", "resolved")])
            text = " ".join(r[0] for r in conn.execute("SELECT text FROM messages"))
        self.assertIn("FACT-CODEX-1", text)
        self.assertNotIn("SECRET", text)
        again = library_sync.refresh(lib, cid, self.adapter)
        self.assertEqual(again["unchanged"], 6)
