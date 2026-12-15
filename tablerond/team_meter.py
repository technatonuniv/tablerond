"""Atomic admission and accounting for simulated operations within one Team run."""
from __future__ import annotations

import threading
import time
from collections import Counter
from dataclasses import dataclass, field

from .config import CFG, DEFAULTS
from .team_policy import number, require

USAGE = {"invocations", "tokens", "micro_usd"}
COUNTS = {"dispatches", "api", "cli", "tools", "management", "jobs"}
DISPATCH = {"api", "cli"}


@dataclass
class Operation:
    seat: str
    task: str
    kind: str
    purpose: str
    bounds: dict
    scopes: tuple
    state: str = "active"
    cancelled: bool = False
    measured: dict = field(default_factory=dict)
    estimated: dict = field(default_factory=dict)

    def usage(self):
        counts = Counter({self.kind: 1})
        if self.kind in DISPATCH:
            counts["dispatches"] = 1
        if self.kind == "jobs":
            counts["tools"] = 1
        counts.update(self.measured)
        if self.state != "settled":
            for key, bound in self.bounds.items():
                counts[key] = max(counts[key], bound)
        return counts


_DEFAULT = object()


class Meter:
    """No waiting under the lock. Reservations survive cancellation until reconciled."""
    def __init__(self, allowance=_DEFAULT, *, concurrent=None, caps=None, reserves=None, subtrees=None,
                 deadline=None, duration=None, milestone=None, clock=time.monotonic, wall=time.time):
        if allowance is _DEFAULT:
            allowance = CFG.get("max_run", DEFAULTS["max_run"])
        for limit in (allowance, concurrent, duration, deadline):
            require(limit is None or number(limit), "invalid limit")
        self.lock = threading.RLock()
        self.caps = dict(caps or {})
        self.reserves = {k: dict(v) for k, v in (reserves or {}).items()}
        self.subtrees = {k: dict(v) for k, v in (subtrees or {}).items()}
        for limits in (self.caps, *self.reserves.values(), *self.subtrees.values()):
            require(limits.keys() <= USAGE | COUNTS and all(number(v) for v in limits.values()), "invalid cap")
        protected = sum(map(Counter, self.reserves.values()), Counter())
        require(all(k in self.caps and v <= self.caps[k] for k, v in protected.items()), "invalid reserve")
        self.concurrent = concurrent
        self.remaining = allowance
        self.deadline, self.duration, self.milestone = deadline, duration, milestone
        self.clock, self.wall = clock, wall
        self.started, self.elapsed = clock(), 0
        self.reason = ""
        self.records: dict[str, Operation] = {}

    def active_time(self):
        return self.elapsed + (self.clock() - self.started if self.started is not None else 0)

    def pause(self, reason="paused"):
        with self.lock:
            if not self.reason:
                self.reason = reason
            if not any(op.state == "active" for op in self.records.values()):
                self.elapsed, self.started = self.active_time(), None

    def stop(self):
        with self.lock:
            self.pause()
            self.reason = "stopped"
            for op in self.records.values():
                if op.state == "active":
                    op.cancelled = True

    def reached(self, name):
        with self.lock:
            if self.milestone and name == self.milestone:
                self.pause("milestone")

    def refresh(self):
        with self.lock:
            if self.deadline is not None and self.wall() >= self.deadline:
                self.pause("deadline")
            if self.duration is not None and self.active_time() >= self.duration:
                self.pause("duration")
            if self.remaining == 0:
                self.pause("allowance")
            if self.caps:
                totals = self.totals()
                if any(totals[k] >= n for k, n in self.caps.items()):
                    self.pause("capacity")
            if self.reason and not any(op.state == "active" for op in self.records.values()):
                self.elapsed, self.started = self.active_time(), None
            return self.reason

    def resume(self, allowance=_DEFAULT):
        """Only explicit owner continuation can replace the unattended counter."""
        with self.lock:
            require(self.reason and self.reason != "stopped", "not resumable")
            require(not any(op.state == "active" for op in self.records.values()), "still draining")
            previous = self.remaining
            if allowance is not _DEFAULT:
                require(allowance is None or number(allowance), "invalid allowance")
                self.remaining = allowance
            self.reason, self.started = "", self.clock()
            reason = self.refresh()
            if reason:
                self.remaining = previous
                raise ValueError(reason)

    def totals(self, *, purpose=None, subtree=None):
        with self.lock:
            totals = Counter()
            for op in self.records.values():
                if purpose is not None and op.purpose != purpose:
                    continue
                if subtree is None or subtree in op.scopes:
                    totals.update(op.usage())
            return totals

    def begin(self, key, seat, task, kind, *, purpose="work", bounds=None, ancestors=()):
        """Return False on exact duplicate. Only a new True result authorizes a start."""
        with self.lock:
            require(kind in COUNTS - {"dispatches"}, "operation kind")
            bounds = dict(bounds or {})
            require(bounds.keys() <= USAGE and all(number(v, 0) for v in bounds.values()), "invalid bounds")
            op = Operation(seat, task, kind, purpose, bounds, (seat, *ancestors))
            old = self.records.get(key)
            if old:
                require((old.seat, old.task, old.kind, old.purpose, old.bounds, old.scopes) ==
                        (seat, task, kind, purpose, bounds, op.scopes), "request id reused")
                return False
            reason = self.refresh()
            require(not reason, reason)
            if kind in DISPATCH:
                require(all(bounds.get(k, 1) > 0 for k in ("invocations", "tokens")), "invalid dispatch bound")
                active = sum(o.state == "active" and o.kind in DISPATCH for o in self.records.values())
                require(self.concurrent is None or active < self.concurrent, "busy")
            for scope in (None, *op.scopes):
                caps = self.caps if scope is None else self.subtrees.get(scope, {})
                if not caps:
                    continue
                if kind in DISPATCH:
                    require((caps.keys() & USAGE) <= bounds.keys(), "unenforceable bound")
                used = self.totals(subtree=scope)
                protected = Counter()
                if scope is None:
                    for category, reserve in self.reserves.items():
                        if category != purpose:
                            protected.update(Counter(reserve) - self.totals(purpose=category))
                for metric, ceiling in caps.items():
                    require(used[metric] + op.usage()[metric] + protected[metric] <= ceiling,
                            "protected or exhausted:" + metric)
            self.records[key] = op
            if kind in DISPATCH and self.remaining is not None:
                self.remaining -= 1
            self.refresh()
            return True

    def finish(self, key, *, measured=None, estimated=None, uncertain=False):
        with self.lock:
            op = self.records[key]
            measured, estimated = dict(measured or {}), dict(estimated or {})
            require(not measured.keys() & estimated.keys(), "ambiguous measurement")
            for data in (measured, estimated):
                require(data.keys() <= USAGE and all(number(v, 0) for v in data.values()), "invalid usage")
            uncertain = uncertain or not op.bounds.keys() <= measured.keys()
            if op.state == "settled":
                require((measured, estimated, uncertain) == (op.measured, op.estimated, False), "already settled")
                return False
            require(all(measured.get(k) == v for k, v in op.measured.items()), "changed measurement")
            op.measured, op.estimated = measured, estimated
            op.state = "uncertain" if uncertain else "settled"
            if any(measured.get(k, 0) > v for k, v in op.bounds.items()):
                op.cancelled = True
                self.pause("bound exceeded")
            self.refresh()
            return not op.cancelled and not uncertain

    def report(self):
        with self.lock:
            measured, estimates, unknown = Counter(), Counter(), Counter()
            for op in self.records.values():
                measured.update(op.measured)
                estimates.update(op.estimated)
                if op.kind in DISPATCH:
                    unknown.update(USAGE - op.measured.keys() - op.estimated.keys())
            return dict(reason=self.refresh(), remaining=self.remaining, seconds=self.active_time(),
                        counts={k: v for k, v in self.totals().items() if k in COUNTS},
                        measured=dict(measured), estimated=dict(estimates), unknown=dict(unknown),
                        pending=[k for k, v in self.records.items() if v.state != "settled"])
