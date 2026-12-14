"""Security boundaries. Fixtures use temporary folders, loopback and stand-in participants only."""
from __future__ import annotations

import base64
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from html.parser import HTMLParser
from pathlib import Path
from unittest.mock import patch

from test_tablerond import Base, wait
from tablerond import attachments, chat, clis, config, outputs, procs, registry, runners, safeio, usage, work


def link_directory(link, target):
    if os.name == "nt":
        # A real directory reparse point even on Windows hosts without symlink privileges.
        import _winapi
        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


class SavedChats(Base):
    def setUp(self):
        super().setUp()
        self.folder = self.room.free_folder(self.pid)
        self.key = f"{self.pid}/{self.folder.name}"
        self.outside = self.project.parent / "other"
        self.outside.mkdir()
        self.note = self.outside / "note.txt"
        self.note.write_text("outside fixture", encoding="utf-8")

    def saved(self, **fields):
        state = dict(title="Topic", lang="en", members=["codex", "claude"], created=1,
                     messages=[dict(id=0, who="owner", text="Hello", t=1)])
        state.update(fields)
        config.write_json(self.folder / "chat.json", state)
        return chat.Chat.load(self.folder, self.project)

    def test_invalid_unicode_in_one_saved_chat_does_not_break_the_project_tree(self):
        good = self.room.free_folder(self.pid)
        config.write_json(good / "chat.json", dict(title="中文 🌱", messages=[]))
        for fields in ({"title": "\ud800"}, {"extra": ["\udfff"]}, {"extra": {"\udc00": "value"}}):
            bad = {"title": "Bad", "messages": [], **fields}
            (self.folder / "chat.json").write_text(json.dumps(bad), encoding="utf-8")
            tree = self.room.tree()
            json.dumps(tree, ensure_ascii=False).encode("utf-8")
            self.assertEqual([x["title"] for x in tree["projects"][0]["chats"]], ["中文 🌱"])
            with self.assertRaises(ValueError):
                chat.Chat.load(self.folder, self.project)

    def test_history_budget_bounds_file_reads_and_preserves_the_tail(self):
        c = self.saved()
        record = attachments.save_attachments(self.folder, [dict(kind="text", name="test.txt", content="hello")])
        msg = dict(who="owner", text="recent", attachments=record)
        part = c.render(msg)
        fresh = [msg] * 25
        with patch.object(chat, "read_attachment", wraps=chat.read_attachment) as read:
            with patch.object(chat, "GENERIC_HISTORY_CHARS", len(part) + 3):
                result = c._history(fresh, True, False, None, [])
                self.assertEqual(result, "…\n" + part[-1:] + "\n\n" + part)
                self.assertEqual(read.call_count, 2)
            read.reset_mock()
            with patch.object(chat, "MAX_SESSION_CHARS", len(part)):
                with self.assertRaises(ValueError):
                    c._history(fresh, False, False, None, [])
                self.assertEqual(read.call_count, 1)
        self.assertEqual(c._history([msg, msg], False, False, None, []), part + "\n\n" + part)

    def test_history_only_sends_images_from_retained_messages_in_order(self):
        c = self.saved()
        data = base64.b64encode(b"\x89PNG123").decode()
        files = attachments.save_attachments(self.folder, [
            dict(kind="image", name=f"im{i}", data=data) for i in range(3)])
        messages = [dict(who="owner", text="", attachments=[a]) for a in files]
        tail = "\n\n".join(c.render(m) for m in messages[1:])
        images = []
        with patch.object(chat, "GENERIC_HISTORY_CHARS", len(tail)):
            self.assertEqual(c._history(messages, True, False, None, images), "…\n" + tail)
        self.assertEqual(images, [str(c.dir / a["file"]) for a in files[1:]])

    def test_restored_queue_cannot_create_a_work_grant_or_dispatch_a_call(self):
        for kind in ("work", "turn", "redo", "summary", "unknown"):
            loaded = self.saved(queue=[dict(kind=kind, who="codex")],
                                work=dict(status="running", path=str(self.outside), branch="topic"))
            self.assertEqual(loaded.state["queue"], [])
            self.assertFalse(loaded.has_work())
            self.assertEqual(loaded.work_view()["status"], "unverified")
            with self.assertRaises(ValueError):
                loaded.turn("codex", "work", 1)
        loaded = self.room.active(self.key)
        time.sleep(0.12)
        self.assertFalse(self.calls)
        self.room.say(self.key, "@codex Please continue")
        self.assertTrue(wait(lambda: len(self.calls) == 1 and not loaded.busy))
        self.assertNotIn("implementer", self.calls[0][1])
        self.assertTrue(self.note.is_file())

    def test_unregistered_work_never_reaches_git_or_recursive_delete(self):
        self.saved(work=dict(path=str(self.outside), branch="topic", base="a" * 40, by="codex",
                             status="ready", token="f" * 32))
        with patch.object(work, "_run") as git:
            for decision in ("keep", "apply", "drop", "refresh"):
                with self.assertRaises(ValueError):
                    self.room.resolve_work(self.key, decision, "wrong")
            self.room.delete(self.key)
            git.assert_not_called()
        self.assertTrue(self.note.is_file())
        self.assertTrue((self.folder.parent / ".trash" / self.folder.name / "chat.json").is_file())

    def test_file_boundaries_apply_to_prompt_image_download_and_fork(self):
        records = [dict(kind="text", name="ok.txt", content="inside"),
                   dict(kind="image", name="im.png", data=base64.b64encode(b"\x89PNG123").decode())]
        saved = attachments.save_attachments(self.folder, records, self.project)
        c = self.saved(messages=[dict(id=0, who="owner", text="", t=1, attachments=saved)])
        turn = c.turn("codex", "turn", 1)
        self.assertIn("inside", turn["prompt"])
        self.assertEqual(len(turn["images"]), 1)
        fork = self.room.peek(self.room.fork(self.key, 0))
        self.assertIn("inside", fork.turn("claude", "turn", 1)["prompt"])
        for bad in (str(self.note), "../note.txt", "attachments/../chat.json", "attachments/sub/file",
                    "attachments/file:stream", "attachments/NUL.txt", "attachments/..\\note.txt"):
            for kind in ("text", "image"):
                with self.subTest(path=bad, kind=kind):
                    m = dict(id=0, who="owner", text="", t=1, attachments=[dict(kind=kind, name="sample", file=bad)])
                    loaded = self.saved(messages=[m])
                    with self.assertRaises(ValueError):
                        loaded.turn("codex", "turn", 1)
        self.room.copies.clear()
        with self.assertRaises(ValueError):
            self.room.fork(self.key, 0)
        self.assertEqual(self.note.read_text(encoding="utf-8"), "outside fixture")

    def test_reader_rechecks_size_and_file_type(self):
        items = attachments.save_attachments(self.folder, [dict(kind="text", name="x", content="ok")], self.project)
        path = self.folder / items[0]["file"]
        path.write_bytes(b"x" * (config.MAX_TEXT_ATTACHMENT + 1))
        with self.assertRaises(ValueError):
            attachments.read_attachment(self.folder, self.project, items[0])
        path.write_bytes(b"bad")
        with self.assertRaises(ValueError):
            attachments.read_attachment(self.folder, self.project, dict(items[0], kind="image"))

    def test_only_a_private_image_snapshot_reaches_the_runner(self):
        image = b"\x89PNG123"
        item = dict(kind="image", name="picture.png", data=base64.b64encode(image).decode())
        records = attachments.save_attachments(self.folder, [item], self.project)
        c = self.saved(messages=[dict(id=0, who="owner", text="test", t=1, attachments=records)])
        turn = c.turn("codex", "turn", 1)
        original = self.folder / records[0]["file"]
        snapshots = []

        def verify(c, prompt):
            copy = Path(c.extras["codex"]["images"][0])
            snapshots.append(copy)
            self.assertIn(str(copy), prompt)
            self.assertTrue(copy.is_relative_to(config.storage()))
            original.write_bytes(b"changed")
            self.assertEqual(copy.read_bytes(), image)
            return "OK"

        runners.AGENTS["codex"] = verify
        self.assertEqual(c.call(turn)[1:], ("OK", None))
        self.assertFalse(snapshots[0].exists())
        self.assertIsNotNone(c.call(turn)[2])
        self.assertEqual(len(snapshots), 1)

    def test_project_attachment_is_scoped_to_the_picker_project(self):
        (self.project / "readme.txt").write_text("contents", encoding="utf-8")
        item = dict(kind="file", name="readme", path="readme.txt", project="other")
        self.saved()
        with self.assertRaises(ValueError):
            self.room.new_chat(self.pid, "one", attachments=[item])
        with self.assertRaises(ValueError):
            self.room.say(self.key, "two", [item])
        item["project"] = self.pid
        self.room.say(self.key, "three", [item])
        self.assertTrue(wait(lambda: self.calls))
        self.assertIn("contents", self.calls[0][1])

    def test_reparse_points_or_symlink_parents_block_all_access(self):
        c = self.saved()
        link_directory(self.folder / "attachments", self.outside)
        a = dict(name="note", file="attachments/note.txt", kind="text")
        with self.assertRaises(ValueError):
            c.render(dict(who="owner", text="", attachments=[a]))
        with self.assertRaises(ValueError):
            attachments.save_attachments(self.folder, [dict(kind="text", content="no")], self.project)
        link_directory(self.folder.parent / ".trash", self.outside)
        with self.assertRaises(ValueError):
            self.room.delete(self.key)
        self.assertTrue(self.folder.exists())
        self.assertEqual(list(self.outside.iterdir()), [self.note])

    def test_linked_chat_directory_is_never_followed(self):
        link_directory(self.folder.parent / "linked", self.outside)
        key = self.pid + "/linked"
        with self.assertRaises(ValueError):
            self.room.peek(key)
        with self.assertRaises(ValueError):
            self.room.delete(key)
        self.assertEqual(self.room.tree()["projects"][0]["chats"], [])
        self.assertTrue(self.note.is_file())

    def test_linked_files_and_predictable_temporary_names(self):
        c = self.saved()
        os.link(self.note, self.project / "PLAN.md")
        with self.assertRaises(ValueError):
            outputs.save_plan(c, ["task"], overwrite=True)
        for temp in ("chat.json.tmp", "transcript.md.tmp"):
            os.link(self.note, self.folder / temp)
        c.save()
        os.link(self.note, self.folder / "summary.md")
        with self.assertRaises(ValueError):
            safeio.write_bytes(self.folder / "summary.md", b"no", root=self.project)
        os.link(self.note, self.project / "TABLEROND_DEMO.md")
        with patch.object(runners, "current_workdir", return_value=self.project), patch.object(c.lock, "wait_for", return_value=False):
            with self.assertRaises(FileExistsError):
                runners.demo_agent("codex")(c, "demo")
        self.assertEqual(self.note.read_text(encoding="utf-8"), "outside fixture")

    def test_lock_never_creates_a_file_through_an_existing_link(self):
        lock = self.folder / "ledger.lock"
        missing = self.outside / "missing.lock"
        try:
            lock.symlink_to(missing)
        except OSError:
            link_directory(lock, self.outside)
        with self.assertRaises(ValueError):
            with safeio.data_lock(lock):
                self.fail("unexpected lock")
        self.assertFalse(missing.exists())

    def test_exclusive_write_never_replaces_a_competing_entry(self):
        path = self.folder / "fresh.txt"
        if os.name == "nt":
            rename = os.rename

            def concurrent_writer(source, dest):
                self.assertEqual(dest, path)
                path.write_bytes(b"first")
                return rename(source, dest)

            with patch.object(os, "rename", side_effect=concurrent_writer), self.assertRaises(FileExistsError):
                safeio.write_bytes(path, b"second", replace=False)
        else:
            path.write_bytes(b"first")
            with self.assertRaises(FileExistsError):
                safeio.write_bytes(path, b"second", replace=False)
        self.assertEqual(path.read_bytes(), b"first")
        self.assertFalse(list(self.folder.glob(".tablerond-*.tmp")))

    def test_dangling_file_link_cannot_create_an_external_plan(self):
        plan = self.project / "PLAN.md"
        missing = self.outside / "missing.md"
        c = self.saved()
        try:
            plan.symlink_to(missing)
        except OSError:
            # Even without file symlink privileges, a non-file reparse point must never be opened for writing.
            link_directory(plan, self.outside)
            with self.assertRaises(ValueError):
                outputs.save_plan(c, ["task"])
        else:
            with self.assertRaises(FileExistsError):
                outputs.save_plan(c, ["task"])
        with self.assertRaises(ValueError):
            outputs.save_plan(c, ["task"], overwrite=True)
        self.assertFalse(missing.exists())

    def test_language_and_cli_inputs_from_disk_are_validated(self):
        c = self.saved(lang='xx" invalid="unused', agents={"codex": {"model": "--not-a-model"}},
                       sessions={"codex": "--not-a-session"}, git_head="--invalid")
        self.assertNotIn("codex", c.state["sessions"])
        self.assertEqual(c.state["agents"]["codex"]["model"], "")
        self.assertIsNone(c.state["git_head"])
        for lang, expected in (('xx" invalid="unused', "en"), ("en", "en"), ("ru", "ru")):
            c.state["lang"] = lang
            page = outputs.export_html(c)
            parser = HTMLParser()
            tags = []
            parser.handle_starttag = lambda tag, attrs: tags.append((tag, attrs))
            parser.feed(page)
            self.assertEqual(tags[0], ("html", [("lang", expected)]))
            self.assertFalse(any(tag == "script" for tag, _ in tags))
            self.assertIn("default-src 'none'", page)

    def test_bad_history_cannot_break_the_tree_or_reduce_spend(self):
        for bad in (dict(spent={"tokens": -1}), dict(spent={"by": {"codex": {"usd": -2}}}),
                    dict(spent={"usd": "wrong"}), dict(messages=[None]), dict(updated="invalid")):
            with self.assertRaises(ValueError):
                self.saved(**bad)
            self.assertEqual(self.room.tree()["projects"][0]["chats"], [])
        self.saved()
        self.assertEqual(len(self.room.tree()["projects"][0]["chats"]), 1)

    def test_blocked_summary_file_does_not_kill_discussion(self):
        self.saved()
        os.link(self.note, self.folder / "summary.md")
        c = self.room.active(self.key)
        c.summarize("claude")
        self.assertTrue(wait(lambda: c.state["messages"][-1].get("key") == "save_error"))
        self.assertTrue(c.thread.is_alive())
        self.assertEqual(self.note.read_text(encoding="utf-8"), "outside fixture")


