"""Run-local roster and task-scoped grants. No participant can issue owner controls."""
from __future__ import annotations

from dataclasses import dataclass, field

from .team_policy import GRADES, MANAGE, OWNER, TOOLS, WRITE, Policy, number, require


@dataclass(frozen=True)
class Profile:
    name: str
    model: str
    effort: str = ""
    tools: frozenset[str] = frozenset()
    available: bool = True
    grades: tuple[str, ...] = GRADES


@dataclass(frozen=True)
class Rights:
    perform: frozenset[str] = frozenset()
    assign: frozenset[str] = frozenset()
    delegate: frozenset[str] = frozenset()

    def __post_init__(self):
        require(all(isinstance(x, frozenset) for x in (self.perform, self.assign, self.delegate)), "rights")
        require(self.perform | self.assign | self.delegate <= TOOLS | MANAGE, "operation")
        require(self.delegate <= self.assign, "cannot delegate beyond assignment authority")


@dataclass
class Seat:
    grade: str
    parent: str
    profile: Profile
    branch: str = "delivery"
    retired: bool = False
    deputies: set[str] = field(default_factory=set)


@dataclass
class ExceptionGrant:
    seat: str
    task: str
    tool: str
    path: str | None
    expires: int | None
    uses: int | None
    revoked: bool = False
    reservations: set[str] = field(default_factory=set)

    def valid(self, seat, task, tool, paths, now):
        return (not self.revoked and self.uses != 0 and
                (self.seat, self.task, self.tool) == (seat, task, tool) and
                (self.path is None or set(paths) == {self.path}) and
                (self.expires is None or now < self.expires))


