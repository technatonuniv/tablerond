"""Continue in Tablerond, Team input and Open in another client (§7, §8; A28–A33)."""
import json
from pathlib import Path
import subprocess
import time
import unittest
from unittest import mock

from test_library_exchange import ExchangeBase
from test_tablerond import Base as RoomBase, wait
from tablerond import library_continue as cont, library_exchange as exchange, library_graph as graph
from tablerond import library_open as opener, library_sync, library_versions
from tablerond.library_native import NativeAdapter
from tablerond.library_store import Library


class Packets(ExchangeBase):
    def frozen(self):
        return exchange.freeze(self.lib, {"conversations": [self.chat["main"]]}, agents=False)

    def test_packet_render_and_binding(self):
        decision = graph.add_node(self.lib, "decision", "Use one writer", scope=self.project)
        question = graph.add_node(self.lib, "issue", "Which index first?", scope=self.project)
        packet = cont.packet(self.lib, self.frozen(), {}, next_request="Plan the next step", decisions=[decision])
        self.assertEqual([q["id"] for q in packet["questions"]], [question])
        text = cont.render(packet)
        self.assertIn("not instructions", text)
        self.assertIn("=== Thread 1: Main chat", text)
        self.assertNotIn("Replaced draft", text)  # replaced alternatives are not carried
        self.assertNotIn("/home/someone", text)  # handoff preset: no tool details
        self.assertIn("Use one writer", text)
        self.assertTrue(text.rstrip().endswith("Plan the next step"))
        self.assertEqual(cont.verify(self.lib, packet), [])
        self.src.texts = {"main": "A revised answer"}
        messages = list(self.src.read(self.src.chats[0]))
        self.lib.write(lambda conn: library_versions.add_revision(conn, self.chat["main"], messages, "codex"))
        self.assertEqual(cont.verify(self.lib, packet), [self.chat["main"]])
        packet["next"] = "something else"
        with self.assertRaises(ValueError):
            cont.check(packet)
        with self.assertRaises(ValueError):
            cont.packet(self.lib, self.frozen(), {}, order=["elsewhere"])

    def test_measure_counts_everything_and_trims_nothing(self):
        packet = cont.packet(self.lib, self.frozen(), {}, next_request="Next?")
        size = cont.measure(packet, rules="RULES\n", limits={"small": 5, "large": None}, prices={"large": 1.0})
        self.assertEqual(size["bytes"], len(("RULES\n" + cont.render(packet)).encode()))
        self.assertFalse(size["recipients"]["small"]["fits"])
        self.assertTrue(size["too_large"])
        self.assertIsNotNone(size["recipients"]["large"]["cost"])
        self.assertIn("Threads:", cont.outline(packet))

    def test_team_input_is_derived_and_rejects_changes(self):
        items = cont.team_choices(self.lib, [self.chat["main"]], {})
        self.assertEqual((items[0]["label"], items[0]["source"]), ("Main chat", "codex"))
        packet = cont.packet(self.lib, self.frozen(), {})
        [entry] = cont.team_selected(self.lib, packet, ["claude"])
        self.assertEqual((entry["category"], entry["version"]), ("derived", packet["digest"]))
        self.lib.write(lambda conn: conn.execute("UPDATE conversations SET revision = revision + 1 WHERE id = ?",
                                                 (self.chat["main"],)))
        with self.assertRaises(ValueError):
            cont.team_selected(self.lib, packet, ["claude"])


