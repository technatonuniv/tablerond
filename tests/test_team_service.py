"""Supervised Team integration tests. Network requests are always intercepted."""
import json
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from test_tablerond import Base, wait
from test_transport import post_json
from tablerond import access, api_client, config, providers, server, team_inputs
from tablerond.cli_updates import Updates
from tablerond.team_service import Teams
from tablerond.team_store import uid


def seat(grade="architect", parent="owner", profile="demo-local"):
    return dict(grade=grade, parent=parent, specialty="", profile=profile)


def settings(roster=None, *, level=0, allowance=20, project="", files=None):
    roster = roster or [seat()]
    return dict(name="Research", roster=roster, project=project,
                brief=dict(objective="Explain recovery", exclusions="No edits", criteria=["Show evidence"],
                           assignments=["Task " + str(i) for i in range(len(roster))], files=files or [],
                           allowance=allowance, language="en", review=dict(level=level, rule="majority", threshold=None)))


class Workflow(Base):
    def setUp(self):
        super().setUp()
        self.s = Teams(self.room, Updates(demo=True))
        self.addCleanup(self.s.close)

    def launch(self, data=None):
        data = data or settings()
        preview = self.s.preflight(data)
        self.assertFalse(preview["issues"])
        created = self.s.launch(dict(token=preview["token"]))
        self.key = created["id"]
        return self.view()

    def view(self):
        return self.s.view(dict(id=self.key))

    def control(self, action, **args):
        view = self.view()
        self.s.control(dict(id=self.key, run=view["run"]["id"], revision=view["revision"], action=action, **args))
        return self.view()

    def preview(self, index=0):
        v = self.view()
        who, mode = v["ready"][index]
        return self.s.preview(dict(id=self.key, revision=v["revision"], seat=who, mode=mode))

    def dispatch(self, index=0):
        preview = self.preview(index)
        outcome = self.s.dispatch(dict(token=preview["token"]))
        self.assertTrue(wait(lambda: not self.view()["run"]["active"]))
        self.assertEqual(self.view()["run"]["attempts"][-1]["id"], outcome["attempt"])
        return self.view()

    def test_solo_exact_consent_owner_review_and_template(self):
        data = settings(level=1, allowance=1)
        v = self.launch(data)
        self.assertEqual(v["ready"], [("S1", "report")])
        self.assertEqual(self.s.catalog({})["teams"][0]["id"], self.key)
        v = self.dispatch()
        self.assertEqual(v["usage"]["calls"], 1)
        self.assertEqual(v["run"]["remaining"], 0)
        self.assertTrue(v["ownerVote"])
        version = v["delivery"]["version"]
        with self.assertRaises(ValueError):
            self.control("accept", version=version)
        v = self.control("vote", version=version, verdict="approve", reason="reviewed")
        self.assertTrue(v["delivery"]["ready"])
        self.assertEqual(self.control("accept", version=version)["run"]["status"], "accepted")
        old = self.view()
        data.update(team=self.key, revision=old["revision"])
        data["brief"]["objective"] = "Independent brief"
        new = self.launch(data)
        self.assertEqual(len(new["runs"]), 2)
        self.assertEqual(new["run"]["attempts"], [])
        self.assertEqual(new["run"]["remaining"], 1)
        self.assertNotIn("recovery", self.preview()["prompt"])
        history = self.s.view(dict(id=self.key, run=old["run"]["id"]))
        self.assertFalse(history["current"])
        self.assertEqual(history["delivery"]["accepted"], version)
        with self.assertRaises(ValueError):
            self.s.control(dict(id=self.key, run=old["run"]["id"], revision=old["revision"], action="stop"))
        self.assertEqual(new["roster"], [seat()])
        self.assertNotIn("objective", json.dumps(new["roster"]))

    def test_large_roster_reloads_without_chat_limit(self):
        data = settings([seat()] + [seat("junior", "S1") for _ in range(11)], allowance=1)
        first = self.launch(data)
        self.assertEqual(len(first["roster"]), 12)
        self.dispatch()
        other = Teams(self.room, Updates(demo=True))
        self.addCleanup(other.close)
        reloaded = other.view(dict(id=self.key))
        self.assertEqual(reloaded["run"]["seats"], first["run"]["seats"])
        self.assertEqual(reloaded["run"]["status"], "paused")
        self.assertEqual(reloaded["usage"]["calls"], 1)
        with self.assertRaises(ValueError):
            self.preview()
        with self.assertRaises(ValueError):
            self.s.preflight(dict(data, team=self.key, revision=reloaded["revision"]))
        self.control("continue", amount=2)
        self.assertEqual(self.view()["run"]["remaining"], 2)
        self.assertFalse(self.room.chats)

    def test_reporting_chain_cross_group_change_and_stale_preview(self):
        self.launch(settings([seat(), seat("senior", "S1"), seat("middle", "S2"),
                              seat("junior", "S3"), seat("junior", "S1")]))
        v = self.dispatch()
        self.assertEqual(v["ready"], [("S4", "contribute"), ("S5", "contribute")])
        token = self.preview()["token"]
        self.control("agreement", name="Format", affected=["S4", "S5"], reason="Use v1")
        with self.assertRaises(ValueError):
            self.s.dispatch(dict(token=token))
        self.assertIn("Use v1", self.preview()["prompt"])
        self.dispatch()
        self.assertIn("Sample response", self.preview()["prompt"])
        self.dispatch()
        self.dispatch()
        self.dispatch()
        self.dispatch()
        self.assertTrue(self.view()["delivery"]["ready"])
        v = self.control("agreement", name="Format", affected=["S4", "S5"], reason="Use v2")
        self.assertIsNone(v["delivery"])
        self.assertEqual(len(v["run"]["candidates"]), 1)
        self.assertEqual(v["run"]["agreements"][-1]["manager"], "S1")
        self.assertNotIn("Use v1", self.preview()["prompt"])
        self.assertIn("Use v2", self.preview()["prompt"])

    def test_objection_is_private_and_unrelated_work_continues(self):
        self.launch(settings([seat(), seat("senior", "S1"), seat("junior", "S1")]))
        self.dispatch()
        reply = dict(objection=dict(conflict="private objection", impact="risk", alternative="stop",
                                    evidence="private evidence", private=True))
        with patch("tablerond.team_service.sample", return_value=json.dumps(reply)):
            v = self.dispatch()
        self.assertEqual(v["ready"], [("S3", "contribute")])
        self.assertNotIn("private evidence", self.preview()["prompt"])
        self.dispatch()
        key = v["run"]["objections"][0]["id"]
        self.control("resolve", key=key, reason="Use another approach")
        self.assertIn("Use another approach", self.preview()["prompt"])
        self.dispatch()
        self.assertNotIn("private evidence", self.preview()["prompt"])

    def test_blind_panel_and_return_preserve_findings_and_versions(self):
        self.launch(settings([seat(), seat("auditor"), seat("auditor"), seat("auditor")], level=4))
        v = self.dispatch()
        first = v["delivery"]["version"]
        with patch("tablerond.team_service.sample", return_value=json.dumps(
                dict(verdict="return", evidence="confidential dissent", critical={"C1": "risk"},
                     checks={"C1": dict(status="fail", evidence="issue")}))):
            self.dispatch()
        self.assertNotIn("confidential dissent", self.preview()["prompt"])
        self.dispatch()
        v = self.dispatch()
        self.assertEqual(v["delivery"]["review"], "approved")
        self.assertFalse(v["delivery"]["ready"])
        self.control("return", seat="S1", reason="more evidence")
        second = self.dispatch()["delivery"]["version"]
        self.assertNotEqual(first, second)
        self.assertEqual(self.view()["delivery"]["holds"], ["F1"])
        for _ in range(3):
            self.dispatch()
        with self.assertRaises(ValueError):
            self.control("waive", version=first, key="F1", reason="stale")
        self.control("waive", version=second, key="F1", reason="specific risk")
        self.assertEqual(self.control("accept", version=second)["delivery"]["waived"], ["F1"])

    def test_bad_rosters_and_infeasible_panel(self):
        for members in ([seat("junior")], [seat(), seat()], [seat(), seat("middle", "S2")],
                        [seat(), seat("junior", "S1"), seat("middle", "S2")],
                        [seat(), seat("auditor"), seat("senior", "S2")]):
            with self.assertRaises(ValueError):
                self.s.preflight(settings(members))
        with self.assertRaises(ValueError):
            self.s.preflight(settings([seat(), seat("auditor")], level=4))
        with self.assertRaises(ValueError):
            self.s.preflight(settings([seat(profile="codex")]))

    def test_blind_discussion_and_ask_all_share_no_authority(self):
        self.launch(settings([seat(), seat("senior", "S1"), seat("middle", "S1"), seat("auditor")], level=3))
        self.dispatch()
        with self.assertRaises(ValueError):
            self.control("meet", people=["S1", "S4"], mode="blind", question="Q", expected="A")
        for mode in ("blind", "discuss", "ask"):
            v = self.control("meet", people=["S2", "S3"], mode=mode, question="Q", expected="A")
            meeting = v["run"]["meetings"][-1]
            self.assertEqual(meeting["manager"], "S1")
            self.assertEqual(len(v["ready"]), 1 if mode == "discuss" else 2)
            with self.assertRaises(ValueError):
                self.control("closeMeeting", key=meeting["id"], adopt=True, reason="choice", dissent="")
            with patch("tablerond.team_service.sample", return_value='{"report":"initial opinion"}'):
                self.dispatch()
            self.assertEqual("initial opinion" in self.preview()["prompt"], mode == "discuss")
            self.dispatch()
            self.control("closeMeeting", key=meeting["id"], adopt=True, reason="choice", dissent="alternative")
            self.assertIn("choice", self.preview()["prompt"])
        self.assertEqual(self.view()["usage"]["calls"], 7)

    def test_only_eligible_auditor_rechecks_exact_version_after_all_initial_votes(self):
        self.launch(settings([seat(), seat("auditor"), seat("expert", "S2"), seat("auditor")], level=4))
        self.dispatch()
        with patch("tablerond.team_service.sample", return_value='{"report":"expert evidence"}'):
            self.dispatch()
        self.assertNotIn("expert evidence", self.preview()["prompt"])
        with patch("tablerond.team_service.sample", return_value=json.dumps(
                dict(verdict="approve", evidence="approved with risk", critical={"C1": "risk"},
                     checks={"C1": dict(status="pass", evidence="measured")}))):
            self.dispatch()
        self.assertEqual(self.view()["ready"], [("S4", "audit")])
        v = self.dispatch()
        self.assertEqual(v["ready"], [("S2", "recheck"), ("S4", "recheck")])
        self.assertNotIn("expert evidence", self.preview(1)["prompt"])
        self.assertIn("expert evidence", self.preview()["prompt"])
        with patch("tablerond.team_service.sample", return_value='{"report":"done","resolved":{"F1":"passed"}}'):
            v = self.dispatch()
        self.assertTrue(v["delivery"]["ready"])
        self.assertFalse(v["delivery"]["waived"])
        self.assertFalse(v["ready"])

    def test_live_transport_success_revoked_preview_and_unknown_cost(self):
        self.s = Teams(self.room, Updates())
        self.addCleanup(self.s.close)
        ident = providers.configure(dict(op="add", provider="ollama", model="fixture", daily=2))
        self.launch(settings([seat(profile=ident)], project=self.pid))
        with patch.object(api_client, "request", return_value=api_client.Answer(
                '{"report":"result","evidence":{"C1":"source"}}', (13, 8), False)) as send:
            ticket = self.preview()
            providers.set_access(self.project, dict(id=ident, level="ask", attachments=False, git=False,
                                                    revision="default"))
            with self.assertRaises(ValueError):
                self.s.dispatch(dict(token=ticket["token"]))
            send.assert_not_called()
            v = self.dispatch()
            self.assertTrue(v["delivery"]["ready"])
            self.assertEqual(v["usage"]["tokens"], 21)
            self.assertEqual(v["usage"]["unpriced"], 1)
            self.assertEqual(providers.profile(ident)["calls"], 1)
            self.assertEqual(send.call_count, 1)

    def test_malformed_output_never_changes_authority_or_satisfies_evidence(self):
        self.launch()
        for raw in ('{"action":"hire"}', '{"report":"a","report":"b"}',
                    '{"report":"report","evidence":{},"action":"accept"}'):
            with patch("tablerond.team_service.sample", return_value=raw):
                v = self.dispatch()
            self.assertEqual(v["run"]["attempts"][-1]["error"], "teamReply")
            self.assertIsNone(v["delivery"])
        with patch("tablerond.team_service.sample", return_value='{"report":"report","evidence":{"C1":""}}'):
            v = self.dispatch()
        self.assertEqual(v["delivery"]["missing"], ["C1"])
        with self.assertRaises(ValueError):
            self.control("accept", version=v["delivery"]["version"])

    def test_only_reviewed_inputs_pinned_at_launch(self):
        file = self.project / "readme.txt"
        file.write_text("before")
        data = settings(project=self.pid, files=["readme.txt"])
        preview = self.s.preflight(data)
        file.write_text("changed")
        with self.assertRaisesRegex(ValueError, "teamChanged"):
            self.s.launch(dict(token=preview["token"]))
        self.launch(data)
        file.write_text("after")
        prompt = self.preview()["prompt"]
        self.assertIn("changed", prompt)
        self.assertNotIn("after", prompt)
        self.assertNotIn(str(self.project), prompt)
        for name in ("../readme.txt", ".git/config", ".tablerond/chat.json", "x:stream", "/etc/passwd"):
            with self.assertRaises(ValueError):
                self.s.preflight(settings(project=self.pid, files=[name]))
        self.room.remove_project(self.pid)
        with self.assertRaisesRegex(ValueError, "teamProject"):
            self.preview()

    def test_cross_server_race_and_crash_recovery(self):
        self.launch()
        other = Teams(self.room, Updates(demo=True))
        self.addCleanup(other.close)
        v = self.view()
        preview = dict(id=self.key, revision=v["revision"], seat="S1", mode="report")
        with self.assertRaisesRegex(ValueError, "teamController"):
            other.preview(preview)
        self.assertFalse(other.view(dict(id=self.key))["controls"])
        tickets = [(self.s, self.s.preview(preview)["token"]) for _ in range(2)]
        def attempt(pair):
            try:
                pair[0].dispatch({"token": pair[1]})
                return True
            except ValueError:
                return False
        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(attempt, tickets)), 1)
        self.assertTrue(wait(lambda: not self.view()["run"]["active"]))
        self.assertEqual(self.view()["usage"]["calls"], 1)
        with self.assertRaises(ValueError):
            other.control(dict(id=self.key, run=v["run"]["id"], revision=self.view()["revision"], action="recover"))
        with self.s.store.transaction(self.key) as team:
            run = team["runs"][-1]
            run["active"] = uid()
            run["attempts"].append(dict(status="active", id=run["active"]))
            run["remaining"] -= 1
            self.s.store.save(team)
        self.assertTrue(self.view()["recovery"])
        v = self.control("recover")
        self.assertEqual(v["run"]["status"], "paused")
        self.assertEqual(v["run"]["remaining"], 18)
        self.assertEqual(v["run"]["attempts"][-1]["status"], "interrupted")

    def test_idle_controller_restart_and_handover_require_explicit_recovery(self):
        self.launch()
        before = self.preview()
        self.s.close()
        self.s = Teams(self.room, Updates(demo=True))
        self.addCleanup(self.s.close)
        v = self.view()
        self.assertTrue(v["recovery"])
        self.assertEqual(self.s.catalog({})["teams"][0]["status"], "paused")
        self.assertEqual(v["run"]["status"], "paused")
        with self.assertRaises(ValueError):
            self.s.dispatch(dict(token=before["token"]))
        self.control("recover")
        self.assertEqual(self.control("resume")["run"]["remaining"], 20)
        token = self.preview()["token"]
        self.control("handover")
        with self.assertRaises(ValueError):
            self.s.dispatch(dict(token=token))
        successor = Teams(self.room, Updates(demo=True))
        self.addCleanup(successor.close)
        previous, self.s = self.s, successor
        self.control("recover")
        self.control("resume")
        self.assertFalse(previous.view(dict(id=self.key))["controls"])
        self.assertEqual(self.dispatch()["usage"]["calls"], 1)

    def test_corruption_and_newer_format_are_never_overwritten(self):
        self.launch()
        path = self.s.store.path(self.key)
        data = json.loads(path.read_text(encoding="utf-8"))
        for k, value in (("checksum", "invalid"), ("format", 2)):
            path.write_text(json.dumps({**data, k: value}), encoding="utf-8")
            before = path.read_bytes()
            with self.assertRaises(ValueError):
                self.view()
            self.assertEqual(self.s.store.index()[0]["status"], "damaged")
            self.assertEqual(path.read_bytes(), before)
        with self.assertRaises(ValueError):
            self.s.view(dict(id="../api"))

    def test_concurrent_polling_cannot_prevent_atomic_publication(self):
        self.launch()
        def inspect():
            return [self.view()["revision"] for _ in range(12)]
        with ThreadPoolExecutor(max_workers=4) as pool:
            readers = [pool.submit(inspect) for _ in range(3)]
            for _ in range(3):
                self.dispatch()
                self.control("return", seat="S1", reason="review again")
            for reader in readers:
                revisions = reader.result()
                self.assertEqual(revisions, sorted(revisions))
        self.assertEqual(self.view()["usage"]["calls"], 3)
        self.assertFalse(self.view()["recovery"])

    def test_os_lease_blocks_second_process_without_blocking_inspection(self):
        self.launch()
        code = """
import sys
from pathlib import Path
from tablerond import config
from tablerond.cli_updates import Updates
from tablerond.team_service import Teams
config.SETTINGS_PATH=Path(sys.argv[1])
service=Teams(None,Updates(demo=True))
result=service.view(dict(id=sys.argv[2]))
print(result['controls'],result['recovery'],result['usage']['calls'])
"""
        def inspect():
            return subprocess.check_output([sys.executable, "-c", code, str(config.SETTINGS_PATH), self.key],
                                           timeout=20).strip()
        self.assertEqual(inspect(), b"False False 0")
        self.s.close()
        self.assertEqual(inspect(), b"False True 0")

    def test_live_adapter_mock_daily_reservation_disclosure_and_stop(self):
        self.s = Teams(self.room, Updates())
        self.addCleanup(self.s.close)
        self.addCleanup(providers.profiles().clear)
        ident = providers.configure(dict(op="add", provider="ollama", model="fixture", daily=2))
        (self.project / "note.txt").write_text("selected")
        args = settings([seat(profile=ident)], files=["note.txt"], project=self.pid)
        with patch.object(api_client, "request") as send:
            preview = self.s.preflight(args)
            self.assertEqual(preview["issues"][0]["reason"], "teamDisclosure")
            self.assertNotIn("token", preview)
            providers.set_access(self.project, dict(id=ident, level="ask", attachments=True, git=False, revision="default"))
            self.launch(args)
            preview = self.preview()
            send.assert_not_called()
            started, release = threading.Event(), threading.Event()

            def fake(p, key, prompt, maximum, cancelled, before, *, options):
                self.assertTrue(options["structured"])
                self.assertEqual(prompt, preview["prompt"])
                self.assertTrue(before())
                started.set()
                release.wait(5)
                return api_client.Answer('{"report":"late","evidence":{"C1":"secret"}}', (7, 5), False)

            send.side_effect = fake
            try:
                self.s.dispatch(dict(token=preview["token"]))
                self.assertTrue(started.wait(3))
                self.assertFalse(self.view()["recovery"])
                with self.assertRaises(ValueError):
                    self.s.dispatch(dict(token=preview["token"]))
                self.control("stop")
            finally:
                release.set()
            self.assertTrue(wait(lambda: not self.view()["run"]["active"]))
            v = self.view()
            self.assertEqual(v["run"]["status"], "stopped")
            self.assertEqual(v["usage"]["tokens"], 12)
            self.assertNotIn("secret", json.dumps(v))
            self.assertEqual(providers.profile(ident)["calls"], 1)
            self.assertEqual(send.call_count, 1)

    def test_api_endpoint_cannot_accept_credentials_commands_or_bypass_approval(self):
        config.CFG["demo"] = True
        httpd = server.serve(self.room, 0)
        try:
            port = httpd.server_port
            proof = {"Cookie": access.set_cookie(port, httpd.key).split(";")[0],
                     access.HEADER: access.api_token(httpd.key)}
            for path in ("/api/team/dispatch", "/api/team/launch", "/api/team/control", "/api/cli/check",
                         "/api/cli/preferences", "/api/team/preview", "/api/team/preflight"):
                for headers in ({}, {"Cookie": proof["Cookie"]}, {**proof, "Origin": "https://other.invalid"}):
                    self.assertEqual(post_json(port, path, headers, {})[0], 403)
                self.assertEqual(post_json(port, path, proof, dict(command="ignored", key="test"))[0], 400)
            code, raw = post_json(port, "/api/team/preflight", proof, settings())
            self.assertEqual(code, 200)
            choice = dict(token=json.loads(raw)["token"])
            code, raw = post_json(port, "/api/team/launch", proof, choice)
            self.assertEqual(code, 200)
            self.assertEqual(post_json(port, "/api/team/launch", proof, choice)[0], 400)
            self.key = json.loads(raw)["id"]
            state = self.view()
            self.assertFalse(state["controls"])
            self.assertEqual(state["usage"]["calls"], 0)
        finally:
            httpd.shutdown()
            httpd.server_close()

    def test_low_disk_blocks_preflight_and_rereads_before_start(self):
        data = settings()
        token = self.s.preflight(data)["token"]
        with patch("tablerond.team_store.shutil.disk_usage") as disk:
            disk.return_value.free = 50
            blocked = self.s.preflight(data)
            self.assertNotIn("token", blocked)
            self.assertEqual(blocked["issues"][0]["reason"], "teamSpace")
            with self.assertRaises(ValueError):
                self.s.launch(dict(token=token))
        self.assertEqual(self.s.store.index(), [])

    def test_cloud_profile_price_and_uncertain_reservation_no_credential_leak(self):
        self.s = Teams(self.room, Updates())
        self.addCleanup(self.s.close)
        self.addCleanup(providers._KEYS.clear)
        secret = "sample-test-credential"
        ident = providers.configure(dict(op="add", provider="glm", model="fixture", key=secret,
                                         daily=3, input_price="5", output_price="10", cap="0.000001"))
        args = settings([seat(profile=ident)])
        with patch.object(api_client, "request", side_effect=api_client.RequestError("apiNetwork")) as send:
            blocked = self.s.preflight(args)
            self.assertNotIn("token", blocked)
            self.assertEqual(blocked["issues"][0]["reason"], "teamLimit")
            providers.configure(dict(op="edit", id=ident, cap="1"))
            self.launch(args)
            preview = self.preview()
            self.assertGreater(preview["reserve"], 0)
            self.assertNotIn(secret, json.dumps(preview))
            send.assert_not_called()
            v = self.dispatch()
            self.assertEqual(v["run"]["status"], "paused")
            self.assertEqual(providers.profile(ident)["cost"], preview["reserve"])
            self.assertTrue(v["run"]["attempts"][0]["usage"]["unknown"])
            self.assertEqual(v["usage"]["unpriced"], 1)
            self.assertNotIn(secret, self.s.store.path(self.key).read_text(encoding="utf-8"))
            self.assertEqual(send.call_count, 1)

    def test_mixed_git_and_attachment_classification_is_not_bypassed_in_summaries(self):
        self.s = Teams(self.room, Updates())
        self.addCleanup(self.s.close)
        ident = providers.configure(dict(op="add", provider="ollama", model="fixture"))
        providers.set_access(self.project, dict(id=ident, level="free", attachments=True, git=False, revision="default"))
        (self.project / "readme.md").write_text("notes")
        (self.project / "review.PATCH").write_text("private change")
        args = settings([seat(profile=ident)], project=self.pid, files=["readme.md", "review.PATCH"])
        self.assertNotIn("token", self.s.preflight(args))
        args["brief"]["files"] = ["readme.md"]
        self.launch(args)
        self.assertNotIn("private change", self.preview()["prompt"])

    def test_import_only_checked_items_and_revalidate_bytes_on_launch(self):
        folder = self.room.free_folder(self.pid)
        (folder / "attachments").mkdir(parents=True)
        attachment = folder / "attachments" / "notes.txt"
        attachment.write_text("selected file")
        key = self.pid + "/" + folder.name
        state = dict(title="fixture", budget={"usd": 100}, sessions={"abc": "old-session"},
                     messages=[dict(id=0, t=1, who="owner", text="hidden message", attachments=[
                         dict(file="attachments/notes.txt", name="notes.txt", kind="text")]),
                         dict(id=1, t=2, who="codex", text="private comment\nDECISION: use UTF-8\nDECISION: exclude me")])
        config.write_json(folder / "chat.json", state)
        page = team_inputs.choices(self.room, dict(project=self.pid, chat=key))
        self.assertEqual(len(page["items"]), 3)
        with self.assertRaises(ValueError):
            team_inputs.choices(self.room, dict(project="other", chat=key))
        args = settings(project=self.pid)
        args["discussion"] = dict(chat=key, items={i["key"]: i["version"] for i in page["items"]
                                                  if i["label"] != "exclude me"})
        before = self.s.preflight(args)
        attachment.write_text("new file")
        with self.assertRaisesRegex(ValueError, "teamChanged"):
            self.s.launch(dict(token=before["token"]))
        v = self.launch(args)
        prompt = self.preview()["prompt"]
        self.assertIn("new file", prompt)
        self.assertIn("use UTF-8", prompt)
        for secret in ("exclude me", "hidden message", "private comment", "old-session", "usd"):
            self.assertNotIn(secret, json.dumps(v))
            self.assertNotIn(secret, prompt)
        self.assertEqual(v["run"]["remaining"], 20)
        self.assertEqual(v["run"]["sources"][0]["category"], "derived")

    def test_replacing_auditor_opens_fresh_panel_preserves_dissent_and_risk(self):
        self.launch(settings([seat(), seat("auditor"), seat("auditor")], level=4))
        self.dispatch()
        with patch("tablerond.team_service.sample", return_value=json.dumps(
                dict(verdict="return", evidence="dissent", critical={"C1": "unresolved"},
                     checks={"C1": dict(status="fail", evidence="issue")}))):
            self.dispatch()
        old = self.preview()["token"]
        state = self.control("replace", seat="S2", profile="demo-review", reason="availability")
        self.assertEqual(state["ready"], [("S4", "audit"), ("S3", "audit")])
        self.assertEqual(state["run"]["review_history"][0]["votes"]["S2"]["evidence"], "dissent")
        with self.assertRaises(ValueError):
            self.s.dispatch(dict(token=old))
        self.dispatch()
        state = self.dispatch()
        self.assertEqual(state["delivery"]["review"], "approved")
        self.assertEqual(state["delivery"]["holds"], ["F1"])
        self.assertEqual(state["usage"]["calls"], 4)

    def test_failed_shared_reservation_refunds_unsent_attempt_only(self):
        self.s = Teams(self.room, Updates())
        self.addCleanup(self.s.close)
        ident = providers.configure(dict(op="add", provider="ollama", model="fixture"))
        self.launch(settings([seat(profile=ident)], allowance=1))
        with patch.object(providers, "reserve", side_effect=ValueError("apiLimit")), patch.object(api_client, "request") as send:
            v = self.dispatch()
            self.assertEqual(v["run"]["remaining"], 1)
            self.assertEqual(v["usage"]["calls"], 0)
            self.assertEqual(v["run"]["attempts"][-1]["error"], "teamLimit")
            send.assert_not_called()

    def test_explicit_partial_run_never_bypasses_recipient_or_review_requirements(self):
        self.s = Teams(self.room, Updates())
        self.addCleanup(self.s.close)
        first = providers.configure(dict(op="add", provider="ollama", model="writer"))
        other = providers.configure(dict(op="add", provider="ollama", model="auditor"))
        (self.project / "readme.txt").write_text("restricted material")
        providers.set_access(self.project, dict(id=first, level="ask", attachments=True, git=False, revision="default"))
        args = settings([seat(profile=first), seat("auditor", profile=other)], project=self.pid, files=["readme.txt"], level=3)
        preview = self.s.preflight(args)
        self.assertNotIn("token", preview)
        with self.assertRaises(ValueError):
            self.s.launch(dict(token=preview["partialToken"]))
        preview = self.s.preflight(args)
        self.key = self.s.launch(dict(token=preview["partialToken"], partial=True))["id"]
        with patch.object(api_client, "request", return_value=api_client.Answer(
                '{"report":"restricted material","evidence":{"C1":"check"}}', (10, 4), False)) as send:
            v = self.dispatch()
            self.assertFalse(v["delivery"]["ready"])
            with self.assertRaisesRegex(ValueError, "teamDisclosure"):
                self.preview()
            with self.assertRaises(ValueError):
                self.control("accept", version=v["delivery"]["version"])
            self.assertEqual(send.call_count, 1)

    def test_shared_daily_limit_reported_once_and_unpriced_dispatch_is_unknown(self):
        self.s = Teams(self.room, Updates())
        self.addCleanup(self.s.close)
        ident = providers.configure(dict(op="add", provider="ollama", model="fixture", daily=1))
        plan = settings([seat(profile=ident), seat("auditor", profile=ident)], level=3)
        preview = self.s.preflight(plan)
        self.assertEqual([x["reason"] for x in preview["issues"]], ["teamCapacity"])
        self.assertEqual(preview["minimum"], 2)
        self.key = self.s.launch(dict(token=preview["partialToken"], partial=True))["id"]
        self.assertIsNone(self.preview()["reserve"])
        self.assertEqual(providers.profile(ident)["calls"], 0)
