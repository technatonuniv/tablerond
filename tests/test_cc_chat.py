"""CC-CHAT tests with stand-in agents: no Claude/Codex calls, no quota.

Run: python -m unittest discover -s tests -v   (from the project folder)
"""
import json
import sys
import tempfile
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import cc_chat  # noqa: E402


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
        root = Path(self.tmp.name)
        self.project = root / "project"
        self.project.mkdir()
        cc_chat.SETTINGS_PATH = root / "data" / "settings.json"
        cc_chat.CFG.clear()
        cc_chat.CFG.update(cc_chat.load_settings(cc_chat.SETTINGS_PATH))
        cc_chat.CFG.update({"max_run": 3, "turn_timeout_minutes": 1})
        cc_chat.DETECTED.set()
        self.calls = []
        self.saved_agents = dict(cc_chat.AGENTS)

        def fake(who):
            def answer(chat, prompt):
                self.calls.append((who, prompt))
                return f"{who} reply {len(self.calls)}"
            return answer

        cc_chat.AGENTS.update({"claude": fake("claude"), "codex": fake("codex")})
        self.room = cc_chat.Room()
        self.pid = self.room.add_project(str(self.project))["id"]

    def tearDown(self):
        self.room.stop_all()
        cc_chat.AGENTS.update(self.saved_agents)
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
        cc_chat.AGENTS["codex"] = lambda chat, prompt: f"Need a decision.\n{cc_chat.OWNER_MARKS['en']}: yes or no?"
        chat, key = self.start()
        self.assertTrue(wait(lambda: chat.paused and not chat.busy))
        self.assertEqual(self.whos(chat)[-1], "codex")
        self.room.say(key, "Yes")
        self.assertTrue(wait(lambda: len(self.calls) == 2))
        self.assertIn("Yes", self.calls[1][1])

    def test_stop_kills_a_running_reply_and_the_chat_continues_later(self):
        def slow(chat, prompt):
            cc_chat.run(chat, [sys.executable, "-c", "import time; time.sleep(60)"], prompt)
            return "must not reach the transcript"

        cc_chat.AGENTS["claude"] = slow
        chat, key = self.start()
        self.assertTrue(wait(lambda: chat.proc is not None))
        started = time.time()
        self.room.stop(key)
        self.assertTrue(wait(lambda: chat.busy is None, 5))
        self.assertLess(time.time() - started, 5)
        self.assertEqual(chat.state["messages"][-1]["key"], "stopped")
        self.assertNotIn("must not", chat.md_path.read_text(encoding="utf-8"))
        self.assertEqual(self.room.tree()["projects"][0]["chats"][0]["status"], "idle")

        cc_chat.AGENTS["claude"] = lambda chat, prompt: (self.calls.append(("claude", prompt)), "back")[1]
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
        self.assertTrue(first.dir.parent.samefile(self.project / ".cc-chat"))

    def test_agent_failure_is_reported_and_pauses(self):
        def broken(chat, prompt):
            raise RuntimeError("Failed to authenticate")

        cc_chat.AGENTS["claude"] = broken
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
        saved = json.loads(cc_chat.SETTINGS_PATH.read_text(encoding="utf-8"))
        self.assertEqual(saved["projects"], [str(self.project.resolve())])
        self.room.remove_project(self.pid)
        self.assertEqual(self.room.tree()["projects"], [])
        self.assertTrue(chat.dir.exists())  # removing from the list keeps the files


class HttpTest(Base):
    def setUp(self):
        super().setUp()
        self.server = cc_chat.serve(self.room, 0)
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        super().tearDown()

    def request(self, path, body=None, headers=None):
        url = f"http://127.0.0.1:{self.port}{path}"
        data = None if body is None else json.dumps(body, ensure_ascii=False).encode("utf-8")
        req = urllib.request.Request(url, data=data, method="POST" if body is not None else "GET",
                                     headers={"Content-Type": "application/json", **(headers or {})})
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

    def test_bad_input_is_rejected(self):
        self.assertEqual(self.request("/api/chats/new", {"project": self.pid, "topic": " "})[0], 400)
        self.assertEqual(self.request("/api/projects/add", {"path": str(self.project / "missing")})[0], 400)
        self.assertEqual(self.request("/api/poll?chat=../../etc")[0], 404)


class DetectTest(unittest.TestCase):
    def test_newest_version_wins(self):
        versions = {"a": (2, 1, 87), "b": (2, 1, 346), "c": None}
        best, version, listed = cc_chat.pick_latest([Path("a"), Path("b"), Path("c")], lambda p: versions[p.name])
        self.assertEqual(best, Path("b"))
        self.assertEqual(version, (2, 1, 346))
        self.assertEqual(len(listed), 3)
        self.assertEqual(cc_chat.pick_latest([], lambda p: None)[0], None)

    def test_finds_executables_on_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            name = "cc-chat-fake-cli"
            exe = Path(tmp) / (name + (".cmd" if cc_chat.IS_WIN else ""))
            exe.write_text("@echo 1.2.3\n" if cc_chat.IS_WIN else "#!/bin/sh\necho 1.2.3\n", encoding="utf-8")
            exe.chmod(0o755)
            import os
            old = os.environ.get("PATH", "")
            os.environ["PATH"] = tmp + os.pathsep + old
            try:
                found = cc_chat.find_candidates(name)
            finally:
                os.environ["PATH"] = old
            self.assertEqual([p.resolve() for p in found], [exe.resolve()])
            self.assertEqual(cc_chat.probe_version(found[0]), (1, 2, 3))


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
        result, model, limits = cc_chat.parse_claude_stream("noise\n" + "\n".join(json.dumps(x) for x in lines))
        self.assertEqual(result["result"], "ok")
        self.assertEqual([(w["minutes"], w["used"]) for w in limits["windows"]], [(300, 43.0), (10080, 76.0)])
        ctx = cc_chat.claude_context(result, model)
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
            info = cc_chat.parse_codex_rollout(path)
        self.assertEqual((info["used"], info["window"], info["model"]), (1000, 272000, "gpt-x"))
        self.assertEqual(info["limits"]["windows"][0]["used"], 35.0)
        self.assertEqual(info["limits"]["plan"], "plus")


class SettingsTest(unittest.TestCase):
    def test_settings_merge_per_agent_and_are_portable(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.json"
            path.write_text(json.dumps({"port": 9000, "codex": {"effort": "xhigh"}}), encoding="utf-8")
            cfg = cc_chat.load_settings(path)
        self.assertEqual(cfg["port"], 9000)
        self.assertEqual(cfg["codex"]["effort"], "xhigh")
        self.assertEqual(cfg["claude"]["model"], "opus")
        self.assertEqual(cc_chat.data_dir(None).parent if "CC_CHAT_HOME" not in __import__("os").environ else None,
                         cc_chat.HOME if "CC_CHAT_HOME" not in __import__("os").environ else None)

    def test_system_language_is_ru_or_en(self):
        self.assertIn(cc_chat.system_language(), ("ru", "en"))
        self.assertTrue(cc_chat.has_owner_mark("x\nВОПРОС ВЛАДЕЛЬЦУ: ?"))
        self.assertTrue(cc_chat.has_owner_mark("QUESTION FOR USER: ?"))


if __name__ == "__main__":
    unittest.main()
