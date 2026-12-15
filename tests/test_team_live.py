"""Exercise the actual scheduler and owner endpoints with deterministic participants."""
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from test_tablerond import Base, wait
from test_team_service import seat, settings
from tablerond import config, team_actions, team_archive, team_commands, team_continuity, team_mandate
from tablerond import team_reports, team_scheduler, workspace_review, workspace_turns
from tablerond.cli_updates import Updates
from tablerond.team_service import Teams
from tablerond.team_store import uid
from tablerond.workspaces import Workspaces


def hire(grade="senior"):
    return dict(grade=grade, profile="demo-local", model="stand-in", purpose="Validate input",
                staffing_reason="Independent task", expected_benefit="New checks", selection_reason="Approved")


class Live(Base):
    def setUp(self):
        super().setUp()
        config.CFG["work_mode"] = True
        self.teams = Teams(self.room, Updates(demo=True))
        self.ws = Workspaces(self.teams)
        self.addCleanup(self.teams.close)

    def launch(self, roster=None, *, level=0, review=None, **options):
        sample = settings(roster, project=self.pid, level=level)
        sample["mandate"] = dict(staffing="hierarchy", profiles=["demo-local"], future=True, **options)
        if review:
            sample["brief"]["review"].update(review)
        preview = self.teams.preflight(sample)
        self.assertFalse(preview["issues"])
        self.key = self.teams.launch(dict(token=preview["token"]))["id"]
        return self.view()

    def view(self):
        return self.teams.view(dict(id=self.key))

    def action(self, kind, **params):
        view = self.view()
        data = dict(id=self.key, revision=view["revision"], run=view["run"]["id"], action=kind,
                    reason="test purpose", **params)
        proposal = team_actions.preview(self.teams, data)
        team_actions.apply(self.teams, dict(token=proposal["token"]))
        return self.view()

    def control(self, kind, **params):
        view = self.view()
        self.teams.control(dict(id=self.key, revision=view["revision"], run=view["run"]["id"], action=kind, **params))
        return self.view()

    def send(self, who="S1", mode="report", **params):
        args = dict(id=self.key, revision=self.view()["revision"], seat=who, mode=mode, **params)
        token = self.teams.preview(args)["token"]
        self.teams.dispatch(dict(token=token))
        self.assertTrue(wait(lambda: not self.view()["run"]["active"]))
        return self.view()

    def manage(self, action, args, who="S1", key=None):
        view = self.view()
        req = dict(request_id=key or uid(), expected_revision=view["revision"], action=action,
                   task=view["run"]["seats"][who]["assignment"], arguments=args)
        with patch("tablerond.team_service.sample", return_value=json.dumps(dict(report="work", requests=[req]))):
            result = self.send(who, "manage", note="review")
        return result["run"]["attempts"][-1]["outcomes"][req["request_id"]]

    def copy(self, seat, path, tools=None):
        data = dict(binding=dict(team=self.key, run=self.view()["run"]["id"], seat=seat), paths=[path], write=[path],
                    tools=tools or ["create_file"], tests=[])
        plan = self.ws.preflight(data)
        return self.ws.create(dict(kind=plan["kind"], token=plan["token"]))

    def test_all_live_policy_combinations(self):
        from itertools import product
        from tablerond import team_policy
        seen = set()
        for level, selected in [(0, False)] + list(product(range(1, 5), (False, True))):
            roster = [seat()] + [seat("auditor", "owner", "demo-review") for _ in range(2 if level == 4 else int(level > 1))]
            args = settings(roster, project=self.pid, level=level)
            args["brief"]["review"]["categories"] = ["report"] if selected else []
            run, _ = team_reports.brief(args["brief"], team_reports.roster(roster), self.project, demo=True)
            for preset, edits, tests, builds in product(team_policy.PRESETS, team_mandate.MODES,
                                                         team_policy.JOB_MODES, team_policy.JOB_MODES):
                policy = dict(staffing=preset, edits=edits, tests=tests, builds=builds,
                              tools=["create_file", "build", "run_tests"], writers=["S1"], paths=["draft"])
                team_mandate.configure(run, policy, self.project, True)
                review = team_reports.start_delivery(run, "trial")
                self.assertEqual(review.current.level, level)
                for key, value in policy.items():
                    self.assertEqual(run["mandate"][key], value)
                for op, mode in (("run_tests", tests), ("build", builds)):
                    if mode == "disabled":
                        with self.assertRaises(ValueError):
                            team_mandate.permit_tool(run, "S1", op, ["draft"], controller=self.teams.controller)
                    else:
                        team_mandate.permit_tool(run, "S1", op, ["draft"], controller=self.teams.controller)
                seen.add((level, selected, preset, edits, tests, builds))
        self.assertEqual(len(seen), 486)

    def test_optimizer_requires_matching_profiles_and_complete_evidence(self):
        from copy import deepcopy
        from tablerond import team_learning
        from tablerond.team_store import digest
        sample = settings([seat(), seat("junior", "S1")], project=self.pid)
        sample["mandate"] = dict(automatic=True, optimize=True, profiles=["demo-review"],
                                 fallbacks={"S2": ["demo-review"]})
        self.key = self.teams.launch(dict(token=self.teams.preflight(sample)["token"]))["id"]
        self.send(mode="plan")
        team = self.teams.store.load(self.key)
        run = team["runs"][-1]
        workload = team_learning.workload(run, "S2", "contribute")
        self.assertIsNone(team_learning.route(self.teams, team, "S2", optimize=True))
        for profile, duration in (("demo-review", 1.0), ("demo-local", 2.0)):
            for idx in range(3):
                old = deepcopy(run)
                old.update(status="accepted", id=uid(), submissions={"S2": {"attempt": "a"}}, defects={"S2": 0})
                old["attempts"] = [dict(id="a", seat="S2", requested=profile, signature=digest(profile),
                    model="stand-in", provider=profile, workload=workload, usage=dict(estimated=0),
                    duration=duration, verified=True)]
                team["runs"].insert(0, old)
        decision = team_learning.route(self.teams, team, "S2", optimize=True)
        self.assertEqual(decision["next"], "demo-review")
        self.assertEqual(team["runs"][-1]["seats"]["S2"]["profile"], "demo-local")
        team["runs"][0]["defects"].clear()
        self.assertIsNone(team_learning.route(self.teams, team, "S2", optimize=True))

    def test_independent_meeting_cancelled_by_skill_revocation(self):
        started, release = threading.Event(), threading.Event()
        self.launch([seat(), seat("junior", "S1")])
        self.action("skill", value=dict(name="check", purpose="verify", inputs=[], tools=[],
                                       bindings={}, instructions="Look for errors"))
        self.action("pin", seat="S1", name="check", version=1)
        self.send(mode="plan")
        self.control("meet", people=["S2", "S1"], mode="blind", question="Result?", expected="evidence")
        def late(*_):
            started.set()
            release.wait(5)
            return json.dumps(dict(report="old"))
        with patch("tablerond.team_service.sample", side_effect=late):
            args = dict(id=self.key, revision=self.view()["revision"], seat="S2", mode="meeting")
            self.teams.dispatch(dict(token=self.teams.preview(args)["token"]))
            try:
                self.assertTrue(started.wait(5))
                self.action("revokeSkill", key="check@1")
            finally:
                release.set()
            self.assertTrue(wait(lambda: not self.view()["run"]["active"]))
        run = self.view()["run"]
        self.assertEqual(run["attempts"][-1]["error"], "teamCancelled")
        self.assertFalse(run["meetings"][-1]["answers"])
        self.assertIsNone(run["plan"])
        self.assertTrue(run["derived"])

    def test_active_time_uses_subsecond_overlap(self):
        from tablerond import team_resources, team_analytics
        rows = [dict(started=start, finished=int(start), duration=0.2) for start in (10.01, 10.21, 10.31)]
        self.assertAlmostEqual(team_resources.active_seconds(dict(attempts=rows)), 0.5)
        self.assertAlmostEqual(team_analytics.metrics(rows)["activeSeconds"], 0.5)
        self.assertAlmostEqual(team_analytics.metrics(rows)["participantSeconds"], 0.6)

    def test_multipart_checkpoint_and_reconstruction(self):
        self.launch(paths=["a"], tools=["create_file", "build"], builds="ask", writers=["S1"])
        ref = self.copy("S1", "a", ["create_file", "build"])
        for op, args in [("create_file", dict(path="a", text="x"*4000))] + [("build", dict(profile="source"))]*3:
            view = self.ws.view(ref)
            self.ws.execute(dict(id=ref["id"], revision=view["revision"], request=dict(request_id=uid(),
                tool=op, snapshot=view["current"], arguments=args)))
        state = self.send()
        with patch.object(team_archive, "MAX", 12500):
            self.control("accept", version=state["delivery"]["version"])
        pieces = self.view()["run"]["checkpoints"]
        self.assertGreater(len(pieces), 1)
        self.assertTrue(all(c["total"] == len(pieces) for c in pieces))
        sections = [team_archive.verify(team_archive.inspect(self.ws, dict(id=c["id"], test=True))["content"])["sections"]
                    for c in pieces]
        self.assertEqual(sum(len(s.get("artifacts", [])) for s in sections), 3)
        self.assertEqual(sum(len(s.get("snapshots", [])) for s in sections), 2)

    def test_qualified_idle_seat_is_reused_before_expanding(self):
        self.launch(limits=dict(hires=1))
        first = self.manage("hire", hire())
        second = self.manage("hire", hire())
        self.assertTrue(second["reused"])
        self.assertEqual(second["seat"], first["seat"])
        self.assertEqual(self.view()["run"]["hires"], 1)

    def test_owner_can_clear_revoked_manager_hold(self):
        self.launch([seat(), seat("junior", "S1")])
        receipt = self.manage("freeze", dict(seat="S2"))
        self.assertEqual(receipt["status"], "applied")
        self.assertTrue(self.view()["run"]["holdOwners"][receipt["hold"]]["assignment"])
        self.action("releaseManagerHold", key=receipt["hold"])
        self.assertFalse(team_reports.held(self.view()["run"]))

    def test_mixed_and_unfinished_envelopes_are_not_structured_orders(self):
        from tablerond import api_client
        for extra in (dict(tool_calls=[{}]), dict(function_call={"name": "other"}), dict(role="user")):
            reply = dict(choices=[dict(message=dict(content='{"report":"test"}', **extra), finish_reason="stop")])
            with self.assertRaises(ValueError):
                api_client.decode("chat", reply, structured=True)
        thought = dict(choices=[dict(message=dict(content='<think>ignore</think>{"report":"test"}'), finish_reason="stop")])
        self.assertEqual(api_client.decode("chat", thought).text, '{"report":"test"}')
        with self.assertRaises(api_client.RequestError):
            api_client.decode("chat", thought, structured=True)

    def test_resource_exhaustion_holds_management_and_other_actions(self):
        self.launch(resources=dict(caps=dict(calls=1)))
        self.assertEqual(self.manage("hire", hire())["status"], "needsOwner")
        run = self.view()["run"]
        self.assertEqual(len(run["seats"]), 1)
        self.assertEqual(run["status"], "paused")
        with self.assertRaisesRegex(ValueError, "teamResource"):
            self.control("resume")
        self.launch(writers=["S1"], paths=["draft"], tools=["run_tests"], tests="ask",
                    resources=dict(caps=dict(jobs=1)))
        binding = dict(team=self.key, run=self.view()["run"]["id"], seat="S1")
        plan = self.ws.preflight(dict(binding=binding, paths=["draft"], write=[], tools=["run_tests"],
                                      tests=[dict(path="draft", check="absent")]))
        self.ws.create(dict(token=plan["token"], kind=plan["kind"]))
        self.assertEqual(self.view()["resources"]["jobs"], 1)
        self.assertEqual(self.view()["run"]["status"], "paused")
        with self.assertRaises(ValueError):
            self.send()

    def test_stale_copy_after_repeated_hold_and_narrowing(self):
        from tablerond import team_management
        state = self.launch(paths=["a"], tools=["create_file"], writers=["S1"])
        copy = self.copy("S1", "a")
        plan = workspace_turns.preview(self.ws, dict(copy, note="one change", profile="demo-local", native=True))
        self.assertTrue(plan["functions"])
        for release in (False, True):
            args = dict(id=self.key, revision=self.view()["revision"], action="hold", reason="inspection",
                        seat="S1", scope="subtree", release=release)
            approval = team_management.preview(self.teams, args)
            team_management.apply(self.teams, dict(token=approval["token"]))
        with self.assertRaises(ValueError):
            workspace_turns.dispatch(self.ws, dict(token=plan["token"]))
        self.action("policy", value=dict(state["run"]["mandate"], paths=["b"]))
        with self.assertRaisesRegex(ValueError, "wsPaths"):
            workspace_review.review(self.ws, dict(copy, action="submit"))

    def test_attached_choice_and_author_cannot_be_substituted(self):
        self.launch(writers=["S1"], tools=["create_file"], paths=["a"])
        ref = self.copy("S1", "a")
        self.ws.execute(dict(ref, request=dict(tool="create_file", arguments=dict(path="a", text="answer"),
                                               request_id=uid(), snapshot="V1")))
        for action in ("offer", "submit"):
            view = self.ws.view(ref)
            data = dict(id=ref["id"], revision=view["revision"], action=action)
            workspace_review.decide(self.ws, dict(token=workspace_review.review(self.ws, data)["token"]))
            if action == "offer":
                self.action("approveWork", key=ref["id"])
        with self.assertRaisesRegex(ValueError, "wsIndependent"):
            self.action("changeReview", value=dict(level=1, rule="majority", threshold=None))
        with self.assertRaisesRegex(ValueError, "teamHeld"):
            self.action("approveWork", key=ref["id"])
        self.assertEqual(self.view()["run"]["review"]["level"], 0)

    def test_selected_handoff_never_unlocks_an_unrelated_workspace(self):
        from tablerond import workspace_merge
        state = self.launch([seat(), seat("junior", "S1")], writers=["S1", "S2"],
                            paths=["a"], tools=["create_file"])
        self.send(mode="plan")
        child = self.copy("S2", "a")
        approval = workspace_review.review(self.ws, dict(child, action="handback"))
        workspace_review.decide(self.ws, dict(token=approval["token"]))
        self.action("takeover", key=child["id"], seat="S1")
        with self.assertRaisesRegex(ValueError, "teamHeld"):
            self.copy("S1", "a")
        plan = workspace_merge.preview(self.ws, dict(binding=dict(team=self.key, run=state["run"]["id"], seat="S1"),
                                                  inputs=[dict(id=child["id"], version="V1")], reason="complete"))
        destination = workspace_merge.create(self.ws, dict(token=plan["token"]))
        self.assertEqual(self.view()["run"]["takeovers"]["S1"]["destination"], destination["id"])
        self.ws.execute(dict(destination, request=dict(request_id=uid(), snapshot="V2", tool="create_file",
                                                       arguments=dict(path="a", text="final"))))
        with self.assertRaisesRegex(ValueError, "teamHeld"):
            self.copy("S1", "a")

    def test_conflicting_memory_requires_resolution_and_backup_respects_deletion(self):
        from tablerond import team_memory
        self.launch()
        def memory(action, **kw):
            plan = team_memory.preview(self.teams, dict(id=self.key, revision=self.view()["revision"], action=action, **kw))
            team_memory.apply(self.teams, dict(token=plan["token"]))
            return self.view()["run"]
        entry = dict(kind="hypothesis", scope="project", seat="", text="First", evidence="Same source",
                     confidence="low", conditions="", expires=None)
        memory("add", entry=entry)
        run = memory("add", entry=dict(entry, text="Second"))
        self.assertTrue(team_memory.visible(run, "S1")[0]["commonSource"])
        keys = [x["id"] for x in run["memory"]]
        run = memory("dispute", key=keys[0], other=keys[1])
        self.assertFalse(team_memory.visible(run, "S1"))
        checkpoint = team_archive.capture(self.ws, dict(id=self.key, run=run["id"], sections=["memory"],
                                                         revision=self.view()["revision"]))
        run = memory("delete", key=keys[0])
        self.assertEqual(len(team_memory.visible(run, "S1")), 1)
        with self.assertRaises(ValueError):
            team_archive.restore(self.ws, team_archive.subset(checkpoint, "fingerprint content"))

    def test_effort_and_native_envelopes_use_the_same_validator(self):
        from tablerond import api_client, team_protocol
        self.launch(efforts={"demo-local": "medium"})
        self.assertEqual(self.send()["run"]["attempts"][0]["effort"], "medium")
        args = dict(tool="read_file", request_id=uid(), arguments=dict(path="a.txt"), snapshot="V2")
        spec = dict(name="tablerond", arguments=json.dumps(args))
        request = dict(type="function", function=spec)
        message = dict(content="", tool_calls=[request])
        options = dict(native=["read_file"], effort="medium")
        encoded = api_client.encode(dict(model="sample", provider="openai"), "prompt", 30, options)
        self.assertEqual(encoded["reasoning"]["effort"], "medium")
        self.assertEqual(encoded["tools"][0]["name"], "tablerond")
        samples = {
            "completion": dict(choices=[dict(message=message, finish_reason="tool_calls")]),
            "responses": dict(status="completed", output=[dict(spec, type="function_call")]),
            "messages": dict(stop_reason="tool_use", content=[dict(type="tool_use", name="tablerond", input=args)]),
            "ollama": dict(done=True, message=dict(content="", tool_calls=[dict(function=dict(spec, arguments=args))]))}
        for name, response in samples.items():
            reply = api_client.decode(name, response, ["read_file"])
            self.assertEqual(team_protocol.tool(reply.text), team_protocol.tool(args, native=True))
            with self.assertRaises((ValueError, api_client.RequestError)):
                api_client.decode(name, response, ["create_file"])
        for bad in (dict(message, content="and this"), dict(message, tool_calls=[request, request])):
            with self.assertRaises(ValueError):
                api_client.decode("chat", dict(choices=[dict(message=bad, finish_reason="tool_calls")]), ["read_file"])
        with self.assertRaises(api_client.RequestError):
            api_client.encode(dict(model="sample", provider="ollama"), "prompt", 20, options)

    def test_probe_uses_no_project_and_rejects_replay(self):
        from tablerond import team_probe
        params = dict(profile="demo-local")
        for step in team_probe.STEPS:
            plan = team_probe.preview(self.teams, params)
            self.assertEqual(step, plan["step"])
            self.assertNotIn(str(self.project), plan["prompt"])
            result = team_probe.dispatch(self.teams, dict(token=plan["token"]))
            self.assertTrue(result["evidence"]["checks"][step])
            with self.assertRaises(ValueError):
                team_probe.dispatch(self.teams, dict(token=plan["token"]))
            params = dict(next=result.get("next"))
        self.assertEqual(result["evidence"]["protocol"], "verified")
        self.assertEqual(team_probe.evidence(self.teams, plan["card"])["protocol"], "verified")
        self.assertEqual(team_probe.evidence(self.teams, dict(plan["card"], signature="new"))["protocol"], "unverified")

    def test_assigned_criteria_and_quality_observations(self):
        from tablerond import team_learning
        self.launch(targets={"S1": ["C1"]})
        view = self.send()
        self.assertFalse(view["coverage"]["C1"]["reason"])
        self.assertTrue(view["coverage"]["C1"]["attempts"]["S1"])
        self.control("accept", version=view["delivery"]["version"])
        run = self.action("outcome", seat="S1", count=0)["run"]
        matched = team_learning.workload(run, "S1", "report")
        self.assertEqual(team_learning.observations([run], matched)[0]["defects"], 0)
        run = self.action("outcome", seat="S1", count=2)["run"]
        self.assertEqual(team_learning.observations([run], matched)[0]["defects"], 2)
        self.assertEqual(run["qualityHistory"][-1]["previous"], 0)

    def test_retirement_keeps_copy_without_authority(self):
        self.launch([seat(), seat("junior", "S1")], tools=["create_file"], writers=["S2"], paths=["draft"])
        self.send(mode="plan")
        copy = self.copy("S2", "draft")
        live = self.view()["run"]
        self.action("retire", seat="S2", parent="S1")
        self.assertNotIn("problem", self.ws.view(copy))
        self.assertTrue(self.ws.index(dict(binding=dict(team=self.key, run=live["id"], seat="S2")))["copies"])
        with self.assertRaises(ValueError):
            self.ws.execute(dict(copy, request=dict(request_id=uid(), snapshot="V1", tool="create_file",
                                                   arguments=dict(path="draft", text="late"))))

    def test_branch_budget_needs_owner_even_with_assignment_rights(self):
        branches = {"S2": {"calls": 5}, "S3": {"calls": 3}}
        self.launch([seat(), seat("senior", "S1"), seat("middle", "S1")], resources=dict(branches=branches))
        args = dict(seat="S2", destination="S3", metric="calls", amount=2)
        self.assertEqual(self.manage("reallocate", args)["status"], "needsOwner")
        run = self.view()["run"]
        self.assertEqual(run["resources"]["branches"], branches)
        view = self.action("decision", key=next(iter(run["receipts"])), allow=True)
        self.assertEqual(view["run"]["resources"]["branches"], {"S2": {"calls": 3}, "S3": {"calls": 5}})

    def test_replacement_and_configuration_respect_grade_scope(self):
        run = self.launch([seat(), seat("senior", "S1")], grades=["junior"])["run"]
        assignment = run["seats"]["S2"]["assignment"]
        for action in ("replace", "configure"):
            args = dict(seat="S2", profile="demo-local", model="stand-in", reason="coverage")
            self.assertEqual(self.manage(action, args)["status"], "needsOwner")
            self.assertEqual(self.view()["run"]["seats"]["S2"]["assignment"], assignment)

    def test_management_memory_remains_restricted_and_checks_expiry(self):
        from tablerond import team_memory
        deadline = int(time.time()) + 600
        self.launch(resources=dict(deadline=deadline))
        def memory(action, **kw):
            plan = team_memory.preview(self.teams, dict(id=self.key, revision=self.view()["revision"], action=action, **kw))
            team_memory.apply(self.teams, dict(token=plan["token"]))
            return self.view()["run"]
        entry = dict(kind="fact", scope="project", seat="", text="First", evidence="Verified",
                     confidence="high", conditions="", expires=deadline - 30)
        run = memory("add", entry=entry)
        ctx = team_memory.guard(run, "S1")
        self.assertFalse(team_memory.expired(ctx))
        with patch("tablerond.team_memory.time.time", return_value=entry["expires"]):
            self.assertTrue(team_memory.expired(ctx))
        self.manage("hire", hire())
        run = memory("delete", key=run["memory"][0]["id"])
        self.assertTrue(run["attempts"][-1]["protected"])
        self.assertTrue(run["derived"])
        self.assertIn({"category": "derived"}, team_memory.inputs(run, "S1"))
        self.assertEqual(team_memory.guard(run, "S1")["expires"], deadline)
        old = dict(run, derived=False, attempts=[dict(mode="manage")])
        self.assertTrue(team_memory.restricted(old))

    def test_expired_result_cannot_be_submitted(self):
        self.launch()
        with patch("tablerond.team_memory.expired", return_value=True):
            run = self.send()["run"]
        self.assertEqual(run["attempts"][-1]["status"], "failed")
        self.assertEqual(run["attempts"][-1]["error"], "teamCancelled")
        self.assertFalse(run["submissions"])

    def test_invalid_import_graph_never_creates_a_team(self):
        self.launch()
        rows = [dict(id="S1", parent="owner", grade="architect"), dict(id="S2", parent="S2", grade="junior")]
        saved = dict(name="Cycle", sections=dict(roster=rows, brief=dict(criteria={"C1": "required"})))
        with (patch("tablerond.team_continuity.safeio.read_bytes", return_value=b"{}"),
              patch.object(team_archive, "verify", return_value=saved)):
            with self.assertRaisesRegex(ValueError, "archiveInvalid"):
                team_continuity.template(self.ws, dict(id=uid()))

    def test_hierarchy_and_signed_management_turns(self):
        self.launch(limits=dict(hires=3, seats=4))
        self.assertEqual(self.manage("hire", hire())["seat"], "S2")
        rights = ["hire", "appoint"]
        self.assertEqual(self.manage("appoint", dict(seat="S2", perform=rights, assign=rights,
                                                     delegate=rights))["status"], "applied")
        self.assertEqual(self.manage("hire", hire("middle"), "S2")["seat"], "S3")
        self.manage("appoint", dict(seat="S3", perform=["hire"], assign=[], delegate=[]), "S2")
        self.assertEqual(self.manage("hire", hire("junior"), "S3")["seat"], "S4")
        self.assertEqual(self.manage("hire", hire(), "S4")["status"], "refused")
        self.assertEqual(self.manage("hire", hire(), "S1")["status"], "refused")
        self.assertEqual(self.manage("transfer", dict(seat="S1", parent="S2", reason="bad"), "S3")["status"], "refused")
        self.assertEqual(len(self.view()["run"]["seats"]), 4)

    def test_supervised_proposal_is_inert_and_reviewed_once(self):
        self.launch()
        self.action("policy", value=dict(staffing="supervised", profiles=["demo-local"]))
        self.assertEqual(self.manage("hire", hire())["status"], "needsOwner")
        run = self.view()["run"]
        self.assertEqual(len(run["seats"]), 1)
        key = next(iter(run["receipts"]))
        view = self.action("decision", key=key, allow=True)
        self.assertEqual(len(view["run"]["seats"]), 2)
        with self.assertRaises(ValueError):
            self.action("decision", key=key, allow=True)

    def test_skills_instructions_revocation_and_questions_during_pause(self):
        self.launch(instructions=[dict(scope="owner", source="owner", key="locale", value="en", seat="")])
        skill = dict(name="format", purpose="format", instructions="Use headings", tools=["edit_file"],
                     inputs=[], bindings={"locale": "ru"})
        self.action("skill", value=skill)
        with self.assertRaisesRegex(ValueError, "teamInstruction"):
            self.action("pin", seat="S1", name="format", version=1)
        self.action("skill", value=dict(skill, bindings={"locale": "en"}))
        state = self.action("pin", seat="S1", name="format", version=2)
        self.assertEqual(state["effective"]["S1"]["missing"], ["edit_file"])
        self.assertFalse(team_mandate.permitted(state["run"], "S1", "edit_file"))
        preview = self.teams.preview(dict(id=self.key, revision=state["revision"], seat="S1", mode="report"))
        self.assertIn("Use headings", preview["prompt"])
        self.action("revokeSkill", key="format@2")
        with self.assertRaises(ValueError):
            self.teams.dispatch(dict(token=preview["token"]))
        self.control("pause")
        state = self.send(mode="question", note="What changed?")
        self.assertEqual(state["run"]["status"], "paused")
        self.assertEqual(state["run"]["attempts"][-1]["status"], "answered")
        self.assertFalse(state["run"]["submissions"])

    def test_owner_intents_preserve_and_reopen_exact_work(self):
        self.launch()
        version = self.send()["delivery"]["version"]
        state = self.action("suggestion", seat="S1", text="Consider another option")
        self.assertEqual(state["delivery"]["version"], version)
        self.assertIsNone(self.action("direction", seat="S1", text="Review it")["delivery"])
        key = self.view()["run"]["messages"][-1]["id"]
        self.assertFalse(self.action("retract", key=key)["run"]["directions"])

    def test_parallel_copy_operations_overlap_and_global_allowance(self):
        self.launch([seat(), seat("junior", "S1"), seat("junior", "S1")], writers=["S2", "S3"],
                    tools=["create_file"], paths=["a.txt", "b.txt"], resources=dict(parallel=2, caps={"calls": 6}))
        self.send(mode="plan")
        first = self.copy("S2", "a.txt")
        second = self.copy("S3", "b.txt")
        barrier = threading.Barrier(2)
        original = workspace_turns.sample
        def answer(*args):
            barrier.wait(timeout=4)
            return original(*args)
        def preview(ref):
            return workspace_turns.preview(self.ws, dict(ref, profile="demo-local", note="create"))["token"]
        tokens = [preview(ref) for ref in (first, second)]
        with patch.object(workspace_turns, "sample", side_effect=answer), ThreadPoolExecutor(2) as pool:
            outcomes = list(pool.map(lambda token: workspace_turns.dispatch(self.ws, dict(token=token)), tokens))
        self.assertTrue(all("token" in v for v in outcomes), outcomes)
        for proposal in outcomes:
            workspace_turns.confirm(self.ws, dict(token=proposal["token"]))
        self.assertEqual(self.view()["resources"]["operations"], 2)
        self.assertEqual(self.view()["resources"]["calls"], 3)
        self.assertEqual(self.view()["run"]["remaining"], 17)
        self.assertFalse((self.project / "a.txt").exists())

    def test_approval_is_rechecked_after_path_hold_and_exception_consumed_once(self):
        self.launch(paths=["a"], tools=["create_file"])
        self.action("allow", value=dict(seat="S1", tool="create_file", path="a", seconds=120, uses=1))
        ref = self.copy("S1", "a")
        call = dict(ref, request=dict(request_id=uid(), tool="create_file", snapshot="V1", arguments=dict(path="a", text="x")))
        state = self.action("holdTool", seat="S1", tool="", path="a")
        with self.assertRaisesRegex(ValueError, "teamHeld"):
            self.ws.execute(call)
        self.action("releaseTool", key=next(iter(state["run"]["toolHolds"])))
        self.ws.execute(call)
        self.assertEqual(self.view()["run"]["exceptions"][0]["remaining"], 0)
        self.assertTrue(self.ws.execute(call)["duplicate"])
        with self.assertRaisesRegex(ValueError, "wsDenied"):
            self.copy("S1", "a")

    def test_code_only_review_blocks_unreviewed_mixed_candidate(self):
        self.launch(level=3, review=dict(categories=["code"]), tools=["create_file"], paths=["a"], writers=["S1"])
        ref = self.copy("S1", "a")
        with self.assertRaisesRegex(ValueError, "teamReview"):
            workspace_review.review(self.ws, dict(ref, action="submit"))
        state = self.send()
        self.assertTrue(state["delivery"]["ready"])

    def test_several_resources_and_reserve_bound_admission(self):
        self.launch([seat(), seat("senior", "S1"), seat("junior", "S1")], automatic=True,
                    resources=dict(caps=dict(calls=3), reserves=dict(delivery=dict(calls=1))))
        plan = team_scheduler.preview(self.teams, dict(id=self.key, revision=self.view()["revision"], calls=8,
            parallel=4, seconds=100, reserve=0, unattended=True, disconnect=False))
        team_scheduler.start(self.teams, dict(token=plan["token"]))
        self.assertTrue(wait(lambda: not self.view()["run"]["active"]))
        self.assertEqual(self.view()["usage"]["calls"], 2)
        self.assertFalse(self.view()["delivery"])

    def test_automatic_checkpoint_restore_and_separate_template(self):
        self.launch()
        state = self.send()
        self.control("accept", version=state["delivery"]["version"])
        row = self.view()["run"]["checkpoints"][0]
        self.assertEqual(row["reason"], "accept")
        restored = team_continuity.template(self.ws, dict(id=row["id"]))
        self.assertEqual(restored["roster"][0]["profile"], "")
        self.assertNotIn("mandate", restored)
        self.assertEqual(len(team_archive.index(self.ws, {})["items"]), 1)
        with self.assertRaisesRegex(ValueError, "teamRetained"):
            team_continuity.purge_preview(self.ws, dict(id=row["id"]))

    def test_duplicate_batch_and_unrelated_actors_have_distinct_receipts(self):
        self.launch()
        run = self.view()["run"]
        first = dict(request_id="r", expected_revision=1, task=run["seats"]["S1"]["assignment"],
                     action="hire", arguments=hire())
        second = dict(first, request_id="s", after=["r"], action="freeze", arguments=dict(seat="S2"))
        reply = team_commands.decode(json.dumps(dict(report="ok", requests=[first, second])))
        attempt = dict(seat="S1", expected=1, id=uid())
        result = team_commands.process(run, attempt, reply, self.project, True)
        self.assertEqual(result["s"]["status"], "applied")
        self.assertEqual(team_commands.process(run, attempt, reply, self.project, True), result)
        self.assertEqual(len(run["seats"]), 2)
        self.assertIn("S2", team_reports.held(run))
