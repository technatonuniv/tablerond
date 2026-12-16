"""Gemini CLI sessions, Gemini Apps Takeout and Antigravity in the library (§4.3, §4.4, A05–A07)."""
import json
import subprocess
import sys
from unittest import mock

from library_fixtures import write_jsonl
from test_library_store import Base
from tablerond import library_sync
from tablerond.library_antigravity import AntigravityAdapter, parse_list, preview_transcript
from tablerond.library_gemini import GeminiAppsAdapter, GeminiCliAdapter, project_hash

SID = "9a000000-0000-4000-8000-000000000001"
SUB = "9a000000-0000-4000-8000-000000000002"
CONV = "3c587aa5-f234-4b1e-9d04-3a1f8c2b9e41"


class GeminiCli(Base):
    def setUp(self):
        super().setUp()
        self.project = self.root / "orbit"
        self.project.mkdir()
        digest = project_hash(str(self.project))
        chats = self.root / "home" / ".gemini" / "tmp" / digest / "chats"
        write_jsonl(chats / "session-2026-06-01T10-00-9a000000.jsonl", [
            {"sessionId": SID, "projectHash": digest, "startTime": "2026-06-01T10:00:00Z",
             "lastUpdated": "2026-06-01T10:00:00Z", "kind": "main"},
            {"id": "m1", "timestamp": "2026-06-01T10:00:01Z", "type": "user",
             "content": [{"text": "context SECRET-INJECTED"}], "displayContent": "Plan FACT-GEMINI"},
            {"id": "m2", "timestamp": "2026-06-01T10:00:02Z", "type": "gemini", "content": "draft",
             "thoughts": [{"subject": "x", "description": "SECRET-THOUGHT"}], "model": "gemini-test",
             "tokens": {"input": 2, "output": 3, "cached": 0, "total": 5},
             "toolCalls": [{"id": "c1", "name": "read_file", "args": {"path": "a"}, "status": "success",
                            "timestamp": "2026-06-01T10:00:03Z"}]},
            {"$patch": {"updates": [{"id": "m2", "content": "Final answer.",
                                     "toolCalls": [{"id": "c1", "result": [{"functionResponse": {
                                         "response": {"output": "body"}}}]}]}]}},
            {"id": "m3", "timestamp": "2026-06-01T10:00:04Z", "type": "user", "content": "Abandoned"},
            {"id": "m4", "timestamp": "2026-06-01T10:00:05Z", "type": "gemini", "content": "Dropped"},
            {"$rewindTo": "m3"},
            "not json",
            {"$set": {"summary": "Orbit plan", "lastUpdated": "2026-06-01T11:00:00Z"}},
        ], tail='{"id": "m5", "type')
        write_jsonl(chats / SID / f"{SUB}.jsonl", [
            {"sessionId": SUB, "projectHash": digest, "kind": "subagent",
             "subagentMetadata": {"agentName": "investigator", "parentSessionId": SID, "parentCallId": "c1"}},
            {"id": "s1", "timestamp": "2026-06-01T10:00:06Z", "type": "user", "content": "Look"}])
        self.adapter = GeminiCliAdapter(self.root / "home", known_roots=[str(self.project)])

    def test_rebuild_patches_rewinds_and_metadata(self):
        found = self.adapter.discover()
        chats = {c.native_id: c for c in found.chats}
        main = chats[SID]
        self.assertEqual((main.title, main.details["messages"], main.details["gaps"]), ("Orbit plan", 2, 1))
        self.assertEqual([p.name for p in found.projects], ["orbit"])
        messages = list(self.adapter.read(main))
        self.assertEqual([(m.role, m.kind, m.text) for m in messages[:4]], [
            ("user", "message", "Plan FACT-GEMINI"), ("assistant", "message", "Final answer."),
            ("tool", "tool_call", 'read_file\n{"path": "a"}'), ("tool", "tool_result", '{"output": "body"}')])
        self.assertEqual(messages[-1].kind, "gap")
        text = " ".join(m.text for m in messages)
        for hidden in ("SECRET-INJECTED", "SECRET-THOUGHT", "Abandoned", "Dropped", "draft"):
            self.assertNotIn(hidden, text)
        self.assertEqual(messages[1].usage["total"], 5)

    def test_subagent_and_unconfirmed_project(self):
        found = self.adapter.discover()
        sub = next(c for c in found.chats if c.native_id == SUB)
        self.assertEqual((sub.kind, sub.title), ("agent", "investigator"))
        self.assertIn(("agent_of", SUB, SID, "c1"), {(r.kind, r.chat, r.target, r.anchor) for r in found.relations})
        blind = GeminiCliAdapter(self.root / "home").discover()
        self.assertTrue(blind.projects[0].native_id.startswith("hash:"))
        self.assertEqual(blind.projects[0].roots, ())

    def test_sync(self):
        lib = self.open()
        cid = library_sync.connect(lib, self.adapter, "Gemini CLI", retention="snapshot")
        report = library_sync.apply(lib, library_sync.preview(lib, cid, self.adapter), self.adapter, "all")
        self.assertEqual(report["added"], 2)
        with lib.read() as conn:
            self.assertEqual(conn.execute("SELECT status FROM relations").fetchone()[0], "resolved")


