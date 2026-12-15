"""Offline Team simulation. Public control methods belong to the trusted owner harness only."""
from __future__ import annotations

from dataclasses import dataclass, field

from . import team_protocol as protocol
from .team_authority import Rights, Roster
from .team_context import Library, Material, Meeting
from .team_meter import Meter
from .team_policy import OWNER, Policy, number, require
from .team_session import WorkSession
from .team_tools import Copy, Scope


@dataclass
class Task:
    requirement: str
    objective: str
    manager: str
    dependencies: tuple
    scope: Scope
    assignee: str | None = None
    assigned_tools: frozenset = frozenset()
    revision: int = 1
    commissioner: str | None = None
    submissions: list = field(default_factory=list)
    submitted: bool = False


@dataclass
class Dispatch:
    seat: str
    task: str
    revision: int
    mode: str
    binding: str | None
    pins: tuple
    inputs: tuple
    invalid: bool = False
    received: bool = False
    proposals: tuple = ()


class Simulation:
    """One run, one lock. Model data enters only through receive()."""
    def __init__(self, policy: Policy, profiles, architect, *, meter=None, project="demo", retry_limit=3):
        require(number(retry_limit), "retry limit")
        self.retry_limit, self.failures = retry_limit, {}
        self.meter = meter or Meter()
        self.lock = self.meter.lock
        self.project, self.policy = project, policy
        self.roster = Roster(policy, profiles, architect)
        self.library = Library()
        self.tasks: dict[str, Task] = {}
        self.sessions: dict[str, WorkSession] = {}
        self.dispatches: dict[str, Dispatch] = {}
        self.receipts, self.holds, self.meetings = {}, {}, {}
        self.claims = {}
        self.pending = {}
        self.material, self.consent, self.rules = {}, {}, {}
        self.events, self.reports = [], []

    def task(self, requirement, objective, *, manager="S1", dependencies=(), scope=None, files=None, jobs=None):
        with self.lock:
            require(requirement and objective and all(k in self.tasks for k in dependencies), "task input")
            require(self.roster.live(manager).branch == "delivery", "delivery manager")
            key = f"T{len(self.tasks) + 1}"
            scope = scope or Scope(frozenset())
            require(scope.tools <= self.policy.tools, "task outside mandate")
            session = WorkSession(Copy(files or {}, jobs), self.policy, self.meter, self.roster)
            self.roster.root(key, assign=scope.tools)
            self.tasks[key] = Task(requirement, objective, manager, tuple(dependencies), scope)
            self.sessions[key] = session
            return key

    def _affected(self, seat, task):
        return any(seat in seats or task in tasks for _, seats, tasks in self.holds.values())

    def _invalidate(self, task, seat=None):
        for key, d in self.dispatches.items():
            if d.task == task and (not seat or d.seat == seat):
                d.invalid = True
                if not d.received:
                    self.meter.records[key].cancelled = True
                    if d.mode == "meeting":
                        self.meetings[d.binding][1].pending.discard(d.seat)
        for index, (origin, req) in list(self.pending.items()):
            if self.dispatches[origin].invalid:
                self.receipts[index] = req, dict(status="stale")
                del self.pending[index]
        session = self.sessions[task]
        if session.turn and (not seat or session.turn.actor == seat):
            session.close()

    def _revise(self, key):
        todo, seen = [key], set()
        while todo:
            current = todo.pop()
            if current in seen:
                continue
            seen.add(current)
            task = self.tasks[current]
            task.revision += 1
            task.submitted = False
            self._invalidate(current)
            todo.extend(k for k, t in self.tasks.items() if current in t.dependencies)

    def grant(self, seat, task, rights):
        with self.lock:
            require(task in self.tasks, "unknown task")
            self.roster.grant(OWNER, seat, task, rights)
            t = self.tasks[task]
            if t.commissioner and t.commissioner != OWNER and not self._authorized(t, task):
                t.assignee, t.assigned_tools, t.commissioner = None, frozenset(), None
            self._revise(task)

    def _authorized(self, t, task):
        manager = t.commissioner
        return manager == OWNER or (manager and self.roster.can(manager, task, "assign") and
                                    all(self.roster.can(manager, task, op, "assign") for op in t.assigned_tools))

    def reconfigure(self, policy: Policy):
        """A policy revision never creates new grants. Preserve evidence and metering."""
        with self.lock:
            require(self.meter.reason != "stopped", "stopped")
            previous = self.policy
            self.policy = self.roster.policy = policy
            for key, task in self.tasks.items():
                self.sessions[key].policy = policy
                self._invalidate(key)
                task.revision += 1
                for seat in self.roster.seats:
                    entry = self.roster.grants.get((seat, key))
                    if not entry:
                        continue
                    issuer, rights = entry
                    if previous.staffing != policy.staffing or issuer != OWNER or any(
                            previous.tool_mode(op) != policy.tool_mode(op) or op not in policy.tools
                            for op in (rights.perform | rights.assign) & previous.tools):
                        self.roster.revoke(seat, key)
                if task.commissioner != OWNER and not self._authorized(task, key):
                    task.assignee, task.assigned_tools, task.commissioner = None, frozenset(), None
            for grant in self.roster.exceptions.values():
                grant.revoked = True
            self.events.append(("policy", previous, policy))

    def revoke_skill(self, name, version):
        with self.lock:
            for seat, task in self.library.revoke((name, version)):
                self._invalidate(task, seat)

    def _assign(self, actor, task, seat, tools):
        t = self.tasks[task]
        require(self.roster.live(seat).branch == "delivery", "delivery assignee")
        require(tools <= t.scope.tools, "assignment scope")
        require(all(self.tasks[k].submitted for k in t.dependencies), "dependency pending")
        if actor != OWNER:
            require(t.commissioner != OWNER and self.roster.can(actor, task, "assign") and
                    (actor == seat or self.roster.oversees(actor, seat)) and
                    (not t.assignee or actor == t.assignee or self.roster.oversees(actor, t.assignee)),
                    "assignment denied")
            require(all(self.roster.can(actor, task, tool, "assign") for tool in tools), "assignment right")
            require(all(self.roster.can(seat, task, tool) for tool in tools), "missing personal grant")
        t.assignee, t.assigned_tools, t.commissioner = seat, tools, actor
        self._revise(task)

    def assign(self, task, seat, tools=()):
        with self.lock:
            self._assign(OWNER, task, seat, frozenset(tools))

    def freeze(self, seat=None, *, task=None, seat_only=False, subtree=False, actor=OWNER):
        with self.lock:
            require(seat or task, "empty hold")
            require(not task or task in self.tasks, "unknown task")
            seats, tasks = set(), {task} if task else set()
            if seat:
                self.roster.live(seat)
                seats.add(seat)
                if subtree:
                    seats.update(k for k, s in self.roster.seats.items() if not s.retired and self.roster.oversees(seat, k))
                if not seat_only:
                    tasks.update(k for k, t in self.tasks.items() if t.assignee in seats)
            if actor != OWNER:
                require(seats and all(self.roster.oversees(actor, k) for k in seats) and tasks and
                        all(self.roster.can(actor, k, "freeze") for k in tasks), "freeze denied")
            hold = f"H{len(self.events) + 1}"
            self.holds[hold] = actor, seats, tasks
            self.events.append(("freeze", actor, hold, sorted(seats), sorted(tasks)))
            for key in self.tasks:
                if key in tasks:
                    self._invalidate(key)
                else:
                    for member in seats:
                        self._invalidate(key, member)
            return hold

    def release(self, hold, *, actor=OWNER):
        with self.lock:
            require(hold in self.holds, "unknown hold")
            creator, seats, tasks = self.holds[hold]
            require(actor == OWNER or (actor == creator and all(self.roster.can(actor, k, "freeze") for k in tasks)
                                        and all(self.roster.oversees(actor, s) for s in seats)), "release denied")
            del self.holds[hold]
            self.events.append(("release", actor, hold))

    def context(self, seat, task, *, add=None):
        tools = {k for k in self.tasks[task].assigned_tools if self.roster.can(seat, task, k)}
        return self.library.context(seat, task, self.project, self.consent, self.rules.get((seat, task), ()),
                                    tools, add=add)

    def open_work(self, task, **options):
        with self.lock:
            t = self.tasks[task]
            require(t.assignee and not self._affected(t.assignee, task), "unassigned or frozen")
            require(self._authorized(t, task) and not t.submitted, "stale assignment")
            require(all(self.tasks[k].submitted for k in t.dependencies), "dependency pending")
            base = t.scope
            scope = Scope(t.assigned_tools, base.read, base.write, base.disclose, base.jobs)
            return self.sessions[task].open(t.assignee, task, t.revision, scope, **options)

    def launch(self, seat, task, mode="management", *, kind="api", binding=None, bounds=None):
        with self.lock:
            require(kind in ("api", "cli") and mode in ("management", "tool", "report", "meeting"), "turn type")
            person = self.roster.live(seat)
            t = self.tasks[task]
            require(not self._affected(seat, task) and all(self.tasks[k].submitted for k in t.dependencies),
                    "frozen or dependency pending")
            require(not any(d.seat == seat and not d.received for d in self.dispatches.values()), "seat busy")
            context = self.context(seat, task)
            require(not context["conflicts"], "instruction conflict")
            inputs = tuple(s.content for s in context["skills"])
            if mode == "report" and person.branch != "delivery":
                require(seat in self.consent.get(task, ()), "audit disclosure")
            elif mode == "tool":
                turn = self.sessions[task]._active(binding)
                require(seat == t.assignee == turn.actor and t.revision == turn.revision, "wrong assignment")
            elif mode == "meeting":
                require(binding in self.meetings and self.meetings[binding][0] == task, "meeting scope")
                meeting = self.meetings[binding][1]
                inputs += meeting.view(seat, self.consent)
                meeting.check(seat)
            else:
                require(person.branch == "delivery" and
                        (seat in (t.manager, t.assignee) or task in person.deputies), "task access")
            key = f"D{len(self.dispatches) + 1}"
            purpose = "review" if person.branch != "delivery" else "work"
            require(self.meter.begin(key, seat, task, kind, bounds=bounds, purpose=purpose,
                                     ancestors=self.roster.ancestors(seat)),
                    "duplicate dispatch")
            if mode == "meeting":
                meeting.admit(seat, self.consent)
            self.dispatches[key] = Dispatch(seat, task, t.revision, mode, binding, context["pins"], inputs)
            return key

    def receive(self, key, raw, *, native=False, measured=None, estimated=None, uncertain=False):
        with self.lock:
            d = self.dispatches[key]
            require(not d.received, "duplicate response")
            valid = self.meter.finish(key, measured=measured, estimated=estimated, uncertain=uncertain)
            d.received = True
            if not valid or d.invalid or self.meter.reason == "stopped":
                if d.mode == "meeting":
                    self.meetings[d.binding][1].pending.discard(d.seat)
                d.invalid = True
                return "discarded"
            try:
                result = self._parse(key, d, raw, native)
            except ValueError as exc:
                d.invalid = True
                if d.mode == "meeting":
                    self.meetings[d.binding][1].pending.discard(d.seat)
                signal = d.task, d.mode, str(exc)
                failures = self.failures.setdefault(signal, [])
                failures.append(key)
                if len(failures) >= self.retry_limit:
                    self.events.append(("retry_limit", signal, tuple(failures)))
                    self.freeze(task=d.task)
                raise
            for signal in list(self.failures):
                if signal[:2] == (d.task, d.mode):
                    del self.failures[signal]
            return result

    def _parse(self, key, d, raw, native):
        if d.mode == "tool":
            d.proposals = (protocol.tool(raw, native=native),)
            return self.execute(key)
        require(not native and type(raw) is str and len(raw.encode()) <= protocol.MAX_BYTES, "invalid response")
        if d.mode == "meeting":
            answer = Material.derived(raw, (*d.inputs, Material(raw, frozenset({key}))))
            self.meetings[d.binding][1].submit(d.seat, answer)
            return "recorded"
        if d.mode == "report":
            self.reports.append((key, raw))
            return "recorded"
        report, requests = protocol.management(raw)
        self.reports.append((key, report))
        d.proposals = tuple(requests)
        return self.execute(key)

    def execute(self, key):
        """Reconsider a saved proposal after owner continuation. Never replay a model call."""
        with self.lock:
            d = self.dispatches[key]
            require(d.received and d.mode in ("management", "tool") and not d.invalid and
                    not self._affected(d.seat, d.task) and self.meter.reason != "stopped", "revoked turn")
            if d.mode == "tool":
                require(d.proposals, "no tool proposal")
                rid, name, snapshot, args = d.proposals[0]
                claim = ("tool", d.task, d.binding, d.proposals[0])
                require(self.claims.setdefault((d.seat, rid), claim) == claim, "request id reused")
                return self.sessions[d.task].request(d.binding, dict(request_id=rid, tool=name,
                                                                     snapshot=snapshot, arguments=args), native=True)
            outcomes = {}
            for req in d.proposals:
                index = d.seat, req.key
                claim = ("management", d.task, req)
                if self.claims.setdefault(index, claim) != claim:
                    outcomes[req.key] = dict(status="refused", reason="id reused")
                    continue
                if index in self.receipts:
                    outcomes[req.key] = self.receipts[index][1].copy()
                    continue
                if any(outcomes[k]["status"] != "applied" for k in req.after):
                    outcomes[req.key] = dict(status="skipped")
                    continue
                if d.invalid or req.task != d.task or self.tasks[d.task].revision != req.revision or d.revision != req.revision:
                    result = dict(status="stale")
                elif self.meter.refresh():
                    outcomes[req.key] = dict(status="queued", reason=self.meter.reason)
                    continue
                elif self.policy.staffing == "supervised" and req.action in ("hire", "appoint", "assign"):
                    self.pending[index] = key, req
                    result = dict(status="needs_owner")
                else:
                    charge = f"action:{d.seat}:{req.key}"
                    try:
                        require(self.meter.begin(charge, d.seat, d.task, "management",
                                                 ancestors=self.roster.ancestors(d.seat)), "duplicate")
                        try:
                            value = self._apply(d.seat, req)
                            result = dict(status="applied", value=value, revision=self.tasks[d.task].revision)
                        finally:
                            self.meter.finish(charge)
                    except (ValueError, KeyError) as exc:
                        result = dict(status="refused", reason=str(exc) if isinstance(exc, ValueError) else "unknown reference")
                self.receipts[index] = req, result.copy()
                self.events.append((d.seat, req.key, req.action, req.task, req.revision, result["status"]))
                outcomes[req.key] = result
            return outcomes

    def decide(self, seat, request_id, *, approve):
        """Trusted explicit owner decision on a specific supervised proposal."""
        with self.lock:
            index = seat, request_id
            require(type(approve) is bool and index in self.receipts, "unknown decision")
            if index not in self.pending:
                return self.receipts[index][1].copy()
            origin, req = self.pending[index]
            require(not self.meter.refresh(), "admission closed")
            if self.dispatches[origin].invalid or self.tasks[req.task].revision != req.revision:
                result = dict(status="stale")
            elif not approve:
                result = dict(status="refused", reason="owner declined")
            else:
                charge = f"decision:{seat}:{request_id}"
                require(self.meter.begin(charge, OWNER, req.task, "management"), "duplicate decision")
                try:
                    value = self._apply(seat, req, approved=True)
                    result = dict(status="applied", value=value, revision=self.tasks[req.task].revision)
                except (ValueError, KeyError) as exc:
                    result = dict(status="refused", reason=str(exc) if isinstance(exc, ValueError) else "unknown reference")
                finally:
                    self.meter.finish(charge)
            self.pending.pop(index, None)
            self.receipts[index] = req, result.copy()
            self.events.append((OWNER, request_id, req.action, req.task, req.revision, result["status"]))
            return result

    def _apply(self, seat, req, *, approved=False):
        action, task, args = req.action, req.task, req.arguments
        t = self.tasks[task]
        r = self.roster
        if action == "hire":
            profile = r.resolve(args["profile"], args["model"], args.get("effort", ""), args["grade"])
            return r.add(OWNER if approved else seat, task, seat, args["grade"], profile)
        if action == "appoint":
            rights = Rights(*(frozenset(args[k]) for k in ("perform", "assign", "delegate")))
            if approved:
                require(r.oversees(seat, args["seat"]) and not rights.perform & self.policy.tools,
                        "appointment scope")
            r.grant(OWNER if approved else seat, args["seat"], task, rights)
            return args["seat"]
        if action == "assign":
            self._assign(OWNER if approved else seat, task, args["seat"], frozenset(args["tools"]))
            return args["seat"]
        if action == "freeze":
            require(r.can(seat, task, "freeze"), "freeze denied")
            require(t.assignee == args["seat"], "freeze scope")
            return self.freeze(args["seat"], actor=seat)
        if action == "resume":
            require(task in self.holds[args["hold"]][2], "release scope")
            self.release(args["hold"], actor=seat)
            return args["hold"]
        if action == "skill":
            target = args["seat"]
            require(r.can(seat, task, "skill") and (seat == target or r.oversees(seat, target)), "skill scope")
            self.context(target, task, add=(args["name"], args["version"]))
            self._invalidate(task, target)
            return args["version"]
        if action == "meet":
            people = args["participants"]
            require(r.can(seat, task, "meet") and all(p == seat or r.oversees(seat, p) for p in people),
                    "meeting scope")
            meeting = Meeting(args["mode"], self.material[args["question"]], people,
                              [self.material[k] for k in args["inputs"]], args["calls"], args["decider"],
                              args["output"], self.consent)
            key = f"M{len(self.meetings) + 1}"
            self.meetings[key] = task, meeting
            return key
        require(seat == t.assignee, "assignee required")
        if action == "submit":
            require(not t.submitted, "already submitted")
            t.submissions.append((seat, t.revision, self.sessions[task].copy.current, args["result"], args["evidence"]))
            t.submitted = True
            self.sessions[task].close()
            return len(t.submissions)
        if action == "escalate":
            self.events.append(("objection", seat, task, dict(args)))
            return self.freeze(task=task)
        raise ValueError("unsupported management action")

    def stop(self):
        with self.lock:
            self.meter.stop()
            for task in self.tasks:
                self._invalidate(task)

    def report(self):
        with self.lock:
            tasks = {k: dict(requirement=t.requirement, revision=t.revision, assignee=t.assignee,
                             submitted=t.submitted, snapshot=self.sessions[k].copy.current)
                     for k, t in self.tasks.items()}
            return dict(simulation=True, usage=self.meter.report(), seats=len(self.roster.seats),
                        holds=sorted(self.holds), tasks=tasks, pending=sorted(self.pending))
