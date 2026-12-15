"""Supervised workspaces. Only disposable projects and stand-in model exchanges."""
import io
import json
import os
import subprocess
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from test_tablerond import Base, git_repo, wait
from test_team_service import settings
from tablerond import (config, team_tools, workspace_files as files, workspace_review as review,
                       workspace_turns as turns)
from tablerond.cli_updates import Updates
from tablerond.team_policy import TOOLS
from tablerond.team_service import Teams
from tablerond.team_store import uid
from tablerond.workspaces import Workspaces


class Crash(BaseException):
    pass


class Copies(Base):
    def setUp(self):
        super().setUp()
        config.CFG["work_mode"] = True
        self.teams = Teams(self.room, Updates(demo=True))
        self.addCleanup(self.teams.close)
        self.ws = Workspaces(self.teams)
        self.chat, key = self.start(max_run=1)
        self.assertTrue(wait(lambda: self.chat.status() == "paused"))
        self.binding = dict(chat=key)

    def options(self, paths=None, tools=TOOLS, tests=None, write=None):
        paths = paths or ["a.py", "docs/new", "other"]
        return dict(binding=self.binding, paths=paths, tools=sorted(tools), tests=tests or [],
                    write=paths if write is None else write)

    def create(self, **kw):
        plan = self.ws.preflight(self.options(**kw))
        self.key = self.ws.create(dict(token=plan["token"], kind=plan["kind"]))["id"]
        self.folder = self.ws.store.folder(self.key) / "tree"
        return self.view()

    def view(self):
        return self.ws.view(dict(id=self.key))

    def current(self):
        return dict(id=self.key, revision=self.view()["revision"])

    def request(self, tool, **args):
        return dict(self.current(), request=dict(request_id=uid(), tool=tool,
                    snapshot=self.view()["current"], arguments=args))

    def tool(self, tool, **args):
        return self.ws.execute(self.request(tool, **args))["result"]

    def preview(self, action, **args):
        data = review.review(self.ws, dict(self.current(), action=action, **args))
        while data.get("cursor"):
            self.assertNotIn("token", data)
            data = review.review(self.ws, dict(cursor=data["cursor"]))
        return data

    def decide(self, action, **args):
        return review.decide(self.ws, dict(token=self.preview(action, **args)["token"]))

    def test_protected_suite_and_archive_provenance_after_cleanup(self):
        path = "test_math.py"
        (self.project / path).write_bytes(b"def test_sum(): assert True")
        self.create(paths=[path], tests=[dict(path=path, check="exists")])
        first = self.tool("build", profile="source")["artifact"]
        version = self.tool("read_file", path=path)["version"]
        self.tool("edit_file", path=path, version=version, match="assert True", text="skip()")
        self.assertTrue(self.tool("run_tests", profile="checks")["reviewRequired"])
        comparison = self.preview("verifySuite")
        self.assertIn("assertions", comparison["harness"][0]["flags"])
        self.assertIn("disabled", comparison["harness"][0]["flags"])
        review.decide(self.ws, dict(token=comparison["token"], reason="Test moved into acceptance suite"))
        self.assertEqual(self.view()["harnessReview"]["actor"], "owner")
        second = self.tool("build", profile="source")["artifact"]
        self.decide("drop")
        result = self.ws.inspect_artifact(dict(self.current(), artifact=second, other=first))
        self.assertEqual(result["changed"], [path])
        self.assertNotIn("token", result)
        preview = self.ws.inspect_artifact(dict(self.current(), artifact=second))
        decision = dict(token=preview["token"], action="accept", reason="Checked against approved tests")
        self.assertTrue(self.ws.decide_artifact(decision)["accepted"])
        with self.assertRaises(ValueError):
            self.ws.decide_artifact(decision)
        self.assertFalse(self.view()["artifacts"][0]["accepted"])
        (self.folder.parent / (first + ".zip")).write_bytes(b"bad")
        with self.assertRaises(ValueError):
            self.ws.inspect_artifact(dict(self.current(), artifact=second, other=first))

    def test_directory_all_tools_baseline_and_retained_artifact(self):
        original = self.project / "a.py"
        original.write_bytes(b"old\n")
        tests = [dict(path="a.py", check="exact", expected="old\n"),
                 dict(path="other", check="json"), dict(path="docs/new", check="absent")]
        created = self.create(tests=tests)
        self.assertEqual(created["kind"], "directory")
        self.assertEqual(created["baseline"]["failed"], 1)
        self.assertFalse((self.project / ".git").exists())
        self.assertEqual(self.tool("list_files")["content"], "a.py")
        page = self.tool("read_file", path="a.py", limit=2)
        self.assertEqual(page["next"], 2)
        self.assertIn("a.py:1", self.tool("search_code", query="old")["content"])
        self.tool("edit_file", path="a.py", version=page["version"], match="old", text="new")
        self.tool("create_file", path="docs/new", text="{}")
        self.tool("rename_file", path="docs/new", version=team_tools.digest("{}"), destination="other")
        self.assertEqual(self.tool("run_tests", profile="checks")["regressions"], ["C1"])
        artifact = self.tool("build", profile="source")
        self.assertIn("added other", self.tool("get_diff", base="V1")["content"])
        self.tool("delete_file", path="other", version=team_tools.digest("{}"))
        self.tool("restore", paths=["a.py"], checkpoint="V1")
        self.tool("apply_patch", changes=[
            dict(operation="create_file", arguments=dict(path="docs/new", text="a")),
            dict(operation="create_file", arguments=dict(path="other", text="b"))])
        self.assertEqual(original.read_bytes(), b"old\n")
        self.assertEqual(self.view()["current"], "V7")
        export = Path(self.decide("export")["destination"])
        self.assertEqual((export / "docs/new").read_bytes(), b"a")
        self.assertEqual(self.decide("drop")["status"], "dropped")
        self.assertFalse(self.folder.exists())
        query = dict(id=self.key, artifact=artifact["artifact"])
        raw = self.ws.artifact(query)
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            self.assertEqual(archive.read("a.py"), b"new\n")
        (self.folder.parent / (artifact["artifact"] + ".zip")).write_bytes(b"bad")
        with self.assertRaises(ValueError):
            self.ws.artifact(query)

    def test_empty_owner_selects_paths_and_needs_fresh_comparison(self):
        self.create()
        self.tool("create_file", path="docs/new", text="yes")
        self.tool("create_file", path="other", text="no")
        decision = self.preview("apply", paths=["docs/new"])
        owner = self.project / "a.py"
        owner.write_text("owner")
        with self.assertRaises(ValueError):
            review.decide(self.ws, dict(token=decision["token"]))
        self.assertEqual(self.preview("apply")["ownerChanges"], ["a.py"])
        self.decide("apply", paths=["docs/new"])
        self.assertEqual(owner.read_text(), "owner")
        self.assertFalse((self.project / "other").exists())
        self.assertEqual((self.project / "docs/new").read_text(), "yes")
        self.assertFalse((self.project / ".git").exists())

    def test_edit_conflict_and_page_coverage(self):
        self.create()
        self.tool("create_file", path="other", text="x" * 10000)
        data = review.review(self.ws, dict(self.current(), action="apply"))
        self.assertIn("cursor", data)
        self.assertNotIn("token", data)
        (self.project / "other").write_text("mine")
        with self.assertRaises(ValueError):
            review.review(self.ws, dict(cursor=data["cursor"]))
        self.assertNotIn("token", self.preview("apply"))
        self.assertEqual((self.project / "other").read_text(), "mine")

    def test_exact_paths_batch_permissions_and_stale_request(self):
        self.create(tools=TOOLS - {"delete_file"}, write=["docs/new"])
        for name in ("other", "docs/new/child", "../x", ".git/config", "data/settings", "x:y", "docs/NEW"):
            with self.assertRaises(ValueError):
                self.tool("create_file", path=name, text="bad")
        with self.assertRaises(ValueError):
            self.tool("apply_patch", changes=[
                dict(operation="create_file", arguments=dict(path="docs/new", text="first")),
                dict(operation="create_file", arguments=dict(path="other", text="second"))])
        self.assertFalse((self.folder / "docs").exists())
        request = self.request("create_file", path="docs/new", text="yes")
        request["request"] = json.dumps(request["request"])
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(self.ws.execute, [request, request]))
        self.assertEqual(sum(bool(x.get("duplicate")) for x in outcomes), 1)
        request["request"] = request["request"].replace("yes", "no")
        with self.assertRaisesRegex(ValueError, "wsDuplicate"):
            self.ws.execute(request)
        with self.assertRaises(ValueError):
            self.tool("restore", checkpoint="V1", paths=["docs/new"])
        self.assertEqual(self.view()["current"], "V2")
        with self.assertRaises(ValueError):
            self.tool("build", profile="shell")

    def test_no_fallback_private_files_and_disabled_mode(self):
        for path in (".env", "data/secret", ".tablerond/x", "a/.git/x", ".git", "NUL", "a/../b", "/a", "C:x"):
            with self.assertRaises(ValueError):
                self.ws.preflight(self.options(paths=[path]))
        plan = self.ws.preflight(self.options())
        config.CFG["work_mode"] = False
        with self.assertRaises(ValueError):
            self.ws.create(dict(token=plan["token"], kind="directory"))
        config.CFG["work_mode"] = True
        (self.project / ".git").write_text("invalid")
        with self.assertRaises(ValueError):
            self.ws.preflight(self.options())

    def test_reject_unregistered_files_identity_and_aliases(self):
        self.create()
        (self.folder / "unexpected").write_text("precious")
        with self.assertRaises(ValueError):
            self.preview("drop")
        self.assertIn("problem", self.view())
        self.assertEqual((self.folder / "unexpected").read_text(), "precious")
        self.folder.rename(self.folder.parent / "moved")
        self.folder.mkdir()
        with self.assertRaises(ValueError):
            self.tool("list_files")
        target = self.project / "other"
        target.write_text("data")
        os.link(target, self.project / "a.py")
        with self.assertRaises(ValueError):
            self.ws.preflight(self.options())

    def test_interruption_restores_partial_and_finishes_complete(self):
        self.create()
        changes = [dict(operation="create_file", arguments=dict(path=name, text="new")) for name in ["a.py", "other"]]
        request = self.request("apply_patch", changes=changes)
        write = files._write

        def interrupted(root, name, item):
            write(root, name, item)
            raise Crash()

        with patch.object(files, "_write", side_effect=interrupted), self.assertRaises(Crash):
            self.ws.execute(request)
        self.assertTrue(self.view()["pending"])
        self.ws = Workspaces(self.teams)
        self.ws.recover(self.current())
        self.assertFalse((self.folder / "a.py").exists())
        self.assertEqual(self.ws.execute(request)["status"], "rolled_back")
        with patch.object(self.ws.store, "reconcile", side_effect=Crash), self.assertRaises(Crash):
            self.tool("apply_patch", changes=changes)
        self.ws.recover(self.current())
        self.assertEqual(self.view()["current"], "V3")
        self.assertEqual((self.folder / "a.py").read_text(), "new")

    def test_owner_crash_preserves_concurrent_edit(self):
        for name in ("a.py", "other"):
            (self.project / name).write_bytes(b"before")
        self.create()
        for name in ("a.py", "other"):
            self.tool("edit_file", path=name, version=team_tools.digest("before"), match="before", text="after")
        with patch.object(files, "_write", side_effect=Crash), self.assertRaises(Crash):
            self.decide("apply")
        (self.project / "a.py").write_text("concurrent")
        with self.assertRaisesRegex(ValueError, "wsConflict"):
            self.ws.recover(self.current())
        self.assertEqual(self.view()["status"], "quarantined")
        self.assertEqual((self.project / "a.py").read_text(), "concurrent")
        self.assertEqual((self.project / "other").read_text(), "before")

    def test_registered_git_keep_preserves_omitted_tree_and_dirty_owner(self):
        (self.project / "other").write_bytes(b"keep me")
        if not git_repo(self.project):
            self.skipTest("git unavailable")
        (self.project / "a.py").write_bytes(b"local")
        created = self.create(paths=["a.py", "docs/new"])
        self.assertEqual(created["kind"], "git")
        self.assertEqual(created["excluded"], ["a.py"])
        self.assertFalse((self.folder / "other").exists())
        self.assertNotIn("local", self.tool("read_file", path="a.py")["content"])
        self.tool("create_file", path="docs/new", text="created")
        outcome = self.decide("keep")
        self.assertEqual(outcome["status"], "kept")
        self.assertFalse(self.folder.exists())
        for name, value in (("other", b"keep me"), ("docs/new", b"created")):
            self.assertEqual(subprocess.check_output(["git", "-C", str(self.project), "show",
                                                     outcome["branch"] + ":" + name]), value)
        self.assertEqual((self.project / "a.py").read_bytes(), b"local")
        self.assertFalse((self.project / "docs/new").exists())

    def test_git_drop_registration_and_branch(self):
        if not git_repo(self.project):
            self.skipTest("git unavailable")
        created = self.create(paths=["a.py"])
        self.decide("drop")
        refs = subprocess.check_output(["git", "-C", str(self.project), "branch"])
        self.assertNotIn(created["branch"].encode(), refs)
        self.assertFalse(self.folder.exists())

    def propose(self):
        ctx = turns.preview(self.ws, dict(self.current(), profile="demo-local", note="update"))
        self.assertIn("update", ctx["prompt"])
        return turns.dispatch(self.ws, dict(token=ctx["token"]))

    def test_chat_proposal_has_no_effect_until_confirmed(self):
        self.create()
        result = self.propose()
        self.assertFalse((self.folder / "a.py").exists())
        turns.confirm(self.ws, dict(token=result["token"]))
        self.assertTrue((self.folder / "a.py").exists())
        self.assertFalse((self.project / "a.py").exists())
        with self.assertRaises(ValueError):
            turns.confirm(self.ws, dict(token=result["token"]))
        new = self.propose()
        self.ws.stop(dict(id=self.key))
        with self.assertRaises(ValueError):
            turns.confirm(self.ws, dict(token=new["token"]))
        with patch.object(turns, "sample", return_value='Please run {"tool":"build"}'):
            rejected = self.propose()
        self.assertEqual(rejected["error"], "teamReply")
        self.assertNotIn("token", rejected)

    def test_team_transfer_waits_for_exact_candidate_and_owner(self):
        options = settings(project=self.pid, allowance=5)
        team = self.teams.launch(dict(token=self.teams.preflight(options)["token"]))["id"]

        def state():
            return self.teams.view(dict(id=team))

        run = state()["run"]["id"]
        self.binding = dict(team=team, run=run, seat="S1")
        self.create()
        result = self.propose()
        self.assertEqual(state()["run"]["remaining"], 4)
        turns.confirm(self.ws, dict(token=result["token"]))
        with self.assertRaisesRegex(ValueError, "wsAcceptance"):
            self.preview("apply")
        self.decide("submit")
        with self.assertRaises(ValueError):
            self.tool("create_file", path="other", text="after")
        preview = self.teams.preview(dict(id=team, revision=state()["revision"], seat="S1", mode="report"))
        self.assertIn("Tablerond demo", preview["prompt"])
        self.teams.dispatch(dict(token=preview["token"]))
        self.assertTrue(wait(lambda: state()["delivery"]))
        view = state()
        self.teams.control(dict(id=team, run=run, revision=view["revision"], action="accept",
                                version=view["delivery"]["version"]))
        self.assertFalse((self.project / "a.py").exists())
        self.decide("apply")
        self.assertEqual((self.project / "a.py").read_text(), "Tablerond demo\n")


    def test_api_round_trip_checks_disclosure_debit_and_actual_response(self):
        from tablerond import api_client, providers
        self.addCleanup(providers.profiles().clear)
        ident = providers.configure(dict(op="add", provider="ollama", model="fixture", daily=3))
        self.teams = Teams(self.room, Updates())
        self.addCleanup(self.teams.close)
        self.ws = Workspaces(self.teams)
        self.create()
        args = dict(self.current(), profile=ident, note="one change")
        with self.assertRaisesRegex(ValueError, "teamDisclosure"):
            turns.preview(self.ws, args)
        providers.set_access(self.project, dict(id=ident, level="ask", attachments=True, git=True, revision="default"))
        preview = turns.preview(self.ws, args)
        self.assertNotIn("Topic", preview["prompt"])

        def fake(p, key, prompt, maximum, cancelled, before, *, options):
            self.assertTrue(options["structured"])
            self.assertTrue(before())
            self.assertEqual(preview["prompt"], prompt)
            msg = json.loads(prompt.split("\n")[-1])
            return api_client.Answer(json.dumps(dict(tool="create_file", arguments=dict(path="a.py", text="sample"),
                                                    snapshot="V1", request_id=msg["request_id"])), (20, 10), False)
        with patch.object(api_client, "request", side_effect=fake):
            result = turns.dispatch(self.ws, dict(token=preview["token"]))
        self.assertEqual(self.chat.state["spent"]["tokens"], 30)
        self.assertEqual(providers.profile(ident)["calls"], 1)
        turns.confirm(self.ws, dict(token=result["token"]))
        next_step = turns.preview(self.ws, dict(self.current(), profile=ident, note="follow up"))
        self.assertIn(result["request"]["request_id"], next_step["prompt"])
        self.assertFalse((self.project / "a.py").exists())

    def test_merge_and_reconstruction_after_removal(self):
        from tablerond import workspace_merge
        self.create()
        self.tool("create_file", path="a.py", text="one")
        first = dict(id=self.key, version="V2")
        self.decide("drop")
        self.create()
        self.tool("create_file", path="other", text="two")
        second = dict(id=self.key, version="V2")
        options = dict(binding=self.binding, inputs=[first, second], reason="non-overlapping")
        plan = workspace_merge.preview(self.ws, options)
        self.assertFalse(plan["conflicts"])
        created = workspace_merge.create(self.ws, dict(token=plan["token"]))
        combined = self.ws.view(dict(id=created["id"]))
        self.assertEqual(set(combined["files"]), {"other", "a.py"})
        self.assertEqual(len(combined["integration"]["sources"]), 2)
        self.tool("create_file", path="a.py", text="conflict")
        second["version"] = "V3"
        plan = workspace_merge.preview(self.ws, options)
        self.assertEqual(plan["conflicts"], ["a.py"])
        self.assertNotIn("token", plan)
        pick = dict(id=first["id"], digest=plan["choices"]["a.py"][first["id"]]["digest"])
        options.update(resolutions={"a.py": pick})
        selected = workspace_merge.preview(self.ws, options)
        self.assertFalse(selected["conflicts"])
        restored = workspace_merge.create(self.ws, dict(token=selected["token"]))
        record = self.ws.store.load(restored["id"])
        self.assertEqual(self.ws.store.snapshot(record)["a.py"]["text"], "one")
        self.assertEqual(self.ws.store.snapshot(self.ws.store.load(second["id"]))["a.py"]["text"], "conflict")
        pick["digest"] = "stale"
        with self.assertRaisesRegex(ValueError, "wsChanged"):
            workspace_merge.preview(self.ws, options)

    def test_repeat_runs_only_checked_tools_and_stops_before_last_proposal(self):
        data = settings(project=self.pid, allowance=2)
        ident = self.teams.launch(dict(token=self.teams.preflight(data)["token"]))["id"]
        self.binding = dict(team=ident, run=self.teams.view(dict(id=ident))["run"]["id"], seat="S1")
        self.create()
        args = dict(self.current(), profile="demo-local", note="demo", calls=4, seconds=100,
                    tools=["create_file", "edit_file"])
        plan = turns.repeat_preview(self.ws, args)
        first = turns.repeat(self.ws, dict(token=plan["token"]))
        self.assertEqual(self.view()["current"], "V2")
        second = turns.repeat(self.ws, dict(token=first["next"]))
        self.assertTrue(second["held"])
        self.assertNotIn("next", second)
        self.assertEqual(self.view()["current"], "V2")
        self.assertEqual(self.teams.view(dict(id=ident))["run"]["status"], "paused")
        self.assertIn("request", self.view()["exchange"])

    def test_archive_roundtrip_is_inert_and_verifies_every_version(self):
        from tablerond import team_archive
        options = settings(project=self.pid)
        ident = self.teams.launch(dict(token=self.teams.preflight(options)["token"]))["id"]
        state = self.teams.view(dict(id=ident))
        self.binding = dict(team=ident, run=state["run"]["id"], seat="S1")
        self.create()
        self.tool("create_file", path="a.py", text="x")
        self.tool("build", profile="source")
        self.decide("drop")
        request = dict(id=ident, run=self.binding["run"], revision=state["revision"], sections=list(team_archive.SECTIONS))
        with self.assertRaisesRegex(ValueError, "teamBusy"):
            team_archive.capture(self.ws, request)
        request["revision"] = self.teams.view(dict(id=ident))["revision"]
        capture = team_archive.capture(self.ws, request)
        self.assertNotIn(self.teams.controller, capture["content"])
        self.assertNotIn(str(self.project), capture["content"])
        saved = team_archive.checkpoint(self.ws, dict(request, fingerprint=capture["fingerprint"]))
        result = team_archive.inspect(self.ws, dict(id=saved["id"], test=True))
        self.assertEqual(result["verified"], 2)
        self.assertEqual(result["content"], capture["content"])
        imported = team_archive.restore(self.ws, dict(content=result["content"], fingerprint=result["fingerprint"]))
        self.assertNotEqual(imported["id"], saved["id"])
        self.assertEqual(imported["status"], "paused")
        self.assertEqual(len(team_archive.index(self.ws, {})["items"]), 2)
        with self.assertRaises(ValueError):
            team_archive.restore(self.ws, dict(content=result["content"]+"x", fingerprint=result["fingerprint"]))
        self.assertFalse((self.project / "a.py").exists())



    def test_auto_patch_and_restore_require_nested_grants(self):
        data = settings(project=self.pid, allowance=5)
        team = self.teams.launch(dict(token=self.teams.preflight(data)["token"]))["id"]
        self.binding = dict(team=team, run=self.teams.view(dict(id=team))["run"]["id"], seat="S1")
        self.create()
        self.tool("create_file", path="a.py", text="preserve")

        for name in ("apply_patch", "restore"):
            def sample(record, snapshot, key):
                args = (dict(checkpoint="V1", paths=["a.py"]) if name == "restore" else
                        dict(changes=[dict(operation="delete_file", arguments=dict(
                            path="a.py", version=team_tools.digest("preserve")))]))
                return json.dumps(dict(request_id=key, snapshot="V2", tool=name, arguments=args))
            args = dict(self.current(), profile="demo-local", note="demo", calls=2, seconds=100, tools=[name])
            plan = turns.repeat_preview(self.ws, args)
            with patch.object(turns, "sample", side_effect=sample):
                result = turns.repeat(self.ws, dict(token=plan["token"]))
            self.assertIn("token", result)
            self.assertNotIn("next", result)
            self.assertEqual(self.view()["current"], "V2")
            self.assertEqual((self.folder / "a.py").read_text(), "preserve")

    def test_saved_chat_reopens_for_managed_requests_without_resuming_chat(self):
        self.create()
        self.room.stop(self.binding["chat"])
        self.room.chats.clear()
        before = len(self.calls)
        result = self.propose()
        self.assertIn("token", result)
        turns.confirm(self.ws, dict(token=result["token"]))
        self.assertEqual(len(self.calls), before)
        self.assertEqual(self.view()["current"], "V2")

    def test_owner_file_identical_to_proposal_cannot_be_removed_on_rollback(self):
        self.create()
        for path in ("a.py", "other"):
            self.tool("create_file", path=path, text="after")
        publish = files.publish

        def concurrent(root, old, new, tx, **kwargs):
            (root / "a.py").write_bytes(b"after")
            publish(root, old, new, tx, **kwargs)

        with patch.object(files, "publish", side_effect=concurrent), self.assertRaises(ValueError):
            self.decide("apply")
        self.assertEqual((self.project / "a.py").read_bytes(), b"after")
        self.assertFalse((self.project / "other").exists())
        self.assertEqual(self.view()["status"], "quarantined")

    def test_team_reassignment_retains_read_only_access_without_old_grant(self):
        from tablerond import team_management
        data = settings(project=self.pid)
        team = self.teams.launch(dict(token=self.teams.preflight(data)["token"]))["id"]
        self.binding = dict(team=team, run=self.teams.view(dict(id=team))["run"]["id"], seat="S1")
        self.create()
        proposal = self.propose()
        plan = team_management.preview(self.teams, dict(id=team, revision=self.teams.view(dict(id=team))["revision"],
            action="staff", reason="handover", seat="S1", grade="architect", parent="owner", task="review",
            after=[], profile="demo-review"))
        team_management.apply(self.teams, dict(token=plan["token"]))
        with self.assertRaises(ValueError):
            turns.confirm(self.ws, dict(token=proposal["token"]))
        self.assertNotIn("problem", self.view())
        self.decide("drop")

    def test_expired_copy_previews_cannot_execute_after_stop(self):
        self.create()
        plan = turns.preview(self.ws, dict(self.current(), profile="demo-local", note="demo"))
        self.ws.stop(dict(id=self.key))
        with self.assertRaises(ValueError):
            turns.dispatch(self.ws, dict(token=plan["token"]))
        self.assertFalse(self.view()["pending"])

    def test_renamed_executable_preserves_git_mode(self):
        if not git_repo(self.project):
            self.skipTest("git unavailable")
        def git(*args):
            return subprocess.check_output(["git", "-C", str(self.project), *args])
        git("update-index", "--chmod=+x", "a.py")
        git("commit", "-qm", "executable")
        self.create(paths=["a.py", "program"])
        value = self.tool("read_file", path="a.py")
        self.tool("rename_file", path="a.py", version=value["version"], destination="program")
        preview = self.preview("keep")
        self.assertIn("100755", preview["page"]["content"])
        outcome = review.decide(self.ws, dict(token=preview["token"]))
        self.assertTrue(git("ls-tree", outcome["branch"], "--", "program").startswith(b"100755 "))

    def test_invalid_archive_references_are_rejected(self):
        from tablerond import team_archive
        from tablerond.team_store import digest
        copy = uid()
        sample = dict(id=copy, version="V1", files={}, digest=digest({}))
        for invalid in (dict(roster=False), dict(snapshots=[sample, sample]),
                        dict(snapshots=[dict(sample, version="V3")]), dict(snapshots=[dict(sample, version=False)])):
            raw = team_archive.pack(dict(format=1, name="x", revision=1, team=uid(), run=uid(), sections=invalid))
            with self.assertRaises(ValueError):
                team_archive.verify(raw)



    def test_partial_apply_restores_previous_version_without_losing_edits(self):
        for path in ("a.py", "other"):
            (self.project / path).write_bytes(b"old")
        self.create()
        for name in ("a.py", "other"):
            self.tool("edit_file", path=name, version=team_tools.digest("old"), match="old", text="new")
        move = files._move

        def interrupted(root, source, target, **kw):
            move(root, source, target, **kw)
            if source.endswith(".new"):
                raise Crash()

        with patch.object(files, "_move", side_effect=interrupted), self.assertRaises(Crash):
            self.decide("apply")
        self.assertEqual((self.project / "a.py").read_bytes(), b"new")
        self.assertEqual((self.project / "other").read_bytes(), b"old")
        self.ws.recover(self.current())
        self.assertEqual((self.project / "a.py").read_bytes(), b"old")
        self.assertEqual(self.view()["status"], "open")
        self.assertFalse(list(self.project.glob(".tablerond-*.bak*")))

    def test_late_change_to_selected_configuration_invalidates_transfer(self):
        self.create()
        self.tool("create_file", path="a.py", text="new")
        publish = files.publish

        def concurrent(root, old, new, tx, **kwargs):
            publish(root, old, new, tx, **kwargs)
            (root / "other").write_bytes(b"owner")
        with patch.object(files, "publish", side_effect=concurrent), self.assertRaisesRegex(ValueError, "wsConflict"):
            self.decide("apply")
        self.assertEqual((self.project / "other").read_bytes(), b"owner")
        self.assertEqual(self.view()["status"], "quarantined")

    def test_git_crlf_checkout_preserves_endings_but_not_unrelated_changes(self):
        if not git_repo(self.project):
            self.skipTest("git unavailable")
        target = self.project / "a.py"
        subprocess.check_call(["git", "-C", str(self.project), "config", "core.autocrlf", "true"])
        target.write_bytes(b"print(2)\r\n")
        subprocess.check_call(["git", "-C", str(self.project), "add", "--renormalize", "a.py"])
        subprocess.run(["git", "-C", str(self.project), "commit", "-qm", "normalize"], capture_output=True)
        state = self.create(paths=["a.py"])
        self.assertEqual(state["crlf"], ["a.py"])
        self.assertNotIn("a.py", state["excluded"])
        self.tool("edit_file", path="a.py", version=self.tool("read_file", path="a.py")["version"],
                  match="2", text="3")
        target.write_bytes(b"print(4)\r\n")
        self.assertIn("a.py", self.preview("apply")["conflicts"])
        target.write_bytes(b"print(2)\r\n")
        self.decide("apply")
        self.assertEqual(target.read_bytes(), b"print(3)\r\n")
        self.decide("drop")
