"""Regression checks for project boundaries, saved state and bounded child output."""
from contextlib import redirect_stdout
import io
import os
import subprocess
import sys
import unittest
from unittest.mock import patch

from test_tablerond import Base, git_repo, wait
from tablerond import __main__ as launcher, api_access, chat, config, i18n, outputs, procs, repo, safeio, team_inputs
from tablerond import work, workspace_git


class ProjectBoundaries(Base):
    def test_attachment_storage_and_chat_root(self):
        config.SETTINGS_PATH = self.project / "private data" / "settings.json"
        config.save_settings()
        cfg = config.SETTINGS_PATH
        (self.project / "ordinary.txt").write_text("ordinary", encoding="utf-8")
        config.CFG["chat_dir"] = "Notes/Chats"
        hidden = config.chat_root(self.project)
        hidden.mkdir(parents=True)
        (hidden / "saved.txt").write_text("saved", encoding="utf-8")
        for versioned in (False, True):
            if versioned and not git_repo(self.project):
                continue
            with self.subTest(git=versioned):
                names = repo.project_files(self.project)
                self.assertIn("ordinary.txt", names)
                for path in (cfg, hidden / "saved.txt"):
                    rel = path.relative_to(self.project).as_posix()
                    self.assertNotIn(rel, names)
                    with self.assertRaises(ValueError):
                        repo.read_project_file(self.project, rel)
                self.assertEqual(repo.project_files(cfg.parent), [])
                self.assertEqual(repo.read_project_file(self.project, "ordinary.txt"), b"ordinary")

    def test_nested_git_history_is_scoped(self):
        if not git_repo(self.project):
            self.skipTest("Git unavailable")
        child = self.project / "child"
        child.mkdir()
        config.SETTINGS_PATH = child / "local" / "settings.json"
        def commit(file, message):
            file.parent.mkdir(exist_ok=True)
            file.write_text(message, encoding="utf-8")
            for args in (["add", "-A"], ["commit", "-qm", message]):
                subprocess.run(["git", "-C", str(self.project), *args], check=True, capture_output=True)
        commit(child / "readme.txt", "selected change")
        commit(self.project / "other.txt", "separate change")
        commit(config.SETTINGS_PATH, "private change")
        commit(config.chat_root(child) / "notes", "conversation change")
        info = repo.git_info(child)
        self.assertEqual([x["subject"] for x in info["commits"]], ["selected change"])
        with patch.object(procs, "MAX_GIT_BYTES", 8):
            for command in (repo.git, work._run, workspace_git._git):
                with self.assertRaises(ValueError):
                    command(child, "rev-parse", "HEAD")
        changes = repo.git_changes(child, "HEAD~4", "HEAD")
        self.assertIn("selected change", changes)
        for marker in ("separate change", "private change", "conversation change"):
            self.assertNotIn(marker, changes)
        self.assertEqual(repo.project_files(child), ["readme.txt"])

    def test_removal_revokes_live_and_cached_chats(self):
        active, key = self.start()
        self.assertTrue(wait(lambda: active.paused and not active.busy))
        other, cached = self.start()
        self.room.stop(cached)
        self.room.chats.pop(cached)
        copy = self.room.peek(cached)
        self.room.tree()
        for c in (active, copy):
            c.api_allowed["sample"] = "default"
            c.api_reviews.pending["fixture"] = {"answer": None, "who": "sample", "kind": "turn"}
        def forget(_):
            for c in (active, copy):
                self.assertTrue(c.stopped)
                self.assertFalse(c.api_allowed or c.api_reviews.pending)
        with patch("tablerond.room.providers.forget_project", side_effect=forget):
            self.room.remove_project(self.pid)
        self.assertFalse(self.room.chats or self.room.copies or self.room.summaries)
        for ref in (key, cached):
            with self.assertRaises(KeyError):
                self.room.active(ref)
        self.assertTrue(other.json_path.is_file())
        self.room.add_project(str(self.project))
        self.assertIsNot(self.room.peek(key), active)

    def test_late_preparation_cannot_outlive_registration(self):
        def late(*_):
            self.room.remove_project(self.pid)
            self.room.add_project(str(self.project))
            return []
        with patch("tablerond.room.prepare_attachments", side_effect=late):
            with self.assertRaises(KeyError):
                self.start()
        self.assertFalse(self.calls or self.room.chats or self.room.chat_folders(self.pid))

    @unittest.skipUnless(os.name == "nt", "Windows handle sharing")
    def test_a_reader_holding_the_file_delays_a_replace_instead_of_losing_it(self):
        path = self.project / "state.json"
        safeio.write_bytes(path, b"old", root=self.project)
        real, calls = os.replace, []

        def busy(*args, **kw):  # the first attempts meet a reader's open handle
            calls.append(1)
            if len(calls) < 3:
                raise PermissionError(5, "Access is denied")
            return real(*args, **kw)
        with patch("tablerond.safeio.os.replace", busy):
            safeio.write_bytes(path, b"new", root=self.project)
        self.assertEqual(path.read_bytes(), b"new")
        self.assertEqual(len(calls), 3)

    def test_a_failed_save_pauses_the_chat_with_a_reason(self):
        c, _ = self.start(max_run=4)
        self.assertTrue(wait(lambda: len(c.state["messages"]) >= 2))
        real = c.save

        def full(*args, **kw):
            if any(m.get("who") == "codex" for m in c.state["messages"]):
                raise OSError(28, "No space left on device")
            return real(*args, **kw)
        # The pause flag is set a moment before the reason is written (the automatic pause may come first):
        # wait for the reason itself.
        with patch.object(c, "save", full):
            self.assertTrue(wait(lambda: c.paused and not c.busy
                                 and c.state["messages"][-1].get("key") == "failed", 10))
        self.assertTrue(c.thread.is_alive())
        self.assertEqual(c.status(), "paused")

    def test_a_failed_save_of_the_automatic_pause_keeps_the_chat_alive(self):
        c, _ = self.start(max_run=1)
        real = c.save

        def full(*args, **kw):
            if any(m.get("key") == "auto_pause" for m in c.state["messages"]):
                raise OSError(28, "No space left on device")
            return real(*args, **kw)
        with patch.object(c, "save", full):
            self.assertTrue(wait(lambda: c.paused and not c.busy
                                 and c.state["messages"][-1].get("key") == "failed", 10))
        self.assertTrue(c.thread.is_alive())
        self.assertEqual(c.status(), "paused")

    @unittest.skipUnless(os.name == "nt", "Windows handle sharing")
    def test_directory_pins_last_until_operation_completes(self):
        parent = self.project / "one" / "two"
        safeio.directory(parent, root=self.project, create=True)
        path = parent / "file"
        safeio.write_bytes(path, b"value", root=self.project)
        with safeio._parent(path, self.project):
            for directory in (parent, parent.parent):
                with self.assertRaises(PermissionError):
                    directory.rename(directory.with_name("moved"))
        parent.rename(parent.with_name("moved"))


