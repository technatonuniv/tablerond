"""Tablerond tests with stand-in agents: no Claude/Codex calls, no quota.

Run: python -m unittest discover -s tests -v   (from the project folder)
"""
import http.client
import json
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tablerond import access, attachments, clis, config, i18n, outputs, procs, registry, repo, room, runners, server, usage, work  # noqa: E402
from tablerond import chat as chat_mod  # noqa: E402  (a local name "chat" is used everywhere)


def wait(condition, seconds=10.0):
    end = time.time() + seconds
    while time.time() < end:
        if condition():
            return True
        time.sleep(0.05)
    return False


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        # Match data_dir() and Room.add_project() even when TEMP uses an 8.3 alias or /var is a symlink.
        root = Path(self.tmp.name).resolve(strict=True)
        self.project = root / "project"
        self.project.mkdir()
        config.SETTINGS_PATH = root / "data" / "settings.json"
        config.CFG.clear()
        config.CFG.update(config.load_settings(config.SETTINGS_PATH))
        config.CFG.update({"max_run": 3, "turn_timeout_minutes": 1})
        clis.DETECTED.set()
        self.calls = []
        self.saved_agents = dict(runners.AGENTS)

        def fake(who):
            def answer(chat, prompt):
                self.calls.append((who, prompt))
                return f"{who} reply {len(self.calls)}"
            return answer

        runners.AGENTS.update({"claude": fake("claude"), "codex": fake("codex")})
        self.room = room.Room()
        self.pid = self.room.add_project(str(self.project))["id"]

    def tearDown(self):
        self.room.stop_all()
        runners.AGENTS.update(self.saved_agents)
        time.sleep(0.1)
        self.tmp.cleanup()

    def start(self, topic="Topic", **kw):
        chat = self.room.new_chat(self.pid, topic, **kw)
        return chat, f"{self.pid}/{chat.dir.name}"