class Turns(Base):
    def test_parallel_seats_share_one_reservation(self):
        config.CFG["daily_limits"] = {"codex": 1}
        c, _ = self.start(mode="ask", members=["codex", "codex~2"])
        self.assertTrue(wait(lambda: self.calls and not c.busy))
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(usage.calls_today("codex"), 1)
        self.assertIn("limit", [m.get("key") for m in c.state["messages"]])
        c.summarize("codex")
        self.assertTrue(wait(lambda: c.summary_by is None))
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(usage.calls_today("codex"), 1)

    def test_reservations_across_chats_are_atomic(self):
        config.CFG["daily_limits"] = {"codex": 2}
        with ThreadPoolExecutor(max_workers=8) as pool:
            self.assertEqual(sum(pool.map(usage.reserve_call, ["codex"] * 8)), 2)
        self.assertEqual(usage.calls_today("codex"), 2)
        with self.assertRaises(ValueError):
            runners.test_agent("codex")

    def test_servers_sharing_data_do_not_both_reserve_last_call(self):
        source = """import sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from tablerond import config, usage
config.SETTINGS_PATH=Path(sys.argv[2])
config.CFG['daily_limits']={'codex':1}
print(usage.reserve_call('codex'))"""

        def reserve(_):
            cmd = [sys.executable, "-I", "-B", "-c", source, str(Path(__file__).resolve().parents[1]),
                   str(config.SETTINGS_PATH)]
            return subprocess.check_output(cmd, timeout=30).strip()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sorted(pool.map(reserve, range(2))), [b"False", b"True"])
        self.assertEqual(usage.calls_today("codex"), 1)

    def test_consensus_cannot_spend_past_budget(self):
        def agree(c, prompt):
            self.calls.append(prompt)
            c.add_spend(procs.current_member(""), 1)
            return "AGREED"
        runners.AGENTS.update(claude=agree, codex=agree)
        c, _ = self.start(budget={"tokens": 2})
        self.assertTrue(wait(lambda: c.paused and c.state["messages"][-1].get("key") == "budget"))
        self.assertEqual(len(self.calls), 2)
        self.assertFalse((c.dir / "summary.md").exists())
        c.update(budget={"tokens": 3})
        c.summarize()
        self.assertTrue(wait(lambda: (c.dir / "summary.md").exists()))
        self.assertEqual(len(self.calls), 3)

    def test_demo_covers_custom_agents_and_test_button(self):
        config.CFG["demo"] = True
        spec = registry.add_custom_agent({"name": "Echo", "command": "example-cli"})
        with patch.object(runners, "run") as launch, patch.object(clis, "probe_version") as probe:
            clis.detect_all()
            self.assertTrue(runners.test_agent("echo")["ok"])
            with self.assertRaises(ValueError):
                clis.start_login("codex")
            c, _ = self.start(mode="ask", members=["echo", "codex"])
            self.assertTrue(wait(lambda: len(c.state["messages"]) >= 3 and not c.busy))
            replies = [m for m in c.state["messages"] if m["who"] in c.members]
            self.assertEqual(len(replies), 2)
            self.assertTrue(all("demo reply" in m["text"] for m in replies))
            launch.assert_not_called()
            probe.assert_not_called()
        self.assertFalse(spec["verified"])
        self.assertFalse(usage.usage_path().exists())

    def test_prompt_is_never_an_argument(self):
        with self.assertRaises(ValueError):
            registry.add_custom_agent({"name": "Echo", "command": "echo", "prompt": "arg"})
        spec = registry.add_custom_agent({"name": "Echo", "command": "echo-cli"})
        c = chat.Chat(self.project, self.project, {"title": "test", "members": ["echo"]})
        with patch.object(runners, "agent_exe", return_value="example-cli"), patch.object(runners, "run") as launch:
            spec["prompt"] = "arg"  # pre-upgrade setting
            with self.assertRaises(RuntimeError):
                runners.ask_generic(c, "private fixture", "echo")
            launch.assert_not_called()
            spec["prompt"] = "stdin"
            launch.return_value = subprocess.CompletedProcess([], 0, stdout="OK")
            self.assertEqual(runners.ask_generic(c, "private fixture", "echo"), "OK")
            _, command, prompt, *_ = launch.call_args.args
            self.assertEqual(command, ["example-cli"])
            self.assertEqual(prompt, "private fixture")

    def test_claude_tools_are_explicit_and_projects_cannot_supply_extra_permissions(self):
        c = chat.Chat(self.project, self.project, {"title": "test", "members": ["claude"]})
        done = subprocess.CompletedProcess([], 0, stdout='{"type":"result","result":"OK"}')
        with patch.object(runners, "agent_exe", return_value="example-cli"), \
                patch.object(runners, "run", return_value=done) as launch:
            for writable in (False, True):
                cwd = self.project if writable else None
                with patch.object(runners, "current_workdir", return_value=cwd):
                    self.assertEqual(runners.ask_claude(c, "fixture"), "OK")
                args = launch.call_args.args[1]
                self.assertIn("--strict-mcp-config", args)
                self.assertEqual(args[args.index("--setting-sources") + 1], "user")
                tools = args[args.index("--tools") + 1].split(",")
                self.assertEqual("Write" in tools, writable)
                self.assertEqual("Edit" in tools, writable)
                self.assertNotIn("WebFetch", tools)
                bash = [rule for rule in args if rule.startswith("Bash(")]
                self.assertTrue(bash)
                self.assertTrue(all("*" not in rule and rule.startswith("Bash(git ") for rule in bash))