class GeminiApps(Base):
    def setUp(self):
        super().setUp()
        export = self.root / "Takeout" / "My Activity" / "Gemini Apps"
        export.mkdir(parents=True)
        records = [
            {"header": "Gemini Apps", "title": "Prompted Summarize FACT-APPS", "time": "2026-05-02T08:00:00.000Z",
             "products": ["Gemini Apps"], "safeHtmlItem": [{"html": "<p>Short <b>summary</b></p><script>bad()</script>"}],
             "attachedFiles": ["notes.pdf"]},
            {"header": "Gemini Apps", "title": "Prompted Again", "time": "2026-05-02T09:00:00.000Z",
             "products": ["Gemini Apps"]},
            {"header": "Gemini Apps", "title": "Prompted Again", "time": "2026-05-02T09:00:00.000Z",
             "products": ["Gemini Apps"]},
            {"header": "Search", "title": "Searched for other", "time": "2026-05-02T10:00:00.000Z",
             "products": ["Search"]},
        ]
        (export / "MyActivity.json").write_text(json.dumps(records), encoding="utf-8")
        self.export = self.root / "Takeout"

    def test_takeout_records_are_stable_and_filtered(self):
        adapter = GeminiAppsAdapter(self.export)
        found = adapter.discover()
        self.assertEqual(len(found.chats), 3)  # Search activity is not part of the chosen product
        self.assertEqual(len({c.native_id for c in found.chats}), 3)  # identical prompts stay separate
        first = next(c for c in found.chats if "FACT-APPS" in c.title)
        messages = list(adapter.read(first))
        self.assertEqual([m.text for m in messages], ["Summarize FACT-APPS", "Short summary"])
        self.assertEqual(messages[0].attachments[0].status, "missing")
        again = GeminiAppsAdapter(self.export).discover()
        self.assertEqual({c.native_id for c in found.chats}, {c.native_id for c in again.chats})

    def test_html_export(self):
        page = self.root / "html" / "MyActivity.html"
        page.parent.mkdir()
        page.write_text('<div class="outer-cell"><div>Gemini Apps</div><div>Prompted Hello FACT-HTML<br>'
                        'May 2, 2026<br>Hi there</div><script>x()</script></div>', encoding="utf-8")
        adapter = GeminiAppsAdapter(page)
        chat = adapter.discover().chats[0]
        self.assertEqual([m.text for m in adapter.read(chat)], ["Hello FACT-HTML", "Hi there"])


class Antigravity(Base):
    def setUp(self):
        super().setUp()
        self.home = self.root / "gemini"
        (self.home / "antigravity-cli" / "cache").mkdir(parents=True)
        (self.home / "antigravity-cli" / "cache" / "last_conversations.json").write_text(
            json.dumps({str(self.root / "site"): CONV}), encoding="utf-8")
        (self.home / "antigravity" / "brain" / CONV).mkdir(parents=True)
        (self.home / "antigravity" / "brain" / CONV / "plan.md").write_text("plan", encoding="utf-8")
        fake = self.root / "agy.py"
        fake.write_text("import sys\nprint('Saved conversations: 1 (total 1.0 MB)')\n"
                        "print('ID                                    SIZE     MODIFIED          STATUS  TITLE')\n"
                        f"print('{CONV}  1.0 MB   2026-06-01 10:00  idle    Site redesign')\n", encoding="utf-8")
        self.fake = fake

    def test_listing_without_transcript_is_metadata_only(self):
        adapter = AntigravityAdapter("cli", self.home, executable="agy")
        real = subprocess.run
        with mock.patch("tablerond.library_antigravity.subprocess.run",
                        lambda args, **kw: real([sys.executable, "-I", str(self.fake)], **kw)):
            found = adapter.discover()
        chat = found.chats[0]
        self.assertEqual((chat.native_id, chat.title, chat.availability), (CONV, "Site redesign", "metadata"))
        self.assertEqual(chat.details["plans"], 1)
        self.assertEqual(found.projects[0].name, "site")
        with self.assertRaises(LookupError):
            list(adapter.read(chat))

    def test_linked_transcript_with_speaker_mapping(self):
        transcript = self.root / "export.md"
        transcript.write_text("**User:** Build FACT-AG\nwith care\n**Agent:** Done.\n**Tool:** ran\n", encoding="utf-8")
        preview = preview_transcript(transcript.read_text(encoding="utf-8"))
        self.assertEqual(preview["speakers"], {"User": 1, "Agent": 1, "Tool": 1})
        adapter = AntigravityAdapter("cli", self.home, executable=str(self.root / "missing-agy"), transcripts={
            CONV: {"path": str(transcript), "speakers": {"User": "user", "Agent": "assistant"}}})
        (self.home / "antigravity" / "conversations").mkdir()
        (self.home / "antigravity" / "conversations" / f"{CONV}.pb").write_bytes(b"\x00")
        found = adapter.discover()
        chat = next(c for c in found.chats if c.native_id == CONV)
        self.assertEqual(chat.availability, "readable")
        messages = list(adapter.read(chat))
        self.assertEqual([(m.role, m.text) for m in messages],
                         [("user", "Build FACT-AG\nwith care"), ("assistant", "Done."), (None, "ran")])
        self.assertEqual(messages[2].state, "unknown")

    def test_parse_list(self):
        rows = parse_list(f"Saved conversations: 1\n{CONV}  117.1 MB  2026-06-01 10:00  active  A title\n")
        self.assertEqual(rows[0]["status"], "active")
        self.assertEqual(rows[0]["title"], "A title")