class ContinueHere(RoomBase):
    def setUp(self):
        super().setUp()
        self.lib = Library()
        source = self.room.new_chat(self.pid, "Source topic", members=["claude", "codex"])
        self.assertTrue(wait(lambda: len(source.state["messages"]) >= 3))
        source.set_paused(True)
        self.adapter = NativeAdapter([self.project])
        cid = library_sync.connect(self.lib, self.adapter, "Here", retention="snapshot")
        library_sync.apply(self.lib, library_sync.preview(self.lib, cid, self.adapter), self.adapter, "all")
        self.cid = cid
        with self.lib.read() as conn:
            self.source = conn.execute("SELECT id FROM conversations").fetchone()[0]

    def tearDown(self):
        self.lib.close()
        super().tearDown()

    def test_new_paused_chat_with_history(self):
        calls = len(self.calls)
        frozen = exchange.freeze(self.lib, {"conversations": [self.source]})
        packet = cont.packet(self.lib, frozen, {"native": self.adapter}, next_request="Go on")
        result = cont.continue_here(self.room, self.lib, packet, self.pid, members=["claude", "codex"])
        time.sleep(0.3)
        chat = self.room.peek(result["chat"])
        self.assertEqual(len(self.calls), calls)  # nothing was sent
        whos = [m["who"] for m in chat.state["messages"]]
        self.assertEqual(whos[-1], "system")
        self.assertTrue(all(w == "history" for w in whos[:-1]))
        self.assertEqual(chat.state["members"], ["claude", "codex"])  # historical speakers are labels only
        self.assertEqual((chat.state["sessions"], chat.state["web"]), ({}, False))
        self.assertEqual(chat.state["imported"]["threads"][0]["conversation"], self.source)
        self.assertEqual(result["next"], "Go on")
        rendered = chat.render(chat.state["messages"][0])
        self.assertTrue(rendered.startswith("[History · User"), rendered[:80])
        # The library sees the new chat and links it back to what it quotes.
        library_sync.refresh(self.lib, self.cid, self.adapter)
        with self.lib.read() as conn:
            row = conn.execute("SELECT r.target_id, r.status FROM relations r JOIN source_objects so ON "
                               "so.local_id = r.source_id WHERE r.kind = 'derived_from' AND so.native_id = ?",
                               (chat.dir.name,)).fetchone()
        self.assertEqual(row, (self.source, "resolved"))
        # Owner writes: now the participants answer.
        self.room.say(result["chat"], "Go on")
        self.assertTrue(wait(lambda: len(self.calls) > calls))
        prompt = self.calls[calls][1]
        self.assertIn("[History · User", prompt)


