"""Git recovery and review binding on a disposable two-commit repository."""
from pathlib import Path
import subprocess
import threading
from unittest.mock import patch

from test_tablerond import Base, git_repo, wait
from tablerond import config, procs, repo, room, runners, work


class WorkSafety(Base):
    def setUp(self):
        super().setUp()
        if not git_repo(self.project):
            self.skipTest("git is not installed")
        config.CFG["work_mode"] = True
        self.chat, self.key = self.start(max_run=1)
        self.assertTrue(wait(lambda: self.chat.paused and not self.chat.busy))
        self.cid = self.chat.dir.name

    def begin(self, callback=None, expected="ready"):
        def implement(c, prompt):
            dest = procs.current_workdir()
            if callback:
                callback(dest)
            else:
                (dest / "new.txt").write_bytes(b"reviewed\n")
            return "OK"

        runners.AGENTS["codex"] = implement
        self.chat.start_work("codex")
        self.assertTrue(wait(lambda: self.chat.work_view()["status"] != "running", 30), self.chat.work_view())
        self.assertEqual(self.chat.work_view()["status"], expected, self.chat.work_view())
        return self.chat.state["work"]

    def test_scoped_record_rejects_other_chat_path_and_branch(self):
        info = self.begin()
        for cid, edits in ((self.cid + "2", {}), (self.cid, {"path": str(self.project)}),
                           (self.cid, {"branch": "unrelated"}), (self.cid, {"base": "a" * 40})):
            with self.assertRaises(ValueError):
                work.drop(self.project, cid, dict(info, **edits))
        self.assertTrue((Path(info["path"]) / "new.txt").is_file())
        self.assertTrue((self.project / "a.py").is_file())
        self.assertIsNotNone(repo.git(self.project, "rev-parse", "--verify", info["branch"]))

    def test_unregistered_removal_is_not_retried_with_a_filesystem_delete(self):
        info = self.begin()
        execute = work._run

        def fail_remove(project, *args, **kw):
            if args[:2] == ("worktree", "remove"):
                return subprocess.CompletedProcess(args, 1, b"", b"fixture refusal")
            return execute(project, *args, **kw)
        with patch.object(work, "_run", side_effect=fail_remove):
            with self.assertRaisesRegex(ValueError, "fixture refusal"):
                work.drop(self.project, self.cid, info)
        self.assertTrue((Path(info["path"]) / "new.txt").exists())
        self.assertIsNotNone(repo.git(self.project, "rev-parse", "--verify", info["branch"]))

    def test_external_change_between_preview_and_acceptance(self):
        info = self.begin()
        first = self.chat.work_view()["review"]
        (Path(info["path"]) / "new.txt").write_bytes(b"changed after preview\n")
        with self.assertRaises(ValueError):
            self.chat.resolve_work("apply", first)
        self.assertFalse((self.project / "new.txt").exists())
        self.assertTrue(Path(info["path"]).is_dir())
        self.chat.resolve_work("refresh")
        second = self.chat.work_view()["review"]
        self.assertNotEqual(first, second)
        with self.assertRaises(ValueError):
            self.chat.resolve_work("keep", first)
        self.chat.resolve_work("apply", second)
        self.assertEqual((self.project / "new.txt").read_text().strip(), "changed after preview")

    def test_git_failure_keeps_files_and_can_be_retried(self):
        for failure in ("add", "diff", "timeout"):
            execute = work._run

            def faulty(project, *args, **kw):
                if failure == "timeout" and args[0] == "write-tree":
                    raise subprocess.TimeoutExpired("git", 1)
                if args[0] == failure:
                    return subprocess.CompletedProcess(args, 1, b"", b"simulated error")
                return execute(project, *args, **kw)

            with self.subTest(failure=failure), patch.object(work, "_run", side_effect=faulty):
                info = self.begin(expected="error")
                self.assertTrue((Path(info["path"]) / "new.txt").exists())
                self.assertFalse(self.chat.work_view().get("review"))
                with self.assertRaises(ValueError):
                    self.chat.resolve_work("apply")
            self.chat.resolve_work("refresh")
            self.chat.resolve_work("drop", self.chat.work_view()["review"])

    def test_recovery_requires_new_preview_and_a_bound_decision(self):
        info = self.begin()
        digest = self.chat.work_view()["review"]
        self.room.stop(self.key)
        new_room = room.Room()
        self.assertEqual(new_room.peek(self.key).work_view()["status"], "interrupted")
        for action in ("apply", "keep", "drop"):
            with self.assertRaises(ValueError):
                new_room.resolve_work(self.key, action, digest)
        new_room.resolve_work(self.key, "refresh", "")
        self.assertTrue(Path(info["path"]).exists())
        current = new_room.peek(self.key)
        approval = current.work_view()["review"]
        self.assertIn(b"reviewed", current.reviewed_patch(approval))
        new_room.resolve_work(self.key, "keep", approval)
        self.assertIn("reviewed", repo.git(self.project, "show", info["branch"] + ":new.txt"))

    def test_stop_does_not_authorize_unseen_changes(self):
        started, finish = threading.Event(), threading.Event()

        def slow(c, prompt):
            (procs.current_workdir() / "note").write_bytes(b"unfinished")
            started.set()
            finish.wait(10)
            return "OK"

        runners.AGENTS["codex"] = slow
        self.chat.start_work("codex")
        try:
            self.assertTrue(started.wait(15))
            self.room.stop(self.key)
        finally:
            finish.set()
        self.assertTrue(wait(lambda: not self.chat.busy))
        self.assertEqual(self.chat.work_view()["status"], "interrupted")
        with self.assertRaises(ValueError):
            self.chat.resolve_work("keep")
        self.chat.resolve_work("refresh")
        self.chat.resolve_work("drop", self.chat.work_view()["review"])

    def test_no_prefix_user_config_nested_and_binary_changes(self):
        repo.git(self.project, "config", "diff.noprefix", "true")
        data = bytes(range(256)) * 4

        def edit(path):
            (path / "sub").mkdir()
            (path / "sub" / "sample.bin").write_bytes(data)
            (path / "large.txt").write_bytes(b"line\n" * 61000)

        self.begin(edit)
        approval = self.chat.work_view()["review"]
        complete = self.chat.reviewed_patch(approval)
        self.assertGreater(len(complete), work.MAX_SHOWN_DIFF)
        self.assertIn(b"b/sub/sample.bin", complete[-2000:])
        self.chat.resolve_work("apply", approval)
        self.assertEqual((self.project / "sub" / "sample.bin").read_bytes(), data)
        self.assertFalse((self.project / "sample.bin").exists())

    def test_only_ignored_output_must_survive_empty_diff(self):
        gitdir = self.project / ".git" / "info"
        gitdir.mkdir(exist_ok=True)
        (gitdir / "exclude").write_text("local-only.dat\n", encoding="utf-8")
        info = self.begin(lambda path: (path / "local-only.dat").write_bytes(b"fixture"), expected="error")
        self.assertTrue((Path(info["path"]) / "local-only.dat").exists())

    def test_worktree_must_be_outside_project(self):
        with patch.object(config, "SETTINGS_PATH", self.project / "data" / "settings.json"):
            with self.assertRaises(ValueError):
                self.chat.start_work("claude")
        self.assertFalse((self.project / "data" / "worktrees").exists())

    def test_removing_last_file_in_directory_is_reviewable(self):
        nested = self.project / "nested"
        nested.mkdir()
        (nested / "last.txt").write_bytes(b"sample\n")
        self.assertIsNotNone(repo.git(self.project, "add", "nested/last.txt"))
        self.assertIsNotNone(repo.git(self.project, "commit", "-qm", "add a fixture"))
        self.begin(lambda path: (path / "nested" / "last.txt").unlink())
        self.chat.resolve_work("apply", self.chat.work_view()["review"])
        self.assertFalse((nested / "last.txt").exists())

    def test_embedded_repository_is_preserved_when_git_stages_only_a_link(self):
        def create_repo(path):
            folder = path / "nested"
            folder.mkdir()
            git_repo(folder)
        info = self.begin(create_repo, expected="error")
        self.assertTrue((Path(info["path"]) / "nested" / "a.py").is_file())
        self.assertFalse((self.project / "nested").exists())