class ChatTest(Base):
    def whos(self, chat):
        return [m["who"] for m in chat.state["messages"]]

    def test_turns_alternate_until_auto_pause_and_rules_only_on_first_turn(self):
        chat, _ = self.start()
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        self.assertEqual(self.whos(chat), ["owner", "claude", "codex", "claude", "system"])
        self.assertEqual(chat.state["messages"][-1]["key"], "auto_pause")
        self.assertIn("English only", self.calls[0][1])
        self.assertIn("Topic", self.calls[0][1])
        self.assertNotIn("English only", self.calls[2][1])
        self.assertIn("codex reply 2", self.calls[2][1])

    def test_language_of_the_discussion(self):
        chat, _ = self.start("Тема", lang="ru")
        self.assertTrue(wait(lambda: len(self.calls) >= 1))
        self.assertIn("ТОЛЬКО РУССКИЙ", self.calls[0][1])
        self.assertIn("ВОПРОС ВЛАДЕЛЬЦУ", self.calls[0][1])

    def test_codex_can_go_first(self):
        chat, _ = self.start(first="codex")
        self.assertTrue(wait(lambda: len(self.calls) >= 1))
        self.assertEqual(self.calls[0][0], "codex")

    def test_owner_question_pauses_and_owner_message_resumes(self):
        runners.AGENTS["codex"] = lambda chat, prompt: f"Need a decision.\n{i18n.OWNER_MARKS['en']}: yes or no?"
        chat, key = self.start()
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        self.assertEqual(self.whos(chat)[-1], "codex")
        self.room.say(key, "Yes")
        self.assertTrue(wait(lambda: len(self.calls) == 2))
        self.assertIn("Yes", self.calls[1][1])

    def test_stop_kills_a_running_reply_and_the_chat_continues_later(self):
        def slow(chat, prompt):
            procs.run(chat, [sys.executable, "-c", "import time; time.sleep(60)"], prompt)
            return "must not reach the transcript"

        runners.AGENTS["claude"] = slow
        chat, key = self.start()
        self.assertTrue(wait(lambda: chat.proc is not None))
        started = time.time()
        self.room.stop(key)
        self.assertTrue(wait(lambda: not chat.busy, 5))
        self.assertLess(time.time() - started, 5)
        self.assertEqual(chat.state["messages"][-1]["key"], "stopped")
        self.assertNotIn("must not", chat.md_path.read_text(encoding="utf-8"))
        self.assertEqual(self.room.tree()["projects"][0]["chats"][0]["status"], "idle")

        runners.AGENTS["claude"] = lambda chat, prompt: (self.calls.append(("claude", prompt)), "back")[1]
        before = len(self.calls)
        self.room.say(key, "Go on")
        resumed = self.room.chats[key]
        self.assertIsNot(resumed, chat)
        self.assertTrue(wait(lambda: any(m["text"] == "back" for m in resumed.state["messages"])))
        keys = [m.get("key") for m in resumed.state["messages"]]
        self.assertIn("resumed", keys)
        self.assertIn("Go on", self.calls[before][1])

    def test_saved_chat_opens_from_disk_and_resume_keeps_sessions(self):
        chat, key = self.start()
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        chat.state["sessions"]["claude"] = "session-1"
        chat.save()
        self.room.stop(key)
        self.room.chats.clear()  # as after a server restart
        view = self.room.peek(key).view(0)
        self.assertEqual(view["status"], "idle")
        self.assertEqual(view["total"], len(chat.state["messages"]))
        again = self.room.active(key)
        self.assertTrue(again.paused)  # a continued chat waits for the user
        self.assertEqual(again.state["sessions"]["claude"], "session-1")

    def test_new_chat_never_reuses_a_folder(self):
        first, _ = self.start("A")
        second, _ = self.start("B")
        self.assertNotEqual(first.dir, second.dir)
        self.assertTrue(first.dir.parent.samefile(self.project / ".tablerond"))

    def test_agent_failure_is_reported_and_pauses(self):
        def broken(chat, prompt):
            raise RuntimeError("Failed to authenticate")

        runners.AGENTS["claude"] = broken
        chat, _ = self.start()
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        last = chat.state["messages"][-1]
        self.assertEqual(last["key"], "failed")
        self.assertIn("Failed to authenticate", last["text"])

    def test_settings_change_model_and_effort_safely(self):
        chat, key = self.start()
        chat.update({"claude": {"model": "sonnet", "effort": "max"}, "codex": {"model": "--evil"}}, 7)
        self.assertEqual(chat.state["agents"]["claude"], {"model": "sonnet", "effort": "max"})
        self.assertNotEqual(chat.state["agents"]["codex"]["model"], "--evil")
        self.assertEqual(chat.max_run, 7)

    def test_tree_lists_projects_and_chats(self):
        chat, key = self.start("# Plan\n\nbody")
        tree = self.room.tree()
        project = tree["projects"][0]
        self.assertEqual(project["path"], str(self.project.resolve()))
        self.assertEqual(project["chats"][0]["title"], "Plan")
        self.assertEqual(project["chats"][0]["key"], key)
        saved = json.loads(config.SETTINGS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(saved["projects"], [str(self.project.resolve())])
        self.room.remove_project(self.pid)
        self.assertEqual(self.room.tree()["projects"], [])
        self.assertTrue(chat.dir.exists())  # removing from the list keeps the files


class FeatureTest(Base):
    def whos(self, chat):
        return [m["who"] for m in chat.state["messages"]]

    def test_ask_mode_everyone_answers_independently_then_waits(self):
        chat, key = self.start("Q1", mode="ask")
        self.assertTrue(wait(lambda: len(self.calls) == 2 and not chat.busy))
        self.assertEqual(chat.status(), "paused")
        self.assertEqual(sorted(w for w, _ in self.calls), ["claude", "codex"])
        self.assertIn("independently", self.calls[0][1])
        self.room.say(key, "Q2")
        self.assertTrue(wait(lambda: len(self.calls) == 4 and not chat.busy))
        for who, prompt in self.calls[2:]:
            other = "codex" if who == "claude" else "claude"
            self.assertNotIn(f"{other} reply", prompt)  # never sees the other's answer

    def test_blind_round_then_discussion(self):
        chat, _ = self.start(mode="blind")
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        first_two = self.calls[:2]
        self.assertEqual(sorted(w for w, _ in first_two), ["claude", "codex"])
        for who, prompt in first_two:
            self.assertIn("blind round", prompt)
        self.assertIn("critique", self.calls[2][1])
        kinds = [m.get("kind") for m in chat.state["messages"][1:3]]
        self.assertEqual(kinds, ["blind", "blind"])

    def test_addressed_message_goes_only_to_that_participant(self):
        chat, key = self.start()
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        before = len(self.calls)
        self.room.say(key, "@codex what do you think?")
        self.assertTrue(wait(lambda: len(self.calls) == before + 1 and not chat.busy))
        time.sleep(0.3)
        self.assertEqual(len(self.calls), before + 1)
        self.assertEqual(self.calls[before][0], "codex")
        self.assertTrue(chat.paused)

    def test_redo_marks_the_old_reply_and_asks_again(self):
        chat, key = self.start()
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        last = next(m for m in reversed(chat.state["messages"]) if m["who"] == "claude")
        before = len(self.calls)
        chat.redo(last["id"])
        self.assertTrue(wait(lambda: len(self.calls) == before + 1 and not chat.busy))
        self.assertTrue(chat.state["messages"][last["id"]]["superseded"])
        self.assertIn("rejected", self.calls[before][1])
        with self.assertRaises(ValueError):
            chat.redo(0)  # the user's own message

    def test_everyone_agreed_writes_a_summary_and_pauses(self):
        def agree(who):
            def answer(chat, prompt):
                self.calls.append((who, prompt))
                return "## Agreed decisions\n- x" if "final summary" in prompt else "Fine.\nAGREED"
            return answer

        runners.AGENTS.update({"claude": agree("claude"), "codex": agree("codex")})
        chat, key = self.start()
        self.assertTrue(wait(lambda: (chat.dir / "summary.md").exists() and not chat.busy))
        self.assertTrue(wait(lambda: chat.paused))
        self.assertEqual(chat.state["messages"][-1]["kind"], "summary")
        self.assertIn("agreed", [m.get("key") for m in chat.state["messages"]])

    def test_everyone_passing_pauses(self):
        runners.AGENTS.update({w: (lambda c, p: "PASS") for w in ("claude", "codex")})
        config.CFG["max_run"] = 10
        chat, _ = self.start()
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        self.assertEqual(chat.state["messages"][-1]["key"], "no_progress")

    def test_a_repeated_answer_now_queues_one_turn(self):
        chat, _ = self.start()
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        gate, seen = threading.Event(), []
        runners.AGENTS["codex"] = lambda c, p: (seen.append(p), gate.wait(5), "Answer.")[2]
        runners.AGENTS["claude"] = lambda c, p: (seen.append(p), gate.wait(5), "Answer.")[2]
        chat.ask("claude")
        self.assertTrue(wait(lambda: len(seen) == 1))
        chat.ask("codex")
        chat.ask("codex")  # a double click while codex still waits in the queue
        self.assertEqual(chat.state["queue"].count({"who": "codex", "kind": "turn"}), 1)
        gate.set()
        self.assertTrue(wait(lambda: len(seen) == 2 and not chat.busy))

    def test_summary_on_request(self):
        chat, key = self.start()
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        chat.summarize("codex")
        self.assertTrue(wait(lambda: (chat.dir / "summary.md").exists() and not chat.busy))
        self.assertEqual(self.calls[-1][0], "codex")
        self.assertIn("final summary", self.calls[-1][1])

    def test_daily_limit_skips_a_participant(self):
        config.CFG["daily_limits"] = {"codex": 1}
        chat, _ = self.start(max_run=5)
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        self.assertEqual([w for w, _ in self.calls].count("codex"), 1)
        self.assertIn("limit", [m.get("key") for m in chat.state["messages"]])
        self.assertEqual(usage.calls_today("codex"), 1)

    def test_attachments_are_saved_checked_and_sent(self):
        png = "data:image/png;base64," + __import__("base64").b64encode(b"\x89PNG\r\n\x1a\n" + b"0" * 20).decode()
        chat, _ = self.start(attachments=[{"kind": "text", "name": "notes.md", "content": "secret plan"},
                                          {"kind": "image", "name": "shot.png", "data": png}])
        self.assertTrue(wait(lambda: len(self.calls) >= 1))
        files = chat.state["messages"][0]["attachments"]
        self.assertEqual([a["kind"] for a in files], ["text", "image"])
        self.assertTrue((chat.dir / files[1]["file"]).is_file())
        self.assertIn("secret plan", self.calls[0][1])
        self.assertIn("shot.png", self.calls[0][1])
        with self.assertRaises(ValueError):
            attachments.save_attachments(chat.dir, [{"kind": "image", "name": "x.png", "data": "aGVsbG8="}])
        with self.assertRaises(ValueError):
            attachments.save_attachments(chat.dir, [{"kind": "url", "url": "http://127.0.0.1:1/"}])
        with self.assertRaises(ValueError):
            attachments.save_attachments(chat.dir, [{"kind": "url", "url": "file:///etc/passwd"}])

    def test_custom_cli_participant(self):
        script = Path(self.tmp.name) / "echo_cli.py"
        script.write_text("import sys, json\ntext = sys.stdin.read()\n"
                          "print(json.dumps({'response': 'custom saw ' + str(len(text))}))\n", encoding="utf-8")
        spec = registry.add_custom_agent({"name": "Echo", "command": f'"{sys.executable}" "{script}"',
                                         "output": "json:response"})
        self.assertEqual(spec["id"], "echo")
        clis.detect_all()
        self.assertTrue(clis.AGENT_INFO["echo"]["found"])
        result = runners.test_agent("echo")
        self.assertFalse(result["ok"])  # it answered, but not "OK"
        chat, _ = self.start(members=["claude", "echo"])
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        replies = [m["text"] for m in chat.state["messages"] if m["who"] == "echo"]
        self.assertTrue(replies and replies[0].startswith("custom saw"))
        with self.assertRaises(ValueError):
            registry.add_custom_agent({"name": "Bad", "command": "x", "model_flag": "; rm"})
        registry.remove_custom_agent("echo")
        self.assertNotIn("echo", registry.all_agent_ids())

    def test_search_pins_and_export(self):
        chat, key = self.start("Find the needle here")
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        hits = self.room.search("needle")
        self.assertEqual((hits[0]["key"], hits[0]["id"]), (key, 0))
        self.assertEqual(self.room.search("absent-word"), [])
        chat.toggle_pin(1)
        self.assertEqual(chat.view(0)["pins"], [1])
        chat.toggle_pin(1)
        self.assertEqual(chat.view(0)["pins"], [])

    def test_html_to_text(self):
        title, text = attachments.html_to_text("<html><head><title>T</title><style>x{}</style></head>"
                                           "<body><p>One</p><script>bad()</script><p>Two</p></body></html>")
        self.assertEqual(title, "T")
        self.assertEqual(text.split(), ["One", "Two"])
        self.assertNotIn("bad", text)


def git_repo(folder: Path) -> bool:
    """A small repository with two commits; False when git is not installed."""
    def g(*args):
        return subprocess.run(["git", "-C", str(folder), *args], capture_output=True, text=True)
    try:
        if g("init", "-q").returncode:
            return False
    except OSError:
        return False
    g("config", "user.email", "test@example.invalid")
    g("config", "user.name", "Test")
    (folder / "a.py").write_text("print(1)\n", encoding="utf-8")
    g("add", "-A")
    g("commit", "-q", "-m", "first")
    (folder / "a.py").write_text("print(2)\n", encoding="utf-8")
    g("commit", "-q", "-am", "second")
    return True


class ToolsTest(Base):
    """Features of 0.5: seats and roles, budget, context reset, verdict, fork, rename/delete, Git, files, tasks."""

    def test_second_seat_has_its_own_session_and_role(self):
        seen = []
        runners.AGENTS["claude"] = lambda chat, prompt: (seen.append((procs.current_member("?"), prompt)), "ok")[1]
        chat, _ = self.start(members=["claude", "claude~2"], roles={"claude": "critic", "claude~2": "Be brief"}, max_run=2)
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        self.assertEqual([w for w, _ in seen], ["claude", "claude~2"])
        self.assertIn("Your role: Critic", seen[0][1])
        self.assertIn("Your role: Be brief", seen[1][1])
        self.assertEqual(chat.name("claude~2"), "Claude 2 · Be brief")
        self.assertEqual(chat.addressed("@claude-2 what now?"), ["claude~2"])

    def test_bad_seats_and_roles_are_dropped(self):
        self.assertEqual(chat_mod.clean_members(["claude", "claude~1", "claude~10", "nobody~2", "codex~2"]),
                         ["claude", "codex~2"])
        self.assertEqual(chat_mod.clean_roles({"claude": "x" * 400, "codex": "y"}, ["claude"]), {"claude": "x" * 300})

    def test_budget_pauses_the_chat(self):
        def spend(chat, prompt):
            chat.add_spend(procs.current_member("?"), 600, 0.5)
            return "spent"
        runners.AGENTS.update(claude=spend, codex=spend)
        chat, _ = self.start(budget={"tokens": 1000}, max_run=10)
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        self.assertEqual(chat.state["messages"][-1]["key"], "budget")
        self.assertEqual(chat.state["spent"]["tokens"], 1200)
        self.assertEqual(self.room.tree()["projects"][0]["chats"][0]["usd"], 1.0)

    def test_full_context_starts_a_fresh_session_with_the_whole_chat(self):
        prompts = []

        def full(chat, prompt):
            me = procs.current_member("?")
            prompts.append((me, prompt))
            chat.state["sessions"][me] = f"s-{len(prompts)}"
            chat.set_usage(me, {"used": 190000, "window": 200000} if len(prompts) == 1 else {"used": 1, "window": 200000})
            return f"reply {len(prompts)}"
        runners.AGENTS.update(claude=full, codex=full)
        chat, _ = self.start("Topic", max_run=3)
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        self.assertIn("context_reset", [m.get("key") for m in chat.state["messages"]])
        third = prompts[2][1]  # claude again, in a new session: the rules and the topic are sent again
        self.assertIn("Topic", third)
        self.assertIn("English only", third)
        self.assertIn("context was full", third)

    def test_verdict_by_an_outsider(self):
        chat, key = self.start(max_run=2)
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        runners.AGENTS["claude"] = lambda c, p: (self.calls.append(("judge", p)), "## Verdict\nCodex is right.")[1]
        chat.judge("claude")
        self.assertTrue(wait(lambda: (chat.dir / "verdict.md").exists() and not chat.busy))
        self.assertIn("arbiter", self.calls[-1][1])
        self.assertEqual(chat.state["messages"][-1]["kind"], "verdict")

    def test_fork_rename_delete(self):
        chat, key = self.start("Topic", max_run=2)
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        chat.toggle_pin(1)
        new_key = self.room.fork(key, 1)
        fork = self.room.chats[new_key]
        self.assertEqual(len(fork.state["messages"]), 3)  # topic, first reply, "forked"
        self.assertEqual(fork.state["sessions"], {})
        self.assertEqual(fork.state["pins"], [1])
        self.assertTrue(fork.state["title"].endswith("(fork)"))
        self.room.rename(new_key, "  Other   way ")
        self.assertEqual(self.room.peek(new_key).state["title"], "Other way")
        self.room.delete(new_key)
        self.assertFalse(fork.dir.exists())
        self.assertTrue((fork.dir.parent / ".trash" / fork.dir.name / "chat.json").exists())
        self.assertEqual([c["key"] for c in self.room.tree()["projects"][0]["chats"]], [key])
        self.assertIn("Topic", outputs.export_html(chat))

    def test_tasks_from_the_summary(self):
        summary = "## Agreed\n- a\n\n## Order of work\n1. Write **tests**\n2. [ ] Update docs\n\n## Other\n- no"
        self.assertEqual(outputs.parse_tasks(summary), ["Write tests", "Update docs"])
        self.assertEqual(outputs.parse_tasks("- one\n- two"), ["one", "two"])
        chat, _ = self.start(max_run=1)
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        path = Path(outputs.save_plan(chat, ["Write tests"]))
        self.assertIn("- [ ] Write tests", path.read_text(encoding="utf-8"))
        with self.assertRaises(ValueError):
            outputs.save_plan(chat, ["again"])  # never overwrites unless asked

    def test_project_files_stay_inside_the_project(self):
        (self.project / "src").mkdir()
        (self.project / "src" / "main.py").write_text("x = 1\n", encoding="utf-8")
        (self.project / "bin.dat").write_bytes(b"\0\1\2")
        self.assertIn("src/main.py", repo.project_files(self.project, "main"))
        files = attachments.save_attachments(self.project / "out", [{"kind": "file", "path": "src/main.py"}], self.project)
        self.assertEqual(files[0]["path"], "src/main.py")
        for bad in ("../outside.txt", "bin.dat", ".tablerond/x/chat.json"):
            with self.assertRaises(ValueError):
                attachments.save_attachments(self.project / "out", [{"kind": "file", "path": bad}], self.project)

    def test_discuss_git_changes(self):
        if not git_repo(self.project):
            self.skipTest("git is not installed")
        info = repo.git_info(self.project)
        self.assertTrue(info["repo"])
        self.assertEqual(len(info["commits"]), 2)
        text = repo.git_changes(self.project, "HEAD~1", "HEAD")
        self.assertIn("-print(1)", text)
        self.assertIn("second", text)
        for bad in ("--output=x", "a b", "$(x)"):
            with self.assertRaises(ValueError):
                repo.git_changes(self.project, bad)
        with self.assertRaises(ValueError):
            repo.git_changes(self.project)  # nothing uncommitted
        chat, _ = self.start("Review", changes={"base": "HEAD~1", "head": "HEAD"}, max_run=1)
        self.assertEqual(chat.state["messages"][0]["attachments"][0]["name"], "changes.diff")
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        self.assertIn("-print(1)", self.calls[0][1])

    def test_commits_since_the_last_run_are_announced(self):
        if not git_repo(self.project):
            self.skipTest("git is not installed")
        chat, key = self.start(max_run=1)
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        (self.project / "b.py").write_text("y\n", encoding="utf-8")
        subprocess.run(["git", "-C", str(self.project), "add", "-A"], capture_output=True)
        subprocess.run(["git", "-C", str(self.project), "commit", "-q", "-m", "third"], capture_output=True)
        self.room.say(key, "Continue")
        msg = next(m for m in chat.state["messages"] if m.get("key") == "changes_since")
        self.assertIn("third", msg["args"]["log"])

    def test_custom_cli_with_sessions(self):
        script = self.project / "echo_cli.py"
        script.write_text("import sys, json\nargs = sys.argv[1:]\nprompt = sys.stdin.read()\n"
                          "print(json.dumps({'response': 'resumed' if '--resume' in args else 'fresh', 'sid': 'abc-1'}))\n",
                          encoding="utf-8")
        spec = registry.add_custom_agent({"name": "Echo", "command": f'"{sys.executable}" "{script}"',
                                          "output": "json:response", "resume": "--resume {session}", "session_field": "sid"})
        with self.assertRaises(ValueError):
            registry.add_custom_agent({"name": "Bad", "command": "x", "output": "text", "resume": "--resume {session}",
                                       "session_field": "sid"})
        clis.detect_all()
        chat, _ = self.start(members=[spec["id"], "claude"], first=spec["id"], max_run=3)
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        replies = [m["text"] for m in chat.state["messages"] if m["who"] == spec["id"]]
        self.assertEqual(replies, ["fresh", "resumed"])
        self.assertEqual(chat.state["sessions"][spec["id"]], "abc-1")


class WorkModeTest(Base):
    """Optional work mode: changes only in a separate worktree, kept, applied or dropped by the user."""

    def setUp(self):
        super().setUp()
        if not git_repo(self.project):
            self.skipTest("git is not installed")
        self.seen_dirs = []

        def worker(chat, prompt):
            where = procs.current_workdir()
            self.seen_dirs.append(where)
            if where:
                self.work_prompt = prompt
                (where / "a.py").write_text("print(3)\n", encoding="utf-8")
                (where / "new.txt").write_text("new\n", encoding="utf-8")
                return "changed a.py, added new.txt"
            return "discussing"
        runners.AGENTS.update(claude=worker, codex=worker)

    def ready_chat(self):
        chat, key = self.start("Change a.py", max_run=2)
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        return chat, key

    def work(self, chat):
        chat.start_work("codex", "print 3")
        self.assertTrue(wait(lambda: (chat.state.get("work") or {}).get("status") == "ready" and not chat.busy))
        return chat.state["work"]

    def test_off_by_default(self):
        chat, _ = self.ready_chat()
        with self.assertRaises(ValueError):
            chat.start_work("codex")
        self.assertEqual(self.seen_dirs, [None, None])  # ordinary turns run read-only in the project

    def test_work_happens_in_a_worktree_and_can_be_applied(self):
        config.CFG["work_mode"] = True
        chat, key = self.ready_chat()
        w = self.work(chat)
        self.assertNotEqual(Path(w["path"]).resolve(), self.project.resolve())
        self.assertFalse(Path(w["path"]).resolve().is_relative_to(self.project.resolve()))
        self.assertEqual((self.project / "a.py").read_text(encoding="utf-8"), "print(2)\n")  # untouched
        reply = chat.state["messages"][-2]
        self.assertEqual((reply["kind"], reply["attachments"][0]["name"]), ("work", "work.diff"))
        self.assertIn("print 3", self.work_prompt)  # the user's instructions
        self.assertIn("implementer", self.work_prompt)
        self.assertIn("Change a.py", self.work_prompt)  # the whole chat, not only the unseen part
        self.assertTrue(chat.paused)
        with self.assertRaises(ValueError):
            chat.start_work("codex")  # one decision at a time
        with self.assertRaises(ValueError):
            chat.resolve_work("apply")
        chat.resolve_work("apply", chat.view(0)["work"]["review"])
        self.assertEqual((self.project / "a.py").read_text(encoding="utf-8"), "print(3)\n")
        self.assertTrue((self.project / "new.txt").exists())
        self.assertFalse(Path(w["path"]).exists())
        self.assertIsNone(repo.git(self.project, "rev-parse", "--verify", "--quiet", w["branch"]))
        self.assertEqual(chat.state["messages"][-1]["key"], "work_applied")

    def test_keep_commits_on_the_branch_only(self):
        config.CFG["work_mode"] = True
        chat, _ = self.ready_chat()
        w = self.work(chat)
        chat.resolve_work("keep", chat.view(0)["work"]["review"])
        self.assertEqual((self.project / "a.py").read_text(encoding="utf-8"), "print(2)\n")
        self.assertIn("print(3)", repo.git(self.project, "show", f"{w['branch']}:a.py"))
        self.assertIn("Tablerond:", repo.git(self.project, "log", "-1", "--format=%s", w["branch"]))
        self.assertFalse(Path(w["path"]).exists())

    def test_drop_and_delete_leave_nothing(self):
        config.CFG["work_mode"] = True
        chat, key = self.ready_chat()
        w = self.work(chat)
        chat.resolve_work("drop", chat.view(0)["work"]["review"])
        self.assertFalse(Path(w["path"]).exists())
        self.assertIsNone(repo.git(self.project, "rev-parse", "--verify", "--quiet", w["branch"]))
        w2 = self.work(chat)
        self.room.delete(key, chat.view(0)["work"]["review"])
        self.assertFalse(Path(w2["path"]).exists())

    def test_no_change_removes_the_branch_and_other_clis_cannot_work(self):
        config.CFG["work_mode"] = True
        runners.AGENTS["codex"] = lambda chat, prompt: "nothing to do"
        chat, _ = self.ready_chat()
        chat.start_work("codex")
        self.assertTrue(wait(lambda: chat.state["work"]["status"] == "empty" and not chat.busy))
        self.assertIsNone(repo.git(self.project, "rev-parse", "--verify", "--quiet", chat.state["work"]["branch"]))
        self.assertFalse(work.can_work("gemini"))
        self.assertTrue(work.can_work("claude~2"))


class SecurityTest(unittest.TestCase):
    """Fixes from the security review: batch-file arguments, DNS rebinding, .git files."""

    def test_arguments_to_a_batch_file_must_be_plain(self):
        saved = procs.IS_WIN
        procs.IS_WIN = True  # the rule is about Windows; check it on every system
        try:
            for bad in ("x&calc", 'a" & calc & "', "%PATH%", "a|b", "line\nnext"):
                with self.assertRaises(RuntimeError):
                    procs.check_args(["C:/npm/gemini.cmd", "-p", bad])
            procs.check_args(["C:/npm/codex.CMD", "exec", "-c", 'sandbox_mode="read-only"', "--model", "gpt-5.2"])
            procs.check_args(["C:/bin/codex.exe", "x&calc"])  # an .exe gets its arguments as they are
        finally:
            procs.IS_WIN = saved

    def test_page_fetch_checks_the_address_it_connects_to(self):
        real = socket.getaddrinfo
        answers = iter([[(2, 1, 6, "", ("93.184.215.14", 0))], [(2, 1, 6, "", ("127.0.0.1", 80))]])
        socket.getaddrinfo = lambda *a, **k: next(answers)  # public for the check, local afterwards
        try:
            with self.assertRaisesRegex(ValueError, "only public"):  # refused before connecting, not "refused by 127.0.0.1"
                attachments.fetch_page("http://rebind.example/")
        finally:
            socket.getaddrinfo = real

    def test_git_files_cannot_be_attached(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / ".git").mkdir()
            (project / ".git" / "config").write_text("[remote]\nurl = https://token@example.com\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                repo.read_project_file(project, ".git/config")


class HttpTest(Base):
    def setUp(self):
        super().setUp()
        self.server = server.serve(self.room, 0)
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def request(self, path, body=None, headers=None, key=True):
        url = f"http://127.0.0.1:{self.port}{path}"
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        cookie = {"Cookie": access.set_cookie(self.port, self.server.key).split(";")[0],
                  access.HEADER: access.api_token(self.server.key)} if key else {}
        req = urllib.request.Request(url, data=data, method="POST" if body is not None else "GET",
                                     headers={"Content-Type": "application/json", **cookie, **(headers or {})})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read() or b"{}") if "json" in r.headers.get("Content-Type", "") else r.read()
        except urllib.error.HTTPError as error:
            error.close()
            return error.code, None

    def test_same_origin_and_host_only(self):
        status, _ = self.request("/api/chats/new", {"project": self.pid, "topic": "x"}, {"Origin": "http://evil.example"})
        self.assertEqual(status, 403)
        status, _ = self.request("/api/meta", headers={"Host": f"evil.example:{self.port}"})
        self.assertEqual(status, 403)  # DNS rebinding
        self.assertEqual(self.room.chats, {})

    def test_the_run_key_is_required(self):
        for path in ("/", "/api/meta", "/app.js"):
            self.assertEqual(self.request(path, key=False)[0], 403, path)
        self.assertEqual(self.request("/api/chats/new", {"project": self.pid, "topic": "x"}, key=False)[0], 403)
        self.assertEqual(self.request("/api/meta", headers={"Cookie": f"{access.cookie_name(self.port)}=wrong"},
                                      key=False)[0], 403)
        self.assertEqual(self.room.chats, {})
        self.assertEqual(self.request("/api/hello", key=False), (200, {"app": "tablerond"}))  # nothing else told
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        try:
            conn.request("GET", "/?k=wrong")
            self.assertEqual(conn.getresponse().status, 403)
            conn.close()
            conn.request("GET", f"/?open={access.page_token(self.server.key)}")
            r = conn.getresponse()
            cookie = r.getheader("Set-Cookie")
            self.assertEqual(r.status, 200)  # session.js removes both launch parameters before the first API call
            body = r.read()
            self.assertIn(b"session.js", body)
            self.assertNotIn(self.server.key.encode(), body)
            self.assertIn("HttpOnly", cookie)
            self.assertIn("SameSite=Strict", cookie)
        finally:
            conn.close()
        self.assertNotIn(self.server.key, cookie)
        ui = {"Cookie": cookie.split(";")[0]}
        self.assertEqual(self.request("/", headers=ui, key=False)[0], 200)
        self.assertEqual(self.request("/api/meta", headers=ui, key=False)[0], 403)
        self.assertEqual(self.request("/api/meta", headers={**ui, access.HEADER: access.api_token(self.server.key)}, key=False)[0], 200)

    def test_full_flow_over_http(self):
        status, page = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn(b"app.js", page)
        status, made = self.request("/api/chats/new", {"project": self.pid, "topic": "Topic", "lang": "en"})
        self.assertEqual(status, 200)
        key = made["chat"]
        chat = self.room.chats[key]
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        status, polled = self.request(f"/api/poll?chat={key}&since=0")
        self.assertEqual(polled["chat"]["messages"][0]["text"], "Topic")
        self.assertEqual(polled["chat"]["status"], "paused")
        status, _ = self.request("/api/chat/say", {"chat": key, "text": "More"})
        self.assertEqual(status, 200)
        status, _ = self.request("/api/chat/stop", {"chat": key})
        self.assertTrue(chat.stopped)
        status, tree = self.request("/api/tree")
        self.assertEqual(tree["projects"][0]["chats"][0]["key"], key)
        status, body = self.request(f"/api/export?chat={key}&fmt=md")
        self.assertEqual(status, 200)
        self.assertIn(b"# Topic", body)
        status, found = self.request("/api/search?q=topic")
        self.assertEqual(found["hits"][0]["key"], key)

    def test_bad_input_is_rejected(self):
        self.assertEqual(self.request("/api/chats/new", {"project": self.pid, "topic": " "})[0], 400)
        self.assertEqual(self.request("/api/projects/add", {"path": str(self.project / "missing")})[0], 400)
        self.assertEqual(self.request("/api/poll?chat=../../etc")[0], 404)


class DetectTest(unittest.TestCase):
    def test_newest_version_wins(self):
        versions = {"a": (2, 1, 87), "b": (2, 1, 346), "c": None}
        best, version, listed = clis.pick_latest([Path("a"), Path("b"), Path("c")], lambda p: versions[p.name])
        self.assertEqual(best, Path("b"))
        self.assertEqual(version, (2, 1, 346))
        self.assertEqual(len(listed), 3)
        self.assertEqual(clis.pick_latest([], lambda p: None)[0], None)

    def test_finds_executables_on_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            name = "tablerond-fake-cli"
            exe = Path(tmp) / (name + (".cmd" if config.IS_WIN else ""))
            exe.write_text("@echo 1.2.3\n" if config.IS_WIN else "#!/bin/sh\necho 1.2.3\n", encoding="utf-8")
            exe.chmod(0o755)
            import os
            old = os.environ.get("PATH", "")
            os.environ["PATH"] = tmp + os.pathsep + old
            try:
                found = clis.find_candidates(name)
            finally:
                os.environ["PATH"] = old
            self.assertEqual([p.resolve() for p in found], [exe.resolve()])
            self.assertEqual(clis.probe_version(found[0]), (1, 2, 3))


class UsageTest(unittest.TestCase):
    def test_claude_stream_gives_answer_context_and_quota(self):
        lines = [
            {"type": "system", "subtype": "init", "model": "claude-opus-x", "session_id": "s"},
            {"type": "rate_limit_event", "rate_limit_info": {"unifiedWindows": {
                "five_hour": {"utilization": 0.43, "resetsAt": 100}, "seven_day": {"utilization": 0.76, "resetsAt": 200}}}},
            {"type": "result", "result": "ok", "session_id": "s", "usage": {"iterations": [
                {"input_tokens": 2, "cache_read_input_tokens": 1000, "cache_creation_input_tokens": 500, "output_tokens": 10}]},
             "modelUsage": {"claude-opus-x": {"contextWindow": 1000000}}},
        ]
        result, model, limits = usage.parse_claude_stream("noise\n" + "\n".join(json.dumps(x) for x in lines))
        self.assertEqual(result["result"], "ok")
        self.assertEqual([(w["minutes"], w["used"]) for w in limits["windows"]], [(300, 43.0), (10080, 76.0)])
        ctx = usage.claude_context(result, model)
        self.assertEqual((ctx["used"], ctx["window"]), (1512, 1000000))

    def test_codex_rollout_gives_context_model_and_quota(self):
        events = [
            {"type": "turn_context", "payload": {"cwd": "/x", "model": "gpt-x", "approval_policy": "never"}},
            {"type": "event_msg", "payload": {"type": "token_count", "info": {
                "last_token_usage": {"input_tokens": 900, "output_tokens": 100, "total_tokens": 1000},
                "model_context_window": 272000},
                "rate_limits": {"primary": {"used_percent": 35.0, "window_minutes": 10080, "resets_at": 5}, "plan_type": "plus"}}},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "rollout.jsonl"
            path.write_text("\n".join(json.dumps(e) for e in events), encoding="utf-8")
            info = usage.parse_codex_rollout(path)
        self.assertEqual((info["used"], info["window"], info["model"]), (1000, 272000, "gpt-x"))
        self.assertEqual(info["limits"]["windows"][0]["used"], 35.0)
        self.assertEqual(info["limits"]["plan"], "plus")


class SettingsTest(unittest.TestCase):
    def test_settings_merge_per_agent_and_are_portable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(json.dumps({"port": 9000, "codex": {"effort": "xhigh"}}), encoding="utf-8")
            cfg = config.load_settings(path)
        self.assertEqual(cfg["port"], 9000)
        self.assertEqual(cfg["codex"]["effort"], "xhigh")
        self.assertEqual(cfg["claude"]["model"], "opus")
        self.assertEqual(config.data_dir(None).parent if "TABLEROND_HOME" not in __import__("os").environ else None,
                         config.HOME if "TABLEROND_HOME" not in __import__("os").environ else None)

    def test_system_language_is_supported(self):
        self.assertIn(i18n.system_language(), i18n.LANGUAGES)
        self.assertTrue(i18n.has_owner_mark("x\nВОПРОС ВЛАДЕЛЬЦУ: ?"))
        self.assertTrue(i18n.has_owner_mark("QUESTION FOR USER: ?"))


if __name__ == "__main__":
    unittest.main()