class Roster:
    """The owner supplies a catalog of exact, eligible selections. No profile fallback."""
    def __init__(self, policy: Policy, profiles, architect: Profile):
        self.policy = policy
        self.catalog = {(p.name, p.model, p.effort): p for p in profiles}
        require(architect == self.resolve(architect.name, architect.model, architect.effort, "architect"),
                "architect selection")
        self.seats = {"S1": Seat("architect", OWNER, architect)}
        self.hires = 0
        self.grants: dict[tuple[str, str], tuple[str, Rights]] = {}
        self.exceptions: dict[str, ExceptionGrant] = {}

    def resolve(self, name, model, effort, grade):
        profile = self.catalog.get((name, model, effort))
        require(profile and profile.available and grade in profile.grades, "unavailable profile, model, effort or grade")
        return profile

    def live(self, seat):
        require(seat in self.seats and not self.seats[seat].retired, "inactive seat")
        return self.seats[seat]

    def ancestors(self, seat):
        result = []
        while seat != OWNER:
            seat = self.live(seat).parent
            result.append(seat)
        return tuple(result)

    def common_manager(self, seats):
        paths = [(s, *self.ancestors(s)) for s in seats]
        return next(key for key in paths[0] if all(key in path for path in paths))

    def oversees(self, seat, target):
        return seat in self.ancestors(target) and (seat == OWNER or self.live(seat).branch == "delivery")

    def add(self, actor, task, parent, grade, profile, *, branch="delivery"):
        require(branch in ("delivery", "auditor", "expert") and grade in GRADES[1:], "grade or branch")
        require(profile == self.resolve(profile.name, profile.model, profile.effort, grade), "profile")
        p = self.policy
        if branch != "delivery":
            require(actor == OWNER, "owner appointment")
            require(parent == OWNER if branch == "auditor" else self.live(parent).branch == "auditor", "audit line")
        else:
            manager = self.live(parent)
            require(manager.branch == "delivery" and GRADES.index(manager.grade) < GRADES.index(grade), "reporting line")
            require(actor == OWNER or (actor == parent and self.can(actor, task, "hire")), "hire denied")
            require(p.depth is None or len(self.ancestors(parent)) < p.depth, "depth")
        if p.seats is not None or p.reports is not None:
            live = [s for s in self.seats.values() if not s.retired]
            require(p.seats is None or len(live) < p.seats, "seat limit")
            require(p.reports is None or sum(s.parent == parent for s in live) < p.reports, "report limit")
        require(p.hires is None or self.hires < p.hires, "hire limit")
        key = f"S{len(self.seats) + 1}"
        self.seats[key] = Seat(grade, parent, profile, branch)
        self.hires += 1
        return key

    def root(self, task, *, assign=(), perform=()):
        """Initial owner grant for the Architect, independently for each task."""
        management = MANAGE if self.policy.staffing != "supervised" else MANAGE - {"assign", "hire", "appoint"}
        allowed = frozenset(assign)
        if self.policy.staffing == "hierarchy":
            allowed |= management
        delegate = allowed if self.policy.staffing == "hierarchy" else frozenset()
        self.grant(OWNER, "S1", task, Rights(management | frozenset(perform), allowed, delegate))

    def can(self, seat, task, operation, right="perform"):
        subject = self.live(seat)
        if operation in TOOLS and self.policy.tool_mode(operation) == "disabled":
            return False
        if operation in MANAGE:
            if subject.branch != "delivery" or (subject.grade != "architect" and task not in subject.deputies):
                return False
            if operation in {"hire", "appoint", "assign"} and self.policy.staffing == "supervised":
                return False
            if operation in {"hire", "appoint"} and subject.grade != "architect" and self.policy.staffing != "hierarchy":
                return False
        entry = self.grants.get((seat, task))
        if not entry:
            return False
        issuer, rights = entry
        if operation not in getattr(rights, right):
            return False
        if issuer == OWNER:
            return True
        return issuer == subject.parent and self.can(
            issuer, task, operation, "assign" if right == "perform" else "delegate")

    def grant(self, actor, seat, task, rights: Rights):
        target = self.live(seat)
        require(rights.perform & TOOLS <= target.profile.tools, "unsupported tool")
        require((rights.perform | rights.assign) & TOOLS <= self.policy.tools, "outside mandate")
        manager = bool(rights.assign or rights.perform & MANAGE)
        if manager:
            require(target.grade != "junior" and target.branch == "delivery", "ineligible manager")
            cap = self.policy.deputies
            if target.grade != "architect" and not target.deputies and cap is not None:
                require(sum(bool(s.deputies) for s in self.seats.values() if not s.retired) < cap, "deputy limit")
        if target.branch != "delivery":
            require(not rights.perform & WRITE and actor == OWNER, "audit rights")
        if actor != OWNER:
            require(actor == target.parent and self.can(actor, task, "appoint") and
                    self.policy.staffing == "hierarchy", "appointment denied")
            require(not rights.perform & TOOLS, "personal tool grant must come from owner")
            require(all(self.can(actor, task, op, "assign") for op in rights.perform) and
                    all(self.can(actor, task, op, "delegate") for op in rights.assign), "cannot expand rights")
            require((seat, task) not in self.grants, "existing grant requires owner review")
        self.revoke(seat, task)
        if manager and target.grade != "architect":
            target.deputies.add(task)
        self.grants[seat, task] = actor, rights

    def revoke(self, seat, task):
        """Remove derived grants permanently. Expanding policy must never resurrect them."""
        self.grants.pop((seat, task), None)
        self.live(seat).deputies.discard(task)
        for grant in self.exceptions.values():
            if (grant.seat, grant.task) == (seat, task):
                grant.revoked = True
        for (child, scope), (issuer, _) in list(self.grants.items()):
            if scope == task and issuer == seat:
                self.revoke(child, task)

    def allow_once(self, seat, task, tool, *, path=None, expires=None, uses=1):
        person = self.live(seat)
        require(tool in person.profile.tools and self.policy.tool_mode(tool) != "disabled", "tool unavailable")
        require(person.branch == "delivery" or tool not in WRITE, "audit writes denied")
        require(uses is None or number(uses), "uses")
        require(expires is None or number(expires), "expiry")
        key = f"G{len(self.exceptions) + 1}"
        self.exceptions[key] = ExceptionGrant(seat, task, tool, path, expires, uses)
        return key
