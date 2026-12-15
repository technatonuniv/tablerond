"""Bounded batches of independent reports with one live controller and no automatic retries."""
from __future__ import annotations

import threading
import time
from copy import deepcopy
from concurrent.futures import ThreadPoolExecutor

from . import config, team_analytics, team_connections as connections, team_memory, team_reports as reports
from .team_policy import number, require
from .team_protocol import fields
from .team_store import digest, record, uid, valid_id

HEARTBEAT = 45
FINAL = {"report", "audit", "advise", "recheck", "arbitrate"}


def signature(card):
    # The provider ledger arbitrates live usage. A sibling reservation is not a profile change.
    return digest({k: v for k, v in card.items() if k not in ("remaining", "cost_today", "status")})


def preview(teams, data):
    fields(data, "id revision calls parallel seconds reserve unattended disconnect", "until optimize")
    require(number(data["revision"]), "teamStale")
    require(type(data.get("optimize", False)) is bool, "teamDecision")
    for field, cap in (("calls", 100), ("parallel", 8), ("seconds", 3600), ("reserve", 100)):
        require(number(data[field], int(field != "reserve")) and data[field] <= cap, "teamAllowance")
    require(type(data["unattended"]) is bool and type(data["disconnect"]) is bool, "teamDecision")
    require(data.get("until", "") in ("", "plan", "report", "audit"), "teamDecision")
    with teams.store.transaction(data["id"], data["revision"]) as team:
        run = team["runs"][-1]
        require(teams._controls(run) and not run["active"] and run["status"] == "ready", "teamPaused")
        project = connections.project_path(teams.room, run["project"], run["scope"])
        cards = {}
        if data["unattended"]:
            require(not team_memory.restricted(run), "batchConsent")
            for seat, profile in run["seats"].items():
                card = connections.connection(profile["profile"], project, demo=teams.demo)
                require(teams.demo or card["rule"]["level"] == "free", "batchConsent")
                require(profile["signature"] == card["signature"], "teamChanged")
                connections.allowed(card, run["sources"])
                cards[seat] = card
        contexts = select(teams, team, data, data["calls"])
        require(contexts, "teamAllowance")
        value = dict(options=data, contexts=contexts, cards=cards, remaining=run["remaining"],
                     heartbeat=HEARTBEAT, run=run["id"])
    return dict(value, token=teams._ticket("batch", (data, digest(contexts), {k: signature(c) for k, c in cards.items()})))


def select(teams, team, options, left):
    run = team["runs"][-1]
    pool = left if run["remaining"] is None else min(left, run["remaining"])
    tasks = reports.ready(run)
    # A parent releases its slot while waiting. Round-robin across ready branches.
    groups = {}
    for pair in tasks:
        groups.setdefault(run["seats"][pair[0]]["parent"], []).append(pair)
    queue = [items[i] for i in range(len(tasks)) for items in groups.values() if i < len(items)]
    if options.get("optimize") and len(queue) > 1:
        queue, prediction = team_analytics.optimize(run, queue)
        if prediction:
            run.setdefault("optimization", []).append(dict(revision=team["revision"], order=queue, seconds=prediction))
    contexts = []
    for seat, mode in sorted(queue, key=lambda pair: pair[1] not in FINAL):
        if len(contexts) >= options["parallel"] or not pool:
            break
        if mode not in FINAL and pool <= options["reserve"]:
            continue
        # A recheck resolves individual findings. A later reviewer must see the
        # updated set before closing any of the same findings.
        if mode == "recheck" and any(c["mode"] == mode for c in contexts):
            continue
        contexts.append(teams._context(team, seat, mode))
        pool -= 1
    return contexts


