"""Claude Code history in the library: sessions, branches, sub-agents and lineage (§4.2, A04)."""
from library_fixtures import CLAUDE_IDS, claude_config
from test_library_store import Base
from tablerond import library_sync
from tablerond.library_claude import ClaudeAdapter


class Claude(Base):
    def setUp(self):
        super().setUp()
        self.project = self.root / "parser"
        self.project.mkdir()
        self.config = claude_config(self.root, self.project)
        self.adapter = ClaudeAdapter(self.config)

    def test_discovery_uses_recorded_cwd_and_lineage(self):
        found = self.adapter.discover()
        chats = {c.native_id: c for c in found.chats}
        self.assertEqual(set(chats), {CLAUDE_IDS[0], CLAUDE_IDS[1], "agent-abc123", f"{CLAUDE_IDS[0]}#sidechain"})
        inline = chats[f"{CLAUDE_IDS[0]}#sidechain"]
        self.assertEqual([m.text for m in self.adapter.read(inline)], ["inline sidechain SECRET-SIDE"])
        main = chats[CLAUDE_IDS[0]]
        self.assertEqual(main.title, "Parser review")
        self.assertEqual([p.name for p in found.projects], ["parser"])  # not the hashed folder name
        self.assertEqual(main.details["inline_sidechain"], 1)
        agent = chats["agent-abc123"]
        self.assertEqual((agent.kind, agent.scope, agent.title), ("agent", CLAUDE_IDS[0], "Review"))
        relations = {(r.kind, r.chat, r.target, r.anchor) for r in found.relations}
        self.assertIn(("agent_of", "agent-abc123", CLAUDE_IDS[0], "t1"), relations)
        self.assertIn(("fork_of", CLAUDE_IDS[0], CLAUDE_IDS[1], None), relations)
        self.assertEqual(chats[CLAUDE_IDS[1]].details["gaps"], 1)

    def test_timeline_branches_blocks_and_hidden_parts(self):
        main = next(c for c in self.adapter.discover().chats if c.native_id == CLAUDE_IDS[0])
        messages = list(self.adapter.read(main))
        texts = " ".join(m.text for m in messages)
        for secret in ("SECRET-REMINDER", "SECRET-THINKING", "SECRET-SIDE", "/clear"):
            self.assertNotIn(secret, texts)
        visible = [(m.role, m.kind, m.text) for m in messages if not m.superseded]
        self.assertEqual(visible, [
            ("user", "message", "Edited prompt FACT-CLAUDE-1"),
            ("assistant", "message", "Part one.\nPart two."),
            ("tool", "tool_call", 'Read\n{"path": "x"}'),
            ("tool", "tool_result", "file body"),
            ("user", "message", "After compaction"),
            ("assistant", "message", "Done.")])
        replaced = [m.text for m in messages if m.superseded]
        self.assertEqual(replaced, ["First draft FACT-CLAUDE-OLD", "Reply to the first draft"])
        self.assertEqual([m.seq for m in messages], list(range(len(messages))))
        self.assertEqual(messages[-1].usage["output_tokens"], 5)

    def test_subagent_timeline(self):
        agent = next(c for c in self.adapter.discover().chats if c.native_id == "agent-abc123")
        self.assertEqual([m.text for m in self.adapter.read(agent)], ["Check FACT-AGENT", "Checked."])
        fresh = ClaudeAdapter(self.config)  # reading on demand without a discovery in this process
        self.assertEqual(len(list(fresh.read(agent))), 2)

    def test_sync_resolves_agent_and_fork_links(self):
        lib = self.open()
        cid = library_sync.connect(lib, self.adapter, "Claude Code", retention="snapshot")
        report = library_sync.apply(lib, library_sync.preview(lib, cid, self.adapter), self.adapter, "all")
        self.assertEqual(report["added"], 4)
        with lib.read() as conn:
            rows = sorted(conn.execute("SELECT kind, status FROM relations"))
            superseded = conn.execute("SELECT count(*) FROM messages WHERE superseded_by IS NOT NULL").fetchone()[0]
        self.assertEqual(rows, [("agent_of", "resolved"), ("agent_of", "resolved"), ("fork_of", "resolved")])
        self.assertEqual(superseded, 2)