class HistoryBoundaries(Base):
    def saved(self):
        folder = self.room.free_folder(self.pid)
        c = chat.Chat.create(folder, self.project, "one", lang="en", first="claude", max_run=1,
                             agents={}, web=True)
        c.state["sessions"]["claude"] = "fixture-1"
        c.state["seen"]["claude"] = 1
        c.save()
        return c

    def test_cli_output_limit_fails_the_whole_turn(self):
        c = self.saved()
        with patch.object(procs, "MAX_CLI_BYTES", 32):
            with self.assertRaisesRegex(ValueError, "output limit"):
                procs.run(c, [sys.executable, "-c", "print('a' * 64)"], "fixture", on_line=lambda line: None)
        self.assertFalse(c.procs)

    def test_only_local_revision_resumes_cli(self):
        c = self.saved()
        local = chat.Chat.load(c.dir, self.project)
        self.assertEqual(local.state["sessions"], c.state["sessions"])
        self.assertTrue(local.state["web"])
        other = self.room.free_folder(self.pid)
        raw = c.json_path.read_bytes()
        (other / "chat.json").write_bytes(raw)
        c.json_path.write_bytes(raw + b"\n")
        for folder in (other, c.dir):
            restored = chat.Chat.load(folder, self.project)
            self.assertFalse(restored.state["sessions"] or restored.state["web"])
            self.assertEqual(restored.state["seen"]["claude"], 0)
            self.assertEqual(restored.state["messages"][0]["text"], "one")
        c.json_path.write_bytes(raw)
        with patch.dict(config.CFG, demo=True):
            self.assertFalse(chat.Chat.load(c.dir, self.project).state["sessions"])

    def test_system_history_and_diagnostics_are_local(self):
        c = self.saved()
        c.system("failed", who="member", error="local diagnostic")
        c.system("save_error", error="local write failure")
        for m in c.state["messages"][1:]:
            self.assertFalse(api_access.include_message(m, {"git": True}))
        prompt = c.prompt("claude", c.state["messages"])
        self.assertNotIn("local diagnostic", prompt)
        self.assertNotIn("local write failure", prompt)
        state = c.state
        state["messages"].append(dict(id=3, t=5, who="system", text="unverified notice", key="stopped",
                                      attachments=[dict(file="notes.txt", name="notes.txt", kind="text")]))
        config.write_json(c.json_path, state)
        restored = chat.Chat.load(c.dir, self.project)
        last = restored.state["messages"][-1]
        self.assertTrue(last["unverified"])
        self.assertEqual(last["text"], "unverified notice")
        self.assertNotIn(last["text"], restored.prompt("claude", restored.state["messages"]))
        self.assertFalse(list(team_inputs._items(restored.state)))
        restored.save()
        self.assertTrue(chat.Chat.load(c.dir, self.project).state["messages"][-1]["unverified"])

    def test_history_metadata_and_search_are_bounded(self):
        c = self.saved()
        c.state.update(title="title" * 1000, mode="?" * 5000,
                       messages=[dict(id=n, t=n, who="owner", text="sample") for n in range(160)])
        config.write_json(c.json_path, c.state)
        summary = self.room.summary(self.pid, c.dir)
        self.assertEqual(summary["mode"], "discuss")
        self.assertEqual(len(summary["title"]), 120)
        hits = self.room.search("sample", limit=3)
        self.assertEqual([hit["id"] for hit in hits], [159, 158, 157])
        self.assertTrue(all(hit["title"] == summary["title"] for hit in hits))

    def test_launch_prints_opener_only(self):
        stream = io.StringIO()
        with (patch.object(launcher, "already_running", return_value=False), patch.object(launcher, "serve"),
              patch.object(launcher, "detect_all"), patch.object(launcher.providers, "reload_profiles"),
              patch.object(launcher.access, "new_key", return_value="sample-value"),
              patch.object(launcher.time, "sleep", side_effect=KeyboardInterrupt), redirect_stdout(stream)):
            launcher.main(["--demo", "--browser", "--data", str(config.storage())])
        self.assertIn("file:", stream.getvalue())
        self.assertNotIn("sample-value", stream.getvalue())
        self.assertNotIn("#key=", stream.getvalue())


class OutputBounds(unittest.TestCase):
    def test_combined_stream_limit_and_exact_bytes(self):
        cmd = [sys.executable, "-c", "import sys; sys.stdout.buffer.write(sys.stdin.buffer.read()); "
               "sys.stderr.buffer.write(b'abc')"]
        data = b"ok\r\n"
        got = procs.capture(cmd, data=data, timeout=5, limit=len(data) + 3)
        self.assertEqual((got.stdout, got.stderr), (data, b"abc"))
        for callback in (None, lambda line: None):
            with self.assertRaisesRegex(ValueError, "output limit"):
                procs.capture(cmd, data=data, timeout=5, limit=len(data) + 2, on_line=callback)

    def test_markers_are_line_scoped(self):
        self.assertIsNone(i18n.DECISION_RE.search("DECISION:\nnext line"))
        self.assertEqual(i18n.DECISION_RE.search(" - **DECISION**: ok\nother")[2], "ok")
        self.assertTrue(i18n.AGREED_RE.search("ok\r\n**AGREED**\r\n"))
        self.assertEqual(outputs.parse_tasks("- [x] **done**  \n-   \n- [ ] later"), ["done", "later"])