class Schedule:
    def __init__(self, teams, options, fingerprint, cards):
        self.teams, self.options, self.cards = teams, options, cards
        self.key, self.id = options["id"], uid()
        self.start = self.last = time.monotonic()
        self.created = time.time()
        self.fingerprint = fingerprint
        self.left = options["calls"]
        self.lease = None
        self.token = uid()
        self.reason = ""
        self.thread = threading.Thread(target=self.worker, daemon=True)

    def expired(self):
        now, wall = time.monotonic(), time.time()
        if self.teams.closing.is_set() or now < self.start or wall < self.created:
            return "teamCancelled"
        if max(now - self.start, wall - self.created) >= self.options["seconds"]:
            return "batchDeadline"
        if not self.options["disconnect"] and now - self.last >= HEARTBEAT:
            return "batchDisconnect"
        return ""

    def reserve(self, team, first=False):
        run = team["runs"][-1]
        require(not self.expired() and self.teams._controls(run), "teamCancelled")
        contexts = select(self.teams, team, self.options, self.left)
        if first:
            require(contexts and digest(contexts) == self.fingerprint, "teamChanged")
        if not contexts:
            return []
        for ctx in contexts:
            if self.options["unattended"]:
                require(signature(ctx["card"]) == self.cards[ctx["seat"]], "teamChanged")
        now = int(time.time())
        if first:
            run.setdefault("mandates", []).append(dict(id=self.id, started=now, options=self.options,
                                                       expires=now + self.options["seconds"], profiles=self.cards))
        run["active"] = self.id
        for ctx in contexts:
            card = ctx["card"]
            ctx["id"] = uid()
            run["attempts"].append(dict(id=ctx["id"], batch=self.id, seat=ctx["seat"], mode=ctx["mode"],
                started=now, status="active", adapter=config.VERSION, provider=card["provider"], model=card["model"],
                input=digest(ctx["prompt"]), signature=card["signature"], reserved=ctx["reserve"],
                version=reports.candidate(run)))
            if run["remaining"] is not None:
                run["remaining"] -= 1
            self.left -= 1
            record(team, "dispatch", ctx["seat"], attempt=ctx["id"], batch=self.id)
        self.teams.store.save(team, reserve=True)
        return contexts

    def begin(self):
        with self.teams.store.transaction(self.key, self.options["revision"]) as team:
            run = team["runs"][-1]
            require(not run["active"] and run["status"] == "ready", "teamBusy")
            self.lease = self.teams.store.claim(self.key)
            try:
                self.wave = self.reserve(team, first=True)
                self.run, self.revision = run, team["revision"]
                with self.teams.lock:
                    require(not self.teams.closing.is_set(), "teamClosed")
                    self.teams.batches[self.token] = self
                    self.teams.workers.add(self.thread)
                    self.thread.start()
            except BaseException:
                self.release()
                raise
        return dict(batch=self.id, heartbeat=self.token)

    def release(self):
        self.lease.__exit__(None, None, None)
        with self.teams.lock:
            self.teams.workers.discard(self.thread)
            self.teams.batches.pop(self.token, None)
        self.teams._release()

    def call(self, ctx):
        from .team_service import sample
        seat, mode = ctx["seat"], ctx["mode"]
        raw, error, usage, reply = "", "", dict(sent=False, unknown=False), None

        def cancelled():
            if self.expired():
                return True
            try:
                state = self.teams.store.load(self.key)
                latest = state["runs"][-1]
                return (latest["active"] != self.id or latest["status"] == "stopped" or seat in latest["frozen"]
                        or connections.project_path(self.teams.room, latest["project"], latest["scope"]) != project)
            except (OSError, ValueError, KeyError):
                return True

        try:
            project = connections.project_path(self.teams.room, self.run["project"], self.run["scope"])
            require(not cancelled(), "teamCancelled")
            if self.teams.demo:
                raw = sample(self.run, seat, mode)
                usage = dict(tokens=None, estimated=0, unknown=False, demo=True)
            else:
                usage = dict(unknown=True)
                raw, error, usage = connections.request(ctx["card"], project, ctx["prompt"], cancelled)
            if not error:
                reply = reports.decode_reply(raw, mode, self.run["criteria"])
                if mode == "recheck" and "objection" not in reply:
                    require(reply["resolved"].keys() <= {f["id"] for f in reports.open_findings(self.run)}, "teamReply")
        except (ValueError, KeyError, TypeError, RuntimeError, OSError, RecursionError):
            error = "teamReply" if raw else "teamCancelled"
        return ctx, reply, error, usage, raw[:16000], int(time.time())

    def settle(self, team, answers):
        run = team["runs"][-1]
        require(run["active"] == self.id, "teamStale")
        attempts = {a["id"]: a for a in run["attempts"][-len(answers):]}
        external = team["revision"] != self.revision
        for ctx, reply, error, usage, raw, finished in answers:
            seat, mode = ctx["seat"], ctx["mode"]
            attempt = attempts[ctx["id"]]
            if run["status"] == "stopped" or seat in run["frozen"] or self.expired():
                error = "teamCancelled"
            if error:
                status = "failed"
                attempt["error"] = error
                if error == "teamReply":
                    attempt["proposal"] = raw
                self.reason = error
            else:
                attempt["reply"] = reply
                status = reports.apply_reply(team, attempt, reply)
                if status == "objection" or mode == self.options.get("until"):
                    self.reason = status
            attempt.update(status=status, finished=finished, usage=usage)
            if usage.get("sent") is False and run["remaining"] is not None:
                run["remaining"] += 1
            if usage.get("unknown") and run["status"] != "stopped":
                run["status"] = "paused"
            record(team, status, seat, attempt=attempt["id"])
        run["active"] = None
        if run["remaining"] == 0 and run["status"] != "stopped":
            run["status"] = "paused"
        self.reason = self.expired() or self.reason
        if external or run["status"] != "ready" or not self.left or not self.options["unattended"]:
            self.reason = self.reason or "batchEnded"
        if not self.reason:
            try:
                # The next reservation needs additional free space. Do not lose
                # the completed wave if that reservation cannot be persisted.
                draft = deepcopy(team)
                self.wave = self.reserve(draft)
                if self.wave:
                    self.run, self.revision = draft["runs"][-1], draft["revision"]
                    return True
            except (ValueError, KeyError, OSError) as exc:
                self.reason = "teamSpace" if isinstance(exc, OSError) or str(exc) == "teamSpace" else "teamChanged"
                run["status"] = "paused"
        run["mandates"][-1].update(finished=int(time.time()), reason=self.reason or "batchEnded")
        self.teams.store.save(team)
        return False

    def worker(self):
        try:
            with ThreadPoolExecutor(max_workers=self.options["parallel"]) as pool:
                while True:
                    answers = list(pool.map(self.call, self.wave))
                    with self.teams.store.transaction(self.key) as team:
                        if not self.settle(team, answers):
                            return
        except (OSError, ValueError, KeyError, TypeError, RuntimeError):
            # Leave any unsaved reservation for explicit controller recovery.
            return
        finally:
            self.release()


def start(teams, data):
    fields(data, "token")
    return Schedule(teams, *teams._consume("batch", data["token"])).begin()


def heartbeat(teams, data):
    fields(data, "heartbeat")
    with teams.lock:
        batch = teams.batches.get(valid_id(data["heartbeat"]))
        if batch and not batch.expired():
            batch.last = time.monotonic()
            return dict(active=True)
        return dict(active=False)
