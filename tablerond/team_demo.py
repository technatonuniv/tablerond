"""Deterministic Team walkthrough for --demo. Rebuild only synthetic state on each request."""
from __future__ import annotations

from .team_authority import Profile, Rights
from .team_meter import Meter
from .team_policy import OWNER, Identity, Policy, Review, number, preflight, require
from .team_protocol import encode, fields
from .team_review import Candidate, Delivery
from .team_run import Simulation
from .team_tools import Scope

TOOLS = frozenset({"read_file", "edit_file", "get_diff", "run_tests", "build"})
PROFILE = Profile("demo", "stand-in", tools=TOOLS)
PATH = "src/settings.txt"


class Walkthrough:
    def __init__(self, data):
        fields(data, "scenario staffing edits tests builds review level seats allowance decisions", "panel")
        require(data["scenario"] in ("report", "code"), "scenario")
        self.code = data["scenario"] == "code"
        self.allowance = data["allowance"]
        require(number(self.allowance) and self.allowance <= 1000000, "dispatch allowance")
        categories = frozenset({"code"}) if data["review"] == "selected" else frozenset()
        review = Review(data["review"], data["level"], categories)
        self.policy = Policy(data["staffing"], data["edits"], data["tests"], data["builds"],
                             review, self.code, TOOLS if self.code else frozenset(), seats=data["seats"])
        self.run = Simulation(self.policy, [PROFILE], PROFILE, meter=Meter(self.allowance))
        self.steps = []
        self.delivery = Delivery()
        self.diff = ""
        self.category = frozenset({data["scenario"]})
        self.author = Identity("S2" if self.code else "S1", "delivery")
        self.level = review.required(self.category)
        self.panel = data.get("panel", "majority")
        require(self.panel in ("majority", "tie", "critical"), "panel scenario")
        self.jobs = [op for op in ("run_tests", "build") if self.code and self.policy.tool_mode(op) != "disabled"]

    def preview(self):
        first = 3 if self.code else 2
        if self.level == 1:
            reviewers = [Identity(OWNER, role="owner")]
        else:
            count = (2 if self.panel == "tie" else 3) if self.level == 4 else 1
            reviewers = [Identity(f"S{first + i}", "audit", role="auditor") for i in range(count)]
        needed = ["read_file", "edit_file", "get_diff", *self.jobs] if self.code else []
        check = preflight(self.policy, self.category, (self.author,), reviewers, required_tools=needed,
                          enforced=TOOLS, isolated=True, jobs=self.jobs, occupied=["S1"])
        # Count every member of the selected panel, even if a smaller one would be feasible.
        voters = reviewers if self.level else []
        seats = 1 + int(self.code) + sum(person.seat != OWNER for person in voters)
        blocked = bool(check["blocked"]) or self.policy.seats is not None and seats > self.policy.seats
        prompts = ["staff"] if self.code and self.policy.staffing == "supervised" else []
        prompts.extend(check["prompts"])
        if self.level >= 2:
            prompts.append("appoint")
        if self.level == 4 and self.panel != "majority":
            prompts.append("tie" if self.panel == "tie" else "waive")
        return voters, dict(blocked=blocked, seats=seats, level=self.level, prompts=[*prompts, "accept"])

    def continue_if_needed(self):
        if self.run.meter.refresh():
            yield "continue"
            self.run.meter.resume(self.allowance)

    def send(self, seat, mode, response, *, token=None, native=False, task="T1"):
        yield from self.continue_if_needed()
        dispatch = self.run.launch(seat, task, mode, binding=token)
        outcome = self.run.receive(dispatch, response if native or mode == "report" else encode(response), native=native)
        if mode != "report" and self.run.meter.reason:
            yield from self.continue_if_needed()
            outcome = self.run.execute(dispatch)
        return outcome

    def manage(self, action, actor, **arguments):
        req = dict(request_id=action, action=action, expected_revision=self.run.tasks["T1"].revision,
                   task="T1", arguments=arguments)
        outcome = yield from self.send(actor, "management", dict(report=action, requests=[req]))
        return outcome[action]

    def work(self):
        run = self.run
        scope = Scope(TOOLS, ("src",), ("src",), ("src",), frozenset({"unit", "local"}))
        task = run.task("R1", "Use a five-minute timeout", scope=scope, files={PATH: "timeout = 30\n"},
                        jobs={("run_tests", "unit", "V2"): "pass", ("build", "local", "V2"): "pass"})
        hire = yield from self.manage("hire", "S1", grade="senior", profile="demo", model="stand-in",
                                     purpose="Change timeout", staffing_reason="Separate author and coordinator",
                                     expected_benefit="Independent change", selection_reason="Verified sample tools")
        if hire["status"] == "needs_owner":
            yield "staff"
            require(run.decide("S1", "hire", approve=True)["status"] == "applied", "unexpected hire decision")
        else:
            require(hire["status"] == "applied", "unexpected hire outcome")
        self.steps.append("staffed")
        tools = frozenset({"read_file", "edit_file", "get_diff", *self.jobs})
        run.grant("S2", task, Rights(tools))
        if self.policy.staffing == "supervised":
            run.assign(task, "S2", tools)
        else:
            result = yield from self.manage("assign", "S1", seat="S2", tools=sorted(tools))
            require(result["status"] == "applied", "unexpected assignment outcome")
        ask = self.policy.edits == "ask"
        if ask:
            yield "write_turn"
        token = run.open_work(task, confirmed=ask)
        session = run.sessions[task]

        def exchange(name, **args):
            payload = dict(request_id=name, tool=name, snapshot=session.copy.current, arguments=args)
            outcome = yield from self.send("S2", "tool", payload, token=token, native=name == "edit_file")
            if outcome["status"] == "needs_owner":
                yield name
                session.approve_job(token, name, session.copy.current, name, args["profile"])
                outcome = session.request(token, payload, native=True)
            require(outcome["status"] == "applied", "unexpected tool outcome")
            self.steps.append(name)
            return outcome["result"]

        read = yield from exchange("read_file", path=PATH)
        yield from exchange("edit_file", path=PATH, version=read["version"], match="30", text="300")
        comparison = yield from exchange("get_diff", base="V1")
        self.diff = comparison["content"]
        require(not comparison["omitted"] and session.copy.snapshots["V2"][PATH] == "timeout = 300\n",
                "incomplete comparison")
        for job in self.jobs:
            result = yield from exchange(job, profile="unit" if job == "run_tests" else "local")
            require(result["status"] == "pass", "job failure")

    def scenario(self, voters):
        if self.code:
            yield from self.work()
        else:
            self.run.task("R1", "Report the timeout in minutes")
            self.run.assign("T1", "S1")
        answer = "timeout = 300" if self.code else "300 s = 5 min"
        submission = yield from self.manage("submit", self.author.seat, result=answer, evidence="300 / 60 = 5")
        require(submission["status"] == "applied", "unexpected submission outcome")
        self.steps.append("submit")
        version = "V2" if self.code else "report-1"
        candidate = Candidate(version, self.category, frozenset({"R1", *self.jobs}), (self.author,))
        if any(v.seat != OWNER for v in voters):
            yield "appoint"
            for person in voters:
                seat = self.run.roster.add(OWNER, "T1", OWNER, "senior", PROFILE, branch="auditor")
                require(seat == person.seat, "unexpected auditor")
                self.run.consent.setdefault("T1", set()).add(seat)
        self.delivery.start(OWNER, candidate, self.policy.review, voters)
        for criterion in candidate.criteria:
            self.delivery.check(version, criterion, "pass", "sample comparison" if criterion == "R1" else criterion)
        for i, person in enumerate(voters):
            vote = "return" if i and i == len(voters) - 1 else "approve"
            if person.seat == OWNER:
                yield "owner_review"
            else:
                yield from self.send(person.seat, "report", vote)
            self.delivery.current.vote(person.seat, version, vote, "sample review")
            self.steps.append(vote)
        if self.delivery.current.tally() == "owner":
            yield "tie"
            self.delivery.current.decide(OWNER, version, "approved", "sample tie decision")
            self.steps.append("tie")
        if self.level == 4 and self.panel == "critical":
            finding = self.delivery.flag(voters[-1].seat, version, "R1", "production units unverified")
            yield "waive"
            self.delivery.resolve(OWNER, version, finding, "sample only, no production transfer", waive=True)
            self.steps.append("waived")
        require(self.delivery.status()["ready"], "delivery not ready")
        yield "accept"
        self.delivery.accept(OWNER, version)
        self.steps.append("accepted")

    def play(self, decisions):
        voters, preview = self.preview()
        scenario = self.scenario(voters)
        pending = "blocked" if preview["blocked"] else "start"
        for decision in decisions:
            require(pending not in ("blocked", "done") and decision == pending, "stale demo decision")
            pending = next(scenario, "done")
        report = self.run.report()
        report.update(preview=preview, next=pending, steps=self.steps, diff=self.diff,
                      delivery=self.delivery.status() if self.delivery.rounds else None)
        return report


def simulate(data):
    require(type(data) is dict and type(data.get("decisions")) is list and len(data["decisions"]) <= 32,
            "demo decisions")
    return Walkthrough(data).play(data["decisions"])
