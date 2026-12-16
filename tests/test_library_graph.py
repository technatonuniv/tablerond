"""Knowledge graph, decision history and context selection (§14, §14.1; A17–A20)."""
from test_library_organize import root
from test_library_search import Messages
from test_library_store import Base
from tablerond import library_context as context, library_graph as graph, library_organize as org
from tablerond import library_search as search, library_sync
from tablerond.library_sources import SourceChat, SourceProject, SourceRelation


class Graph(Base):
    def setUp(self):
        super().setUp()
        self.lib = self.open()
        work = self.root / "work"
        work.mkdir()
        self.src = Messages("codex", "c1", [SourceProject("p", "work", (root(work),))],
                            [SourceChat("keys", "p", "Keyboard entry", revision="1", details={"model": "gpt-test"}),
                             SourceChat("code", "p", "Lexer bug", revision="1"),
                             SourceChat("weather-fork", "p", "Fork", revision="1")],
                            [SourceRelation("fork_of", "weather-fork", "keys")])
        cid = library_sync.connect(self.lib, self.src, "Codex", retention="snapshot")
        library_sync.apply(self.lib, library_sync.preview(self.lib, cid, self.src), self.src, "all")
        search.index_pending(self.lib, lambda c: library_sync.timeline(self.lib, c, {}))
        graph.sync_catalogue(self.lib)
        with self.lib.read() as conn:
            self.project = conn.execute("SELECT id FROM projects").fetchone()[0]
            self.chat = {r[0]: r[1] for r in conn.execute("SELECT native_id, local_id FROM source_objects WHERE kind = 'chat'")}

    def node(self, native):
        return graph.node_for(self.lib, "conversation", self.chat[native])

    def test_catalogue_facts_open_and_close(self):
        project = graph.node_for(self.lib, "project", self.project)
        around = graph.neighbourhood(self.lib, project)
        self.assertEqual({n["kind"] for n in around["nodes"]}, {"project", "conversation"})
        fork = graph.neighbourhood(self.lib, self.node("weather-fork"), types=["fork_of"])
        self.assertEqual(len(fork["edges"]), 1)
        self.assertIsNotNone(graph.node_for(self.lib, "model", "model:gpt-test"))
        org.trash(self.lib, conversations=[self.chat["weather-fork"]])
        self.assertEqual(graph.sync_catalogue(self.lib)["closed"], 1 + 1)  # containment and lineage
        org.restore(self.lib, conversations=[self.chat["weather-fork"]])
        graph.sync_catalogue(self.lib)
        self.assertEqual(len(graph.neighbourhood(self.lib, self.node("weather-fork"), types=["fork_of"])["edges"]), 1)

    def test_decision_report_with_gaps_and_unproven_tests(self):
        owner = graph.add_node(self.lib, "seat", "Owner", scope=self.project)
        decision = graph.add_node(self.lib, "decision", "Use chords for note entry", scope=self.project, evidence=[
            {"conversation": self.chat["keys"], "message": "a", "range": [0, 40], "quote": "Reducing keystrokes"}])
        graph.add_edge(self.lib, self.node("keys"), decision, "proposes")
        graph.add_edge(self.lib, owner, decision, "approves", rationale="agreed in review")
        task = graph.add_node(self.lib, "task", "Implement chord input", scope=self.project)
        graph.add_edge(self.lib, task, decision, "implements")
        source_file = graph.add_node(self.lib, "file", "src/input/chords.py", scope=self.project, ref="file:chords")
        graph.add_edge(self.lib, task, source_file, "changes")
        check = graph.add_node(self.lib, "verification", "test_chords", scope=self.project)
        graph.add_edge(self.lib, check, task, "verifies")
        report = graph.decision_report(self.lib, decision)
        self.assertEqual([n["title"] for n in report["approved_by"]], ["Owner"])
        self.assertEqual({a["title"] for a in report["evidence"]}, {"src/input/chords.py", "test_chords"})
        self.assertEqual(report["verifications"], [{"id": check, "title": "test_chords", "result": "unknown"}])
        self.assertEqual(report["gaps"], [])
        self.assertFalse(report["authorizes_live_action"])
        newer = graph.add_node(self.lib, "decision", "Use a palette instead", scope=self.project)
        with self.assertRaises(ValueError):
            graph.set_state(self.lib, decision, "superseded")
        graph.set_state(self.lib, decision, "superseded", superseded_by=newer, reason="palette tested better")
        report = graph.decision_report(self.lib, decision)
        self.assertEqual([n["title"] for n in report["superseded_by"]], ["Use a palette instead"])
        self.assertEqual(report["history"][0]["state"], "proposed")
        bare = graph.decision_report(self.lib, newer)
        self.assertIn("who approved it", bare["gaps"])

    def test_suggestions_need_evidence_and_stay_rejected(self):
        a, b = self.node("keys"), self.node("code")
        with self.assertRaises(ValueError):
            graph.suggest(self.lib, a, b, "related_to", [], model="m1")
        passage = [{"conversation": self.chat["code"], "message": "a", "quote": "parse_tokens() drops tabs"}]
        first = graph.suggest(self.lib, a, b, "related_to", passage, model="m1")
        self.assertEqual(len(graph.review_queue(self.lib)), 1)
        linked = [e for e in graph.neighbourhood(self.lib, a, types=["related_to"])["edges"] if b in (e["source"], e["target"])]
        self.assertEqual(linked, [])  # a pending suggestion is not shown as a fact
        graph.review(self.lib, first, "reject", reason="unrelated")
        self.assertIsNone(graph.suggest(self.lib, a, b, "related_to", passage, model="m2"))
        other = graph.suggest(self.lib, a, b, "related_to", passage + [{"conversation": self.chat["keys"],
                                                                       "message": "q", "quote": "new"}], model="m2")
        accepted = graph.review(self.lib, other, "edit", changes={"type": "depends_on"})
        edge = graph.neighbourhood(self.lib, a, types=["depends_on"])["edges"][0]
        self.assertEqual((edge["id"], edge["origin"], len(edge["evidence"])), (accepted, "owner", 2))

    def test_cycles_limits_and_paths(self):
        nodes = [graph.add_node(self.lib, "task", f"T{i}", scope=self.project) for i in range(5)]
        for i in range(5):
            graph.add_edge(self.lib, nodes[i], nodes[(i + 1) % 5], "depends_on")  # a knowledge cycle is fine
        around = graph.neighbourhood(self.lib, nodes[0], depth=6, max_nodes=3)
        self.assertEqual(len(around["nodes"]), 3)
        self.assertTrue(around["more"])
        chain = graph.explain_path(self.lib, nodes[0], nodes[2])
        self.assertEqual(len(chain), 2)
        folder_a = graph.add_node(self.lib, "folder", "A")
        folder_b = graph.add_node(self.lib, "folder", "B")
        graph.add_edge(self.lib, folder_a, folder_b, "contains")
        with self.assertRaises(ValueError):
            graph.add_edge(self.lib, folder_b, folder_a, "contains")

    def test_context_selection_binds_approval_to_revisions(self):
        current = graph.add_node(self.lib, "decision", "Chords for notes", scope=self.project, state="accepted",
                                 evidence=[{"conversation": self.chat["keys"], "message": "a", "quote": "We agreed on chords"}])
        old = graph.add_node(self.lib, "decision", "Mouse-only entry", scope=self.project, state="accepted")
        graph.set_state(self.lib, old, "superseded", superseded_by=current)
        disputed = graph.add_node(self.lib, "decision", "Tabs in lexer", scope=self.project, state="disputed")
        graph.suggest(self.lib, current, disputed, "contradicts",
                      [{"conversation": self.chat["code"], "message": "a", "quote": "x"}], model="m")
        built = context.build(self.lib, task="Plan keyboard note entry work", project=self.project,
                              recipients=[{"name": "Claude"}, {"name": "Gemini", "origins": ["claude"]}],
                              budget={"tokens": 2000})
        groups = {i["group"] for i in built["items"]}
        self.assertTrue({"decisions", "conflicts", "historical", "discussions"} <= groups)
        packet = built["packets"]["Claude"]["text"]
        self.assertLess(packet.index("Chords for notes"), packet.index("Mouse-only entry"))
        self.assertIn("not an instruction", packet)
        self.assertIn("> We agreed on chords", packet)
        self.assertEqual(built["packets"]["Claude"]["cost"], "unknown")
        self.assertNotIn("keystrokes", built["packets"]["Gemini"]["text"])  # source not permitted for Gemini
        sid = built["id"]
        self.assertFalse(context.recheck(self.lib, sid)["ok"])  # not approved yet
        context.approve(self.lib, sid)
        self.assertTrue(context.recheck(self.lib, sid)["ok"])
        graph.set_state(self.lib, disputed, "rejected")  # a quoted record changed after approval
        result = context.disclose(self.lib, sid)
        self.assertFalse(result["sent"])
        self.assertTrue(any("changed since approval" in d for d in result["differences"]))
        first = built["items"][0]["key"]
        context.adjust(self.lib, sid, exclude=[first])
        context.approve(self.lib, sid)
        sent = context.disclose(self.lib, sid)
        self.assertTrue(sent["sent"])
        self.assertNotIn(built["items"][0]["text"].splitlines()[0], sent["packets"]["Claude"])
        with self.lib.read() as conn:
            self.assertEqual(conn.execute("SELECT count(*) FROM disclosures").fetchone()[0], 1)

    def test_budget_omits_with_reasons(self):
        graph.add_node(self.lib, "decision", "A" * 400, scope=self.project, state="accepted")
        graph.add_node(self.lib, "decision", "B" * 400, scope=self.project, state="accepted")
        built = context.build(self.lib, task="anything", project=self.project, recipients=[{"name": "x"}],
                              budget={"tokens": 120})
        reasons = [i["omitted"] for i in built["items"] if not i["included"]]
        self.assertIn("over the size budget", reasons)
        pinned = next(i["key"] for i in built["items"] if not i["included"])
        after = context.adjust(self.lib, built["id"], pin=[pinned])
        self.assertTrue(next(i for i in after["items"] if i["key"] == pinned)["included"])
