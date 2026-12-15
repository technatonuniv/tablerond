"""No provider, real workspace or browser session is used by these scenarios."""
import json
import unittest
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

from tablerond.team_authority import Profile, Rights
from tablerond.team_context import Material, Rule, Skill, instructions
from tablerond.team_meter import Meter
from tablerond.team_policy import OWNER, TOOLS, Policy
from tablerond.team_run import Simulation
from tablerond.team_tools import Scope

PROFILE = Profile("local", "sample", "high", TOOLS)
SCOPE = Scope(TOOLS, (".",), (".",), (".",))
HIRE = dict(grade="senior", profile="local", model="sample", effort="high", purpose="Check input",
            staffing_reason="author cannot review", expected_benefit="independent evidence",
            selection_reason="available locally")


def message(*requests):
    return json.dumps(dict(report="decision", requests=requests))


def request(key="x", action="hire", task="T1", revision=1, **args):
    return dict(request_id=key, expected_revision=revision, task=task, action=action, arguments=args)


class Team(unittest.TestCase):
    def make(self, preset="hierarchy", allowance=None, **kw):
        policy = Policy(staffing=preset, tools=TOOLS, work_mode=True, edits="repeat", **kw)
        self.run_case = Simulation(policy, [PROFILE], PROFILE, meter=Meter(allowance))
        self.r = self.run_case.roster
        self.t = self.run_case.task("R1", "validate settings", scope=SCOPE)
        return self.run_case

    def send(self, *reqs, seat="S1", task="T1"):
        run = self.run_case
        return run.receive(run.launch(seat, task), message(*reqs))

    def test_chain_skip_levels_revocation_and_audit(self):
        run = self.make()
        self.assertEqual(self.send(request(**HIRE))["x"]["value"], "S2")
        appoint = dict(seat="S2", perform=["hire", "appoint"], assign=["hire"], delegate=[])
        self.send(request("a", "appoint", **appoint))
        self.assertEqual(self.send(request(**dict(HIRE, grade="middle")), seat="S2")["x"]["value"], "S3")
        appoint.update(seat="S3", perform=["hire"], assign=[])
        self.send(request("a", "appoint", **appoint), seat="S2")
        self.assertEqual(self.send(request(**dict(HIRE, grade="junior")), seat="S3")["x"]["value"], "S4")
        self.assertEqual(self.send(request("j", **dict(HIRE, grade="junior")))["j"]["value"], "S5")
        self.assertEqual(self.r.ancestors("S4"), ("S3", "S2", "S1", OWNER))
        self.assertEqual(self.r.common_manager(("S4", "S5")), "S1")
        self.assertEqual(self.r.common_manager(("S3", "S4")), "S3")
        for parent, grade in (("S4", "junior"), ("S2", "senior"), ("S1", "architect")):
            with self.assertRaises(ValueError):
                self.r.add(parent, "T1", parent, grade, PROFILE)
        with self.assertRaises(ValueError):
            self.r.add("S1", "T1", OWNER, "senior", PROFILE, branch="auditor")
        audit = self.r.add(OWNER, "T1", OWNER, "senior", PROFILE, branch="auditor")
        with self.assertRaises(ValueError):
            run.assign("T1", audit)
        with self.assertRaises(ValueError):
            run.grant(audit, "T1", Rights(frozenset({"edit_file"})))
        self.assertFalse(self.r.oversees("S1", audit))
        run.grant("S2", "T1", Rights())
        self.assertFalse(self.r.can("S3", "T1", "hire"))
        run.grant("S2", "T1", Rights(frozenset({"hire"}), frozenset({"hire"})))
        self.assertFalse(self.r.can("S3", "T1", "hire"))

    def test_hire_race_last_capacity(self):
        run = self.make(seats=4)
        for expected in ("S2", "S3"):
            self.assertEqual(self.r.add(OWNER, "T1", "S1", "senior", PROFILE), expected)
            run.grant(expected, "T1", Rights(frozenset({"hire"})))
        req = request(revision=run.tasks["T1"].revision, **dict(HIRE, grade="junior"))
        dispatches = [run.launch(s, "T1") for s in ("S2", "S3")]
        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(lambda d: run.receive(d, message(req))["x"]["status"], dispatches))
        self.assertCountEqual(outcomes, ["applied", "refused"])
        self.assertEqual(len(self.r.seats), 4)

    def test_wrong_effort_duplicate_dependencies_unknown_actions(self):
        run = self.make()
        bad = request("bad", **dict(HIRE, effort="unsupported"))
        other = request("hire", **HIRE)
        results = self.send(bad, dict(request("next", **HIRE), after=["bad"]), other)
        self.assertEqual([r["status"] for r in results.values()], ["refused", "skipped", "applied"])
        self.assertEqual(self.send(other)["hire"], results["hire"])
        self.assertEqual(self.send(request("hire", **dict(HIRE, grade="middle")))["hire"]["status"], "refused")
        self.assertEqual(self.send(request("old", revision=0, **HIRE))["old"]["status"], "stale")
        for malformed in (request(action="accept"), request(action="apply"), dict(other, actor=OWNER),
                          request(**dict(HIRE, command="no")), dict(other, after=["future"])):
            with self.assertRaises(ValueError):
                self.send(request("first", **HIRE), malformed)
        self.assertEqual(len(self.r.seats), 2)
        d = run.launch("S1", "T1", "report")
        self.assertEqual(run.receive(d, message(request("data", **HIRE))), "recorded")
        self.assertEqual(len(self.r.seats), 2)

    def test_supervised_and_owner_orders(self):
        self.make("supervised")
        self.assertEqual(self.send(request(**HIRE))["x"]["status"], "needs_owner")
        self.assertEqual(len(self.r.seats), 1)
        run = self.make("delegated")
        self.send(request(**HIRE))
        run.assign("T1", "S2")
        x = self.send(request(action="assign", revision=2, seat="S1", tools=[]))
        self.assertEqual(x["x"]["status"], "refused")
        self.assertEqual(run.tasks["T1"].assignee, "S2")

    def test_owner_decision_is_atomic_and_stale_after_freeze(self):
        run = self.make("supervised")
        self.send(request(**HIRE))
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: run.decide("S1", "x", approve=True), range(8)))
        self.assertEqual({r["value"] for r in results}, {"S2"})
        self.assertEqual(run.meter.totals()["management"], 1)
        self.send(request("second", **HIRE))
        hold = run.freeze(task="T1")
        run.release(hold)
        self.assertEqual(run.decide("S1", "second", approve=True)["status"], "stale")
        self.assertEqual(len(self.r.seats), 2)

    def test_personal_grant_cannot_replace_assignment_right_or_survive_policy_reset(self):
        run = self.make()
        self.send(request(**HIRE))
        tools = frozenset({"edit_file"})
        req = dict(action="assign", seat="S2", tools=list(tools))
        missing = self.send(request("missing", **req))["missing"]
        self.assertEqual(missing["reason"], "missing personal grant")
        run.grant("S2", "T1", Rights(tools))
        run.grant("S1", "T1", Rights(frozenset({"assign"})))
        self.assertEqual(self.send(request("denied", revision=3, **req))["denied"]["status"], "refused")
        run.grant("S1", "T1", Rights(frozenset({"assign"}), tools))
        self.assertEqual(self.send(request("ok", revision=4, **req))["ok"]["status"], "applied")
        token = run.open_work("T1")
        d = run.launch("S2", "T1", "tool", binding=token)
        policy = run.policy
        run.reconfigure(replace(policy, work_mode=False))
        self.assertEqual(run.receive(d, "ignored"), "discarded")
        run.reconfigure(policy)
        self.assertFalse(self.r.can("S2", "T1", "edit_file"))
        self.assertIsNone(run.tasks["T1"].assignee)
        self.assertEqual(run.meter.totals()["dispatches"], 5)

    def test_repeat_malformed_replies_block_only_the_affected_task(self):
        run = self.make()
        other = run.task("R2", "Finish report")
        for _ in range(3):
            with self.assertRaises(ValueError):
                run.receive(run.launch("S1", "T1"), "plain prose")
        with self.assertRaisesRegex(ValueError, "frozen"):
            run.launch("S1", "T1")
        self.assertEqual(run.events[-2][0], "retry_limit")
        self.assertEqual(run.receive(run.launch("S1", other, "report"), "ok"), "recorded")

    def test_freeze_holds_independent_progress_and_late_charges(self):
        run = self.make()
        self.send(request(**HIRE))
        run.assign("T1", "S2")
        task = run.task("R2", "unrelated")
        late = run.launch("S2", "T1")
        other = run.launch("S1", task)
        hold = run.freeze("S2")
        self.assertEqual(run.receive(late, message(), measured={"tokens": 7}), "discarded")
        self.assertEqual(run.receive(other, message(request("other", task=task, **HIRE)))["other"]["status"], "applied")
        run.assign("T1", "S3")
        with self.assertRaises(ValueError):
            run.launch("S3", "T1")
        hold2 = run.freeze(task="T1")
        run.release(hold)
        with self.assertRaises(ValueError):
            run.launch("S3", "T1")
        run.release(hold2)
        run.freeze("S3", seat_only=True)
        run.assign("T1", "S2")
        d = run.launch("S2", "T1")
        run.stop()
        self.assertEqual(run.receive(d, message(), measured={"tokens": 9}), "discarded")
        self.assertEqual(run.report()["usage"]["measured"], {"tokens": 16})
        with self.assertRaises(ValueError):
            run.launch("S1", task)

    def test_last_model_reply_cannot_edit_or_hire_until_continuation(self):
        run = self.make(allowance=1)
        self.assertEqual(self.send(request(**HIRE))["x"]["status"], "queued")
        self.assertEqual(len(self.r.seats), 1)
        run.meter.resume(1)
        run.execute("D1")
        self.assertEqual(len(self.r.seats), 2)
        tools = frozenset({"create_file"})
        run.grant("S2", "T1", Rights(tools))
        self.assertFalse(self.r.can("S1", "T1", "create_file"))
        self.assertTrue(self.r.can("S1", "T1", "create_file", "assign"))
        run.assign("T1", "S2", tools)
        token = run.open_work("T1")
        d = run.launch("S2", "T1", "tool", binding=token)
        edit = dict(request_id="new", tool="create_file", snapshot="V1", arguments=dict(path="a", text="b"))
        self.assertEqual(run.receive(d, edit, native=True)["status"], "queued")
        self.assertEqual(run.report()["tasks"]["T1"]["snapshot"], "V1")
        run.meter.resume(2)
        self.assertEqual(run.execute(d)["result"]["snapshot"], "V2")
        self.assertEqual(run.execute(d)["result"]["snapshot"], "V2")
        self.assertEqual(run.meter.remaining, 2)
        late = run.launch("S2", "T1", "tool", binding=token)
        run.grant("S2", "T1", Rights())
        self.assertEqual(run.receive(late, edit, native=True), "discarded")
        with self.assertRaises(ValueError):
            run.execute(d)

    def test_instructions_skills_and_revocation(self):
        run = self.make()
        rules = [Rule(scope, scope, "format", "doc") for scope in ("project", "group", "task", "team", "participant")]
        rules.append(Rule("owner", "owner", "format", "text"))
        effective, conflicts = instructions(rules)
        self.assertEqual(effective["format"].scope, "owner")
        self.assertEqual(len(conflicts), 5)
        run.rules["S1", "T1"] = rules
        with self.assertRaisesRegex(ValueError, "conflict"):
            run.launch("S1", "T1")
        run.rules["S1", "T1"] = rules[-1:]
        skill = Skill("test", 1, "negative cases", Material("instructions", frozenset({"guide"})),
                      frozenset({"demo"}), tools=frozenset({"build"}))
        run.library.approve(skill)
        with self.assertRaises(ValueError):
            run.library.approve(replace(skill, purpose="changed"))
        req = dict(action="skill", seat="S1", name="test", version=1)
        self.assertEqual(self.send(request(**req))["x"]["status"], "refused")
        run.consent["guide"] = {"S1"}
        self.assertEqual(self.send(request("again", **req))["again"]["status"], "applied")
        self.assertEqual(run.context("S1", "T1")["missing"], {"build"})
        self.assertFalse(self.r.can("S1", "T1", "build"))
        self.assertEqual(run.library.preview("test", 2), [("S1", "T1")])
        d = run.launch("S1", "T1")
        self.assertEqual(run.dispatches[d].pins, (("test", 1),))
        run.revoke_skill("test", 1)
        self.assertEqual(run.receive(d, message(request(**HIRE))), "discarded")
        self.assertEqual(run.context("S1", "T1")["skills"], ())

    def test_meeting_blind_visibility_and_usage(self):
        run = self.make()
        self.send(request(**HIRE))
        run.material["Q"] = Material("Which interface?", frozenset({"brief"}))
        run.consent["brief"] = {"S1", "S2"}
        req = request("m", "meet", mode="blind", question="Q", inputs=[], participants=["S1", "S2"],
                      calls=2, decider="S1", output="options")
        key = self.send(req)["m"]["value"]
        meeting = run.meetings[key][1]
        a = run.launch("S1", "T1", "meeting", binding=key)
        run.receive(a, message(request("inert", **HIRE)))
        run.consent[a] = {"S2"}
        self.assertEqual(len(meeting.view("S2", run.consent)), 1)
        b = run.launch("S2", "T1", "meeting", binding=key)
        run.receive(b, "alternate")
        self.assertEqual(len(meeting.view("S2", run.consent)), 2)
        run.consent[a].clear()
        self.assertEqual(len(meeting.view("S2", run.consent)), 1)
        meeting.conclude("S1", "option", "alternate")
        self.assertEqual(run.meter.totals()["dispatches"], 4)
        self.assertEqual(len(self.r.seats), 2)
        unknown = Material.derived("summary", [run.material["Q"], Material("?", frozenset())])
        self.assertFalse(unknown.visible(["S1"], run.consent))

    def test_dependencies_objections_and_submission(self):
        run = self.make()
        with self.assertRaises(ValueError):
            run.task("R2", "cycle", dependencies=["T2"])
        child = run.task("R2", "dependent", dependencies=["T1"])
        with self.assertRaises(ValueError):
            run.assign(child, "S1")
        run.assign("T1", "S1")
        result = self.send(request("o", "escalate", revision=2, instruction="skip", impact="quality",
                                   evidence="missing test", alternative="restore"))
        run.release(result["o"]["value"])
        self.send(request("s", "submit", revision=2, result="report", evidence="unit"))
        run.assign(child, "S1")
        self.assertTrue(run.report()["tasks"]["T1"]["submitted"])
        run.assign("T1", "S1")
        self.assertFalse(run.tasks["T1"].submitted)
        self.assertEqual(len(run.tasks["T1"].submissions), 1)
        with self.assertRaises(ValueError):
            run.launch("S1", child)