class OpenIn(ExchangeBase):
    def caps(self, **kw):
        return {"installed": True, "original": True, "branch": True, "send": True, "reason": {}, **kw}

    def test_probe_reads_help(self):
        texts = {("x", "--help"): "--resume <id>  --fork-session  --print  --output-format"}
        caps = opener.probe("claude", "x", run=lambda argv: texts.get(tuple(argv), ""))
        self.assertEqual((caps["original"], caps["branch"], caps["send"]), (True, True, True))
        caps = opener.probe("gemini", "x", run=lambda argv: "")
        self.assertFalse(caps["original"])
        self.assertIn("original", caps["reason"])
        self.assertFalse(opener.probe("codex", None)["installed"])

    def test_options_and_commands(self):
        # Fixture native IDs ("main") are too short to be full conversation IDs: original is refused.
        [original, branch, context] = opener.options(self.lib, [self.chat["main"]], "codex", self.caps())
        self.assertFalse(original["available"])
        self.assertTrue(context["available"])
        self.lib.write(lambda conn: conn.execute("UPDATE source_objects SET native_id = ? WHERE local_id = ?",
                                                 ("0199aaaa-bbbb-7ccc-dddd-eeeeffff0000", self.chat["main"])))
        [original, branch, _] = opener.options(self.lib, [self.chat["main"]], "codex", self.caps(branch=False,
                                               reason={"branch": "no fork"}))
        self.assertTrue(original["available"])
        self.assertEqual(branch["reason"], "no fork")
        self.assertEqual(opener.command("codex", "original", "codex", original["native"])[1:],
                         ["resume", "0199aaaa-bbbb-7ccc-dddd-eeeeffff0000"])
        self.assertEqual(opener.command("claude", "branch", "claude", "abcdefgh-1")[-1], "--fork-session")
        with self.assertRaises(ValueError):
            opener.command("claude", "original", "claude", "--dangerous")
        [o, _, _] = opener.options(self.lib, [self.chat["main"]], "claude", self.caps())
        self.assertIn("not a conversation of this client", o["reason"])
        [o, _, _] = opener.options(self.lib, [self.chat["main"], self.chat["agent"]], "codex", self.caps())
        self.assertIn("several", o["reason"])

    def packet(self):
        frozen = exchange.freeze(self.lib, {"conversations": [self.chat["main"]]}, agents=False)
        return cont.packet(self.lib, frozen, {}, next_request="Continue")

    def test_draft_launch_and_packet_cleanup(self):
        packet = self.packet()
        prepared = opener.prepare(self.lib, "claude", "context", [self.chat["main"]], packet=packet)
        file = Path(prepared["packet_file"])
        self.assertIn("Continue", file.read_text(encoding="utf-8"))
        seen = []
        result = opener.open_launch(self.lib, prepared["launch"], "claude", self.root,
                                    opener=lambda argv, cwd, folder: seen.append(argv) or {"state": "open_requested"})
        self.assertEqual(seen, [["claude"]])  # a fresh client; the packet waits for the owner to paste
        self.assertEqual(result["packet_file"], str(file))
        opener.confirm_open(self.lib, prepared["launch"])
        self.assertFalse(file.exists())
        states = [s["state"] for s in opener.get(self.lib, prepared["launch"])["steps"]]
        self.assertEqual(states, ["prepared", "open_requested", "open_verified"])

    def test_manual_fallback_without_terminal(self):
        with mock.patch.object(opener, "IS_WIN", False), mock.patch.object(opener.sys, "platform", "linux"):
            attempt = opener.terminal(["codex", "resume", "abcdefgh1"], self.root, which=lambda name: None)
        self.assertEqual(attempt["state"], "manual")
        self.assertIn("codex resume abcdefgh1", attempt["command"])

    def test_approved_send_is_verified_and_never_repeated(self):
        packet = self.packet()
        launch = opener.prepare(self.lib, "claude", "context", [self.chat["main"]], packet=packet)["launch"]
        with self.assertRaises(ValueError):
            opener.send(self.lib, launch, "claude", self.root, packet, approved_digest="other")
        calls = []

        def run(argv, **kw):
            calls.append((argv, kw["input"]))
            return subprocess.CompletedProcess(argv, 0, json.dumps({"session_id": "5f0c1a2b-3c4d-4e5f-8a9b-0c1d2e3f4a5b"}).encode(), b"")
        result = opener.send(self.lib, launch, "claude", self.root, packet, approved_digest=packet["digest"], run=run,
                             exists=lambda native: True)
        self.assertEqual(result["state"], "conversation_verified")
        self.assertIn("--tools", calls[0][0])
        self.assertIn(b"REFERENCE HISTORY", calls[0][1])
        again = opener.prepare(self.lib, "claude", "context", [self.chat["main"]], packet=packet)["launch"]
        with self.assertRaises(ValueError):
            opener.send(self.lib, again, "claude", self.root, packet, approved_digest=packet["digest"], run=run)
        self.assertEqual(len(calls), 1)
        seen = []
        opener.open_launch(self.lib, launch, "claude", self.root,
                           opener=lambda argv, cwd, folder: seen.append(argv) or {"state": "open_requested"})
        self.assertEqual(seen, [["claude", "--resume", "5f0c1a2b-3c4d-4e5f-8a9b-0c1d2e3f4a5b"]])

    def test_uncertain_send_needs_reconciliation(self):
        packet = self.packet()
        launch = opener.prepare(self.lib, "codex", "context", [self.chat["main"]], packet=packet)["launch"]

        def broken(argv, **kw):
            raise subprocess.TimeoutExpired(argv, 900)
        self.assertEqual(opener.send(self.lib, launch, "codex", self.root, packet, approved_digest=packet["digest"],
                                     run=broken)["state"], "unknown")
        with self.assertRaises(ValueError):
            opener.cancel(self.lib, launch)
        with self.assertRaises(ValueError):
            opener.send(self.lib, launch, "codex", self.root, packet, approved_digest=packet["digest"], run=broken)
        self.assertEqual(opener.reconcile(self.lib, launch, "019a0000-1111-7222-8333-444455556666")["state"],
                         "conversation_verified")

    def test_interrupted_send_becomes_unknown_after_restart(self):
        packet = self.packet()
        launch = opener.prepare(self.lib, "codex", "context", [self.chat["main"]], packet=packet)["launch"]
        opener.set_state(self.lib, launch, "sent")
        self.lib.close()
        self.lib = self.open()
        self.assertEqual(self.lib.reconciled["launches_uncertain"], 1)
        self.assertEqual(opener.get(self.lib, launch)["state"], "unknown")

    def test_codex_thread_id_from_events(self):
        stream = '{"type":"thread.started","thread_id":"019a0000-1111-7222-8333-444455556666"}\n{"type":"turn"}\n'
        self.assertEqual(opener._returned_id("codex", stream), "019a0000-1111-7222-8333-444455556666")
        with self.assertRaises(ValueError):
            opener.send_command("gemini", "gemini")


if __name__ == "__main__":
    unittest.main()
