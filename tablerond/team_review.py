"""Candidate-bound Team review rounds. Calls are serialized by the owning run."""
from __future__ import annotations

from dataclasses import dataclass

from .team_policy import OWNER, Identity, Review, ineligible, require


@dataclass(frozen=True)
class Candidate:
    version: str
    categories: frozenset[str]
    criteria: frozenset[str]
    authors: tuple[Identity, ...]

    def __post_init__(self):
        require(self.version and self.categories and self.criteria and self.authors, "incomplete candidate")


@dataclass(frozen=True)
class Finding:
    version: str
    reporter: str
    criterion: str
    evidence: str
    critical: bool


class Round:
    def __init__(self, candidate: Candidate, review: Review, voters, arbitrator=None):
        self.candidate, self.review = candidate, review
        self.level = review.required(candidate.categories)
        self.voters = tuple(voters)
        self.arbitrator = arbitrator
        require(self.voters or not self.level, "missing voter")
        require(self.level != 4 or len(self.voters) >= 2, "panel too small")
        require((review.threshold or 0) <= len(self.voters), "threshold exceeds panel")
        require(not self.level or review.rule != "advisory", "advisory review cannot satisfy mandatory review")
        require((review.rule == "arbitration") == bool(arbitrator), "arbitrator")
        people = self.voters + ((arbitrator,) if arbitrator else ())
        for i, person in enumerate(people):
            reason = ineligible(review, self.level, candidate.authors, person, people[:i])
            require(not reason, reason)
        self.votes = {}
        self.adjudication = None

    def vote(self, seat, version, verdict, evidence):
        require(version == self.candidate.version, "stale version")
        require(any(r.seat == seat for r in self.voters) and seat not in self.votes, "voter")
        require(verdict in ("approve", "return", "unverified") and evidence.strip(), "verdict")
        self.votes[seat] = (verdict, evidence)

    def tally(self):
        if not self.voters:
            return "not_required"
        votes = [v for v, _ in self.votes.values()]
        if len(votes) != len(self.voters) or "unverified" in votes:
            return "pending"
        if self.adjudication:
            return self.adjudication[1]
        yes, n = votes.count("approve"), len(votes)
        rule = self.review.rule
        if rule == "advisory":
            return "owner"
        if rule == "arbitration" and 0 < yes < n:
            return "arbitrator"
        if rule == "majority" and 2 * yes == n:
            return "owner"
        needed = {"fixed": self.review.threshold, "unanimous": n}.get(rule, n // 2 + 1)
        return "approved" if yes >= needed else "returned"

    def decide(self, seat, version, decision, reason):
        require(version == self.candidate.version and reason.strip(), "version or rationale")
        state = self.tally()
        require((state == "owner" and seat == OWNER) or
                (state == "arbitrator" and seat == self.arbitrator.seat), "adjudicator")
        require(decision in ("approved", "returned"), "decision")
        self.adjudication = (seat, decision, reason)


class Delivery:
    """One delivery lineage. Switching version or panel never clears open risks."""
    def __init__(self):
        self.rounds = []
        self.findings = {}
        self.resolutions = {}
        self.checks = {}
        self.accepted = None

    @property
    def current(self):
        require(self.rounds and not self.accepted, "no open round")
        return self.rounds[-1]

    def start(self, actor, candidate, review, voters=(), arbitrator=None):
        require(actor == OWNER and not self.accepted, "owner appointment required")
        for old in self.rounds:
            if old.candidate.version == candidate.version:
                require(old.candidate == candidate, "changed candidate identity")
        self.rounds.append(Round(candidate, review, voters, arbitrator))

    def flag(self, seat, version, criterion, evidence, *, critical=True):
        candidate = self.current.candidate
        require(version == candidate.version and criterion in candidate.criteria and evidence.strip(), "finding")
        key = f"F{len(self.findings) + 1}"
        self.findings[key] = Finding(version, seat, criterion, evidence, critical)
        return key

    def resolve(self, seat, version, key, reason, *, waive=False):
        current = self.current
        require(version == current.candidate.version and key in self.findings and reason.strip(), "resolution")
        require((version, key) not in self.resolutions, "already resolved")
        if waive:
            require(seat == OWNER, "owner waiver required")
        else:
            require(any(v.seat == seat for v in current.voters), "independent recheck required")
        self.resolutions[version, key] = (seat, "waived" if waive else "rechecked", reason)

    def check(self, version, criterion, status, evidence):
        candidate = self.current.candidate
        require(version == candidate.version and criterion in candidate.criteria, "stale evidence")
        require(status in ("pass", "fail", "unverified") and evidence.strip(), "check")
        self.checks.setdefault((version, criterion), []).append((status, evidence))

    def status(self):
        current = self.rounds[-1]
        c = current.candidate
        missing = sorted(k for k in c.criteria if self.checks.get((c.version, k), [("", "")])[-1][0] != "pass")
        holds = [k for k, f in self.findings.items() if f.critical and (c.version, k) not in self.resolutions]
        review = current.tally()
        return dict(version=c.version, review=review, missing=missing, holds=holds,
                    waived=[k for (v, k), r in self.resolutions.items() if v == c.version and r[1] == "waived"],
                    ready=not missing and not holds and review in ("approved", "not_required"),
                    accepted=self.accepted)

    def accept(self, actor, version):
        require(actor == OWNER and version == self.current.candidate.version and self.status()["ready"],
                "acceptance blocked")
        self.accepted = version
