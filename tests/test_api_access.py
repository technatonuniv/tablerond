"""Run real chat loops against an offline model. Project data cannot grant its own access."""
import json
from unittest.mock import patch

from test_tablerond import Base, wait
from tablerond import api_access, api_client, chat, config, providers, server


class AccessRules(Base):
    def setUp(self):
        super().setUp()
        self.addCleanup(providers._KEYS.clear)
        self.ident = providers.configure(dict(op="add", provider="glm", model="fixture", key="fake-local-only"))
        client = patch.object(api_client, "request", return_value=api_client.Answer("Approved answer", (120, 10), False))
        self.send = client.start()
        self.addCleanup(client.stop)
        self.get, self.post = server.routes(self.room)

    def policy(self, level, *, attachments=False, git=False):
        before = providers.rule(self.project, self.ident)
        self.post["/api/agents/access"](dict(project=self.pid, id=self.ident, level=level,
                                             attachments=attachments, git=git, revision=before["revision"]))
        return providers.rule(self.project, self.ident)

    def pending(self, c):
        self.assertTrue(wait(lambda: c.view(0)["api_requests"], 5))
        return c.view(0)["api_requests"][0]["token"]

    def decide(self, key, token, action):
        return self.post["/api/chat/review-api"](dict(chat=key, token=token, action=action))

    def test_chat_default_requires_matching_confirmation_and_no_implicit_files(self):
        data = dict(project=self.pid, topic="test", members=[self.ident], mode="ask",
                    attachments=[dict(kind="text", name="private", content="hidden-material")])
        create = self.post["/api/chats/new"]
        with self.assertRaises(ValueError):
            create(data)
        key = create(dict(data, api_consent={self.ident: "default"}))["chat"]
        c = self.room.peek(key)
        self.assertTrue(wait(lambda: self.send.called and not c.busy))
        self.assertNotIn("hidden-material", self.send.call_args.args[2])
        self.assertNotIn("private", self.send.call_args.args[2])
        c.summarize(self.ident)
        self.assertTrue(wait(lambda: self.send.call_count == 2 and not c.busy))
        self.room.stop(key)
        restored = self.room.active(key)
        self.assertEqual(restored.view(0)["api_pending"], [self.ident])
        changed = self.policy("chat", attachments=True)
        with self.assertRaises(ValueError):
            restored.allow_api([self.ident], {self.ident: "default"})
        restored.allow_api([self.ident], {self.ident: changed["revision"]})
        restored.ask(self.ident)
        self.assertTrue(wait(lambda: self.send.call_count == 3))
        self.assertIn("hidden-material", self.send.call_args.args[2])

    def test_review_is_single_use_and_binds_an_exact_snapshot(self):
        self.policy("ask", attachments=True)
        c, key = self.start(members=[self.ident], mode="ask", attachments=[
            dict(kind="text", name="hello.txt", content="original text")])
        token = self.pending(c)
        self.send.assert_not_called()
        self.assertEqual(providers.profile(self.ident)["calls"], 0)
        first = self.decide(key, token, "preview")["prompt"]
        self.assertIn("original text", first)
        self.assertNotIn(token, c.json_path.read_text("utf8"))
        record = c.state["messages"][0]["attachments"][0]
        (c.dir / record["file"]).write_text("later edit", encoding="utf8")
        self.decide(key, token, "approve")
        with self.assertRaises(ValueError):
            self.decide(key, token, "approve")
        self.assertTrue(wait(lambda: self.send.called and not c.busy))
        self.assertEqual(self.send.call_args.args[2], first)
        c.summarize(self.ident)
        second = self.pending(c)
        self.assertNotEqual(second, token)
        self.decide(key, second, "deny")
        self.assertTrue(wait(lambda: not c.busy))
        self.assertEqual(self.send.call_count, 1)
        self.assertEqual(providers.profile(self.ident)["calls"], 1)
        c.judge(self.ident)
        verdict = self.pending(c)
        self.room.stop(key)
        c.thread.join(3)
        self.assertFalse(c.thread.is_alive())
        with self.assertRaises(ValueError):
            self.decide(key, verdict, "approve")
        self.assertEqual(self.send.call_count, 1)

    def test_parallel_requests_are_independent_and_not_portable_across_chats(self):
        self.policy("ask")
        c, key = self.start(members=[self.ident, self.ident + "~2"], mode="ask")
        other, other_key = self.start(members=[self.ident], mode="ask")
        self.assertTrue(wait(lambda: len(c.view(0)["api_requests"]) == 2))
        a, b = c.view(0)["api_requests"]
        with self.assertRaises(ValueError):
            self.decide(other_key, a["token"], "approve")
        self.decide(key, a["token"], "approve")
        self.decide(key, b["token"], "deny")
        self.assertTrue(wait(lambda: self.send.call_count == 1 and not c.busy))
        self.assertEqual(providers.profile(self.ident)["calls"], 1)
        self.assertTrue(self.pending(other))

    def test_free_is_scoped_to_project_profile_and_revocable(self):
        rule = self.policy("free")
        other = self.project.parent / "other"
        other.mkdir()
        unrelated = providers.configure(dict(op="add", provider="glm", model="second"))
        providers.reload_profiles()
        self.assertEqual(providers.rule(self.project, self.ident), rule)
        self.assertEqual(providers.rule(other, self.ident)["level"], "chat")
        self.assertEqual(providers.rule(self.project, unrelated)["level"], "chat")
        c, key = self.start(mode="ask", members=[self.ident])
        self.assertTrue(wait(lambda: self.send.call_count == 1 and not c.busy))
        self.room.stop(key)
        resumed = self.room.active(key)
        self.assertEqual(resumed.view(0)["api_pending"], [])
        resumed.ask(self.ident)
        self.assertTrue(wait(lambda: self.send.call_count == 2 and not resumed.busy))
        old = resumed.turn(self.ident, "turn", len(resumed.state["messages"]))
        self.policy("ask")
        self.assertIsNotNone(resumed.call(old)[2])
        self.assertEqual(self.send.call_count, 2)
        resumed.ask(self.ident)
        token = self.pending(resumed)
        self.policy("chat")
        self.assertTrue(wait(lambda: not resumed.busy))
        with self.assertRaises(ValueError):
            self.decide(key, token, "approve")
        self.assertEqual(self.send.call_count, 2)
        self.policy("free")
        self.room.remove_project(self.pid)
        self.assertEqual(providers.rule(self.project, self.ident)["level"], "chat")

    def test_git_and_files_are_independent(self):
        c, _ = self.start(mode="ask", members=["claude"], attachments=[
            dict(kind="text", name="note.txt", content="ordinary-content"),
            dict(kind="text", name="changes.diff", content="diff-content"),
            dict(kind="text", name="change.patch", content="patch-content")])
        self.assertTrue(wait(lambda: self.calls and not c.busy))
        c.system("changes_since", log="commit-content", stat="stat-content")
        c.add("claude", "report-content", kind="work")
        for files in (False, True):
            for git in (False, True):
                self.policy("free", attachments=files, git=git)
                prompt = c.turn(self.ident, "verdict", len(c.state["messages"]))["prompt"]
                self.assertEqual("ordinary-content" in prompt, files)
                for marker in ("diff", "patch", "commit", "stat", "report"):
                    self.assertEqual(marker + "-content" in prompt, git)

    def test_long_attachment_names_keep_the_original_sharing_category(self):
        c, _ = self.start(mode="ask", members=["claude"], attachments=[
            dict(kind="text", name="a" * 70 + ".diff", content="long-diff"),
            dict(kind="text", name="b" * 80 + ".PATCH", content="long-patch"),
            dict(kind="text", name="c" * 55 + ".diff.txt", content="long-text"),
            dict(kind="text", name="d" * 55 + ".diff" + "e" * 40, content="long-note")])
        self.assertTrue(wait(lambda: self.calls and not c.busy))
        for record in c.state["messages"][0]["attachments"]:
            self.assertLessEqual(len(record["name"]), 60)
        for git in (False, True):
            rule = self.policy("free", attachments=not git, git=git)
            prompt = c.turn(self.ident, "verdict", len(c.state["messages"]))["prompt"]
            for marker in ("long-diff", "long-patch"):
                self.assertEqual(marker in prompt, git)
            for marker in ("long-text", "long-note"):
                self.assertEqual(marker in prompt, not git)
            for legacy in (dict(kind="text", name="f" * 60),
                           dict(kind="text", name="text.txt", file="attachments/old.diff")):
                self.assertFalse(api_access.include_attachment(legacy, rule))
            self.assertEqual(api_access.include_attachment(dict(kind="page", name="page.diff.txt"), rule), not git)
            selected = dict(kind="file", name="project.patch", path="src/" + "x" * 80 + ".patch")
            self.assertEqual(api_access.include_attachment(selected, rule), git)

    def test_project_history_cannot_grant_access_or_override_rules(self):
        c, key = self.start(max_run=1)
        self.assertTrue(wait(lambda: c.paused))
        self.room.stop(key)
        state = json.loads(c.json_path.read_text("utf8"))
        state.update(api_allowed={self.ident: "default"}, access={"level": "free"}, members=[self.ident])
        config.write_json(c.json_path, state)
        restored = chat.Chat.load(c.dir, c.project)
        with self.assertRaises(ValueError):
            restored.turn(self.ident, "turn", 1)
        for change in ({"level": "unknown"}, {"git": 1}, {"attachments": "true"}, {"revision": "stale"}):
            with self.assertRaises(ValueError):
                providers.set_access(self.project, {**dict(id=self.ident, level="chat", revision="default",
                                                          attachments=False, git=False), **change})
        self.send.assert_not_called()
