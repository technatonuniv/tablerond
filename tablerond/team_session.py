"""Server-bound work turns shared by the standalone and Team simulations."""
from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass, field, replace

from . import team_protocol as protocol
from .team_policy import JOBS, WRITE, Policy, number, require
from .team_tools import Copy, Scope


@dataclass
class Turn:
    key: str
    actor: str
    task: str
    revision: int
    scope: Scope
    until: float
    steps: int
    confirmed: bool
    exception: str | None
    closed: bool = False
    approvals: set = field(default_factory=set)


class WorkSession:
    """One registered virtual copy, one holder. No model-supplied actor or grant fields."""
    def __init__(self, copy: Copy, policy: Policy, meter, roster=None):
        self.copy, self.policy, self.meter, self.roster = copy, policy, meter, roster
        self.turn = None
        self.serial = 0
        self.receipts = {}
        self.pending = {}
        self.history = []

    def open(self, actor, task, revision, scope, *, confirmed=False, exception=None, steps=20, seconds=300):
        with self.meter.lock:
            require(self.turn is None or self.turn.closed, "exclusive holder")
            require(not self.meter.refresh(), "admission closed")
            require(number(steps) and number(seconds), "turn limits")
            if self.roster:
                self.roster.live(actor)
            self.serial += 1
            self.turn = Turn(f"W{self.serial}", actor, task, revision, scope, self.meter.clock() + seconds,
                             steps, confirmed, exception)
            return self.turn.key

    def close(self):
        with self.meter.lock:
            if self.turn:
                self.turn.closed = True
                self.turn.approvals.clear()
                self.pending.clear()

    def _active(self, token):
        turn = self.turn
        require(turn and token == turn.key and not turn.closed, "inactive work turn")
        if self.meter.clock() >= turn.until or self.meter.reason == "stopped":
            self.close()
            raise ValueError("expired or stopped")
        return turn

    def _scope(self, turn, name):
        enabled = {op for op in turn.scope.tools if self.policy.tool_mode(op) != "disabled"}
        grant = None
        if self.roster:
            enabled = {op for op in enabled if self.roster.can(turn.actor, turn.task, op)}
            if name not in enabled and turn.exception:
                grant = self.roster.exceptions.get(turn.exception)
                if (grant and (grant.seat, grant.task, grant.tool) == (turn.actor, turn.task, name)
                        and name in turn.scope.tools and self.policy.tool_mode(name) != "disabled"):
                    enabled.add(name)
        require(name in enabled, "tool denied")
        return replace(turn.scope, tools=frozenset(enabled)), grant

    def approve_job(self, token, request_id, snapshot, name, profile):
        with self.meter.lock:
            turn = self._active(token)
            require(name in JOBS and snapshot == self.copy.current and
                    self.pending.get(request_id) == (name, snapshot, {"profile": profile}), "stale job approval")
            turn.approvals.add((request_id, name, snapshot, profile))

    def request(self, token, raw, *, native=False):
        parsed = protocol.tool(raw, native=native)
        with self.meter.lock:
            turn = self._active(token)
            key, name, snapshot, args = parsed
            receipt = turn.actor, key
            payload = name, snapshot, args
            scope, grant = self._scope(turn, name)
            if receipt in self.receipts:
                old_turn, old, paths, response = self.receipts[receipt]
                require(old == payload and old_turn == token, "request id reused")
                require(all(scope.visible(p) for p in paths), "disclosure denied")
                if grant:
                    require(not grant.revoked and (grant.expires is None or self.meter.wall() < grant.expires),
                            "expired exception")
                return deepcopy(response)
            require(turn.steps > 0, "step limit")
            require(key not in self.pending or self.pending[key] == payload, "request id reused")
            reason = self.meter.refresh()
            if reason:
                self.pending[key] = payload
                return dict(request_id=key, status="queued", reason=reason)
            mode = self.policy.tool_mode(name)
            if name in WRITE and mode == "ask":
                require(turn.confirmed, "write turn requires owner")
            if grant:
                # Never inspect another file to decide whether this exception applies.
                allowed = () if grant.path is None else (grant.path,)
                require(grant.valid(turn.actor, turn.task, name, allowed, self.meter.wall()), "expired exception")
                if grant.path is not None:
                    require(scope.visible(grant.path), "access denied")
                    scope = replace(scope, disclose=allowed)
            plan = self.copy.prepare(name, snapshot, args, scope)
            if grant:
                require(grant.valid(turn.actor, turn.task, name, plan.paths, self.meter.wall()), "expired exception")
            ticket = (key, name, snapshot, args.get("profile"))
            if name in JOBS and mode == "ask" and ticket not in turn.approvals:
                self.pending[key] = payload
                return dict(request_id=key, status="needs_owner", snapshot=snapshot)
            charge = f"tool:{turn.task}:{turn.actor}:{key}"
            ancestors = self.roster.ancestors(turn.actor) if self.roster else ()
            require(self.meter.begin(charge, turn.actor, turn.task, "jobs" if name in JOBS else "tools",
                                     ancestors=ancestors), "duplicate operation")
            if grant:
                grant.reservations.add(charge)
                if grant.uses is not None:
                    grant.uses -= 1
            turn.approvals.discard(ticket)
            turn.steps -= 1
            self.pending.pop(key, None)
            try:
                result = self.copy.commit(plan)
            except Exception:
                self.meter.finish(charge, uncertain=True)
                self.close()
                raise
            self.meter.finish(charge)
            response = dict(request_id=key, status="applied", result=result)
            self.receipts[receipt] = token, payload, plan.paths, response
            self.history.append((turn.actor, turn.task, key, name, snapshot, self.copy.current))
            return deepcopy(response)
