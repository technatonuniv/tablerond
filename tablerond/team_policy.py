"""Pure Team mandate decisions. No adapter, process or filesystem access."""
from __future__ import annotations

from dataclasses import dataclass, field
from itertools import combinations

READ = frozenset({"list_files", "read_file", "search_code", "get_diff"})
WRITE = frozenset({"create_file", "edit_file", "apply_patch", "rename_file", "delete_file", "restore"})
JOBS = frozenset({"run_tests", "build"})
TOOLS = READ | WRITE | JOBS
GRADES = ("architect", "senior", "middle", "junior")
PRESETS = ("supervised", "delegated", "hierarchy")
JOB_MODES = ("disabled", "ask", "automatic")
MANAGE = frozenset({"assign", "hire", "appoint", "skill", "meet", "freeze"})
OWNER = "owner"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def number(value, minimum=1):
    return type(value) is int and value >= minimum


@dataclass(frozen=True)
class Review:
    scope: str = "optional"
    level: int = 0
    categories: frozenset[str] = frozenset()
    rule: str = "majority"
    threshold: int | None = None
    organizational: bool = False
    blind: bool = False
    different_model: bool = False
    different_provider: bool = False
    distinct_models: bool = False
    distinct_providers: bool = False

    def __post_init__(self):
        require(all(type(x) is bool for x in (self.organizational, self.blind, self.different_model,
                    self.different_provider, self.distinct_models, self.distinct_providers)), "independence")
        require(self.scope in ("optional", "selected", "all"), "review scope")
        require(number(self.level, 0) and self.level <= 4 and
                (self.level == 0) == (self.scope == "optional"), "review level")
        require(isinstance(self.categories, frozenset) and bool(self.categories) == (self.scope == "selected")
                and all(isinstance(x, str) and x.strip() for x in self.categories), "review categories")
        require(self.rule in ("majority", "unanimous", "fixed", "advisory", "arbitration"), "voting rule")
        require(number(self.threshold) if self.rule == "fixed" else self.threshold is None, "threshold")

    def required(self, categories):
        if self.scope == "selected" and categories and self.categories.isdisjoint(categories):
            return 0
        return self.level  # Unknown categories cannot demonstrate exemption.


@dataclass(frozen=True)
class Policy:
    staffing: str = "supervised"
    edits: str = "ask"
    tests: str = "disabled"
    builds: str = "disabled"
    review: Review = field(default_factory=Review)
    work_mode: bool = False
    tools: frozenset[str] = frozenset()
    seats: int | None = None
    depth: int | None = None
    reports: int | None = None
    deputies: int | None = None
    hires: int | None = None

    def __post_init__(self):
        require(self.staffing in PRESETS and self.edits in ("ask", "repeat"), "autonomy")
        require(self.tests in JOB_MODES and self.builds in JOB_MODES, "job policy")
        require(type(self.work_mode) is bool and isinstance(self.review, Review), "policy")
        require(isinstance(self.tools, frozenset) and self.tools <= TOOLS, "unknown tool")
        for cap in (self.seats, self.depth, self.reports, self.deputies):
            require(cap is None or number(cap), "capacity")
        require(self.hires is None or number(self.hires, 0), "hire cap")

    def tool_mode(self, tool):
        if tool not in self.tools:
            return "disabled"
        if tool in WRITE:
            return self.edits if self.work_mode else "disabled"
        if tool in JOBS:
            return self.tests if tool == "run_tests" else self.builds
        return "automatic"


@dataclass(frozen=True)
class Identity:
    """Only verified model/provider values belong here. None means unknown."""
    seat: str
    group: str = ""
    ancestors: tuple[str, ...] = ()
    role: str = "delivery"
    model: str | None = None
    provider: str | None = None
    access: bool = True
    fresh: bool = True


def ineligible(policy: Review, level: int, authors: tuple[Identity, ...],
               reviewer: Identity, others=()) -> str:
    if not authors or any(a.seat == reviewer.seat for a in (*authors, *others)):
        return "identity"
    if not reviewer.access:
        return "disclosure"
    if reviewer.role not in ("delivery", "auditor", "owner") or (level >= 3 and reviewer.role != "auditor"):
        return "auditor"
    if (reviewer.role == "owner") != (reviewer.seat == OWNER):
        return "identity"
    if level >= 2 and reviewer.role != "auditor" and (
            reviewer.seat == OWNER or not reviewer.group or
            any(not a.group or a.group == reviewer.group for a in authors)):
        return "outside_group"
    if policy.organizational and any(a.seat in reviewer.ancestors for a in authors):
        return "reporting_line"
    if policy.blind and not reviewer.fresh:
        return "blind_context"
    for key in ("model", "provider"):
        compare = []
        if getattr(policy, "different_" + key):
            compare.extend(authors)
        if getattr(policy, "distinct_" + key + "s"):
            compare.extend(others)
        value = getattr(reviewer, key)
        if (compare or getattr(policy, "distinct_" + key + "s")) and (
                not value or any(not getattr(x, key) or getattr(x, key) == value for x in compare)):
            return key
    return ""


def preflight(policy: Policy, categories, authors, reviewers=(), *, required_tools=(),
              enforced=(), isolated=False, jobs=(), occupied=(), arbitrator=None):
    """Assess one proposed assignment against verified capabilities, without any paid probe."""
    blocked, prompts = [], []
    seats = set(occupied) | {a.seat for a in authors}
    seats.discard(OWNER)
    if not authors:
        blocked.append("missing_author")
    if policy.seats is not None and len(seats) > policy.seats:
        blocked.append("seat_limit")
    for tool in dict.fromkeys(required_tools):
        mode = policy.tool_mode(tool)
        if mode == "disabled":
            blocked.append("disabled:" + tool)
        elif tool not in enforced:
            blocked.append("unverified:" + tool)
        elif tool in WRITE | JOBS and not isolated:
            blocked.append("isolation:" + tool)
        elif tool in JOBS and tool not in jobs:
            blocked.append("missing_profile:" + tool)
        elif mode == "ask":
            prompts.append(tool if tool in JOBS else "write_turn")

    review = policy.review
    level = review.required(categories)
    panel = ()
    if level:
        size = max(2 if level == 4 else 1, review.threshold or 1)
        if review.rule == "advisory":
            blocked.append("advisory_review")
        if review.rule == "arbitration" and arbitrator is None:
            blocked.append("missing_arbitrator")
        eligible = [r for r in reviewers if not ineligible(review, level, authors, r)]
        for group in combinations(eligible, size) if size <= len(eligible) else ():
            people = group + ((arbitrator,) if review.rule == "arbitration" and arbitrator else ())
            if any(ineligible(review, level, authors, r, people[:i]) for i, r in enumerate(people)):
                continue
            if policy.seats is not None and len(seats | {r.seat for r in people if r.seat != OWNER}) > policy.seats:
                continue
            panel = tuple(r.seat for r in group)
            break
        if not panel:
            blocked.append("independent_review")
        if OWNER in panel:
            prompts.append("owner_review")
    return {"level": level, "panel": panel, "blocked": tuple(blocked),
            "prompts": tuple(dict.fromkeys(prompts))}
