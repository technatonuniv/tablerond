"""Supervised read-only Team scheduler. No automatic dispatch, retry, or approval on reload."""
from __future__ import annotations

import json
import threading
import time

from . import api_access, config, providers, team_connections as connections, team_inputs, team_memory, team_reports as reports
from .team_policy import OWNER, number, require
from .team_protocol import fields
from .team_store import Store, digest, record, uid, valid_id
from . import team_analytics, team_commands, team_continuity, team_learning, team_mandate as mandate, team_resources as resources

ACTIONS = {"pause": "", "stop": "", "resume": "", "continue": "amount", "recover": "", "handover": "",
           "meet": "people mode question expected", "closeMeeting": "key adopt reason dissent",
           "replace": "seat profile reason",
           "freeze": "seat", "release": "seat", "resolve": "key reason", "return": "seat reason",
           "agreement": "name affected reason", "vote": "version verdict reason", "tie": "version decision reason",
           "waive": "version key reason", "accept": "version"}


def sample(run, seat, mode):
    """Fixed demo responses exercise the same parser and review gates as a live connection."""
    ru = run["language"] == "ru"
    if mode == "manage":
        return json.dumps(dict(report="Demo", requests=[]))
    if mode == "audit":
        result = dict(verdict="approve", evidence="Учебная проверка" if ru else "Sample review", critical={})
        result["checks"] = {k: dict(status="pass", evidence=result["evidence"]) for k in run["criteria"]}
    elif mode == "arbitrate":
        result = dict(decision="approved", reason="Demo")
    elif mode == "recheck":
        result = dict(report="Demo", resolved={})
    elif mode == "report":
        result = dict(report=("Учебный отчёт" if ru else "Sample report") + "\n\n" + run["objective"],
                      evidence={key: ("Учебный пример" if ru else "Simulated evidence") for key in run["criteria"]})
    elif mode == "plan":
        result = dict(report="Собрать ответы и сверить критерии." if ru else "Collect inputs and check the criteria.")
    else:
        result = dict(report=("Учебный ответ · " if ru else "Sample response · ") + run["seats"][seat]["task"])
    return json.dumps(result, ensure_ascii=False)


class Teams:
    def __init__(self, room, updates):
        self.room, self.updates, self.demo = room, updates, updates.demo
        self.store = Store(self.demo)
        self.lock = threading.RLock()
        self.pending = {}
        self.closing = threading.Event()
        self.workers = set()
        self.batches = {}
        self.controller = uid()
        self.lease = None

    def _own(self, run):
        # A single OS lease proves the liveness of this controller for all its teams.
        # The identifier in the snapshot is never sufficient to authorize a dispatch.
        with self.lock:
            require(not self.closing.is_set(), "teamClosed")
            if not self.lease:
                self.lease = self.store.claim(self.controller)
            run["controller"] = self.controller

    def _controls(self, run):
        return bool(self.lease and run.get("controller") == self.controller and not self.closing.is_set())

    def _recoverable(self, team, run):
        writing = mandate.parallel_writes(run)
        if writing:
            return all(self.store.abandoned(a["id"]) for a in writing)
        if run["active"]:
            return self.store.abandoned(team["id"])
        if run["status"] in reports.FINAL or self._controls(run):
            return False
        return not run.get("controller") or self.store.abandoned(run["controller"])

    def _release(self):
        with self.lock:
            if self.closing.is_set() and not self.workers and self.lease:
                self.lease.__exit__(None, None, None)
                self.lease = None

    def close(self):
        self.closing.set()
        with self.lock:
            self.pending.clear()
            workers = list(self.workers)
        until = time.monotonic() + 2
        for worker in workers:
            if worker.ident is not None:
                worker.join(max(0, until - time.monotonic()))
        self._release()

    def _ticket(self, kind, value):
        with self.lock:
            now = time.monotonic()
            self.pending = {k: v for k, v in self.pending.items() if v[0] > now}
            require(len(self.pending) < 128, "teamBusy")
            token = uid()
            self.pending[token] = now + 600, kind, value
            return token

    def _consume(self, kind, token):
        with self.lock:
            item = self.pending.pop(valid_id(token), None)
            require(item and item[1] == kind and item[0] > time.monotonic() and not self.closing.is_set(), "teamStale")
            return item[2]

    def catalog(self, query):
        from .team_probe import evidence
        project = connections.project_path(self.room, query.get("project", ""))
        cards = connections.cards(self.updates, project)
        for card in cards:
            card["proof"] = evidence(self, card)
        return dict(teams=self.store.index(self._recoverable), connections=cards, demo=self.demo,
                    allowance=config.CFG.get("max_run", 10))

    def _prepare(self, data):
        fields(data, "name roster project brief", "team revision discussion mandate library")
        name, members = reports.text(data["name"], 80), reports.roster(data["roster"])
        project = connections.project_path(self.room, data["project"])
        scope = api_access.scope(project) if project else ""
        prior = []
        if "team" in data:
            require(number(data.get("revision")), "teamStale")
            with self.store.transaction(data["team"], data["revision"]) as team:
                require(team["runs"][-1]["status"] in reports.FINAL and not team["runs"][-1]["active"]
                        and not mandate.parallel_writes(team["runs"][-1]), "teamBusy")
                require(team["name"] == name and members == team["roster"], "teamRoster")
                prior = team["runs"]
        imported = team_inputs.selected(self.room, data["project"], data.get("discussion"))
        library = getattr(self, "library", None)
        if data.get("library") is not None:
            # A reviewed library packet: derived material, rechecked against its source revisions.
            require(library is not None, "teamChanged")
            imported += library.team_input(data["library"])
        run, preview = reports.brief(data["brief"], members, project, demo=self.demo, imported=imported)
        if imported:
            run["discussion"] = data["discussion"]["chat"]
        if not self.store.has_space(data.get("team")):
            preview["issues"].append(dict(seat=OWNER, reason="teamSpace"))
        run.update(project=data["project"], scope=scope)
        if "mandate" in data:
            from .team_probe import evidence
            from .workspaces import baseline
            preview["mandate"] = mandate.configure(run, data["mandate"], project, self.demo)
            policy = run["mandate"]
            if policy["tools"] and config.CFG.get("work_mode"):
                try:
                    from .workspace_store import MAX_RECORD, space
                    space(self.store.home, MAX_RECORD * 2)
                    info, _ = baseline(project, policy["paths"])
                    preview["baseline"] = {k: info[k] for k in ("kind", "base", "manifest", "crlf", "excluded")}
                except (ValueError, KeyError, OSError):
                    preview["issues"].append(dict(seat="code", reason="wsChanged"))
            if policy["planApproval"] and not any(s["parent"] == "S1" for s in members):
                preview["minimum"] += 1
            preview["jobs"] = dict(checks=policy["tests"], sourceZip=policy["builds"],
                                   projectCommands="blocked", network=False)
            for card in preview["cards"]:
                connections.configured(card, run)
                card["proof"] = evidence(self, card)
            for seat in run["seats"]:
                try:
                    mandate.check_context(run, seat)
                    resources.check_time(run)
                    require(self.demo or not run["resources"]["strict"], "teamStrict")
                except ValueError as exc:
                    preview["issues"].append(dict(seat=seat, reason=str(exc)))
            if run["mandate"]["tools"] and not config.CFG.get("work_mode"):
                preview["issues"].append(dict(seat=OWNER, reason="wsDisabled"))
            if "code" in run["categories"] and not any(
                    mandate.permitted(run, s, op) for s in run["mandate"]["writers"] for op in mandate.WRITE):
                preview["issues"].append(dict(seat="code", reason="teamWriter"))
            preview["uncovered"] = [k for k, v in reports.coverage(run).items() if v["reason"] == "uncovered"]
        run["forecast"] = preview["forecast"] = team_analytics.forecast(run, prior)
        binding = digest([data, preview, scope])
        return name, members, run, preview, binding

    def preflight(self, data):
        _, _, run, preview, binding = self._prepare(data)
        preview["materials"] = run["sources"]
        if not preview["issues"]:
            preview["token"] = self._ticket("launch", (data, binding))
        else:
            blocked = {i["seat"] for i in preview["issues"] if i["reason"] != "teamCapacity"}
            if OWNER not in blocked and any(s not in blocked for s, _ in reports.ready(run)):
                preview["partialToken"] = self._ticket("partial", (data, binding))
        return preview

    def launch(self, data):
        fields(data, "token", "partial")
        partial = data.get("partial", False)
        require(type(partial) is bool, "teamDecision")
        args, binding = self._consume("partial" if partial else "launch", data["token"])
        name, members, run, preview, current = self._prepare(args)
        require(current == binding and bool(preview["issues"]) == partial, "teamChanged")
        run["initialIssues"] = preview["issues"]
        self.store.directory()
        self._own(run)
        if "team" in args:
            with self.store.transaction(args["team"], args["revision"]) as team:
                team["runs"].append(run)
                record(team, "new")
                self.store.save(team, reserve=True)
        else:
            team = dict(format=1, id=uid(), revision=0, name=name, roster=members, runs=[run])
            record(team, "new")
            self.store.save(team, create=True, reserve=True)
        return dict(id=team["id"], revision=team["revision"])

    def view(self, query):
        key = valid_id(query.get("id"))
        with self.store.transaction(key) as team:
            selected = query.get("run") or team["runs"][-1]["id"]
            run = next((r for r in team["runs"] if r["id"] == selected), None)
            require(run, "teamId")
            current = run is team["runs"][-1]
            recovery = current and self._recoverable(team, run)
            controls = current and self._controls(run)
            expired = any(item.get("expires") and item["expires"] <= time.time() and not item.get("expired")
                          for item in run.get("memory", []))
            if (query.get("since") == str(team["revision"]) and not recovery and not expired
                    and query.get("controller") == str(int(controls))):
                return {"unchanged": True}
        if recovery and run["status"] not in reports.FINAL:
            run["status"] = "paused"
        # Expired notes are excluded from requests, exports and browser views.
        for item in run.get("memory", []):
            if item.get("expires") and item["expires"] <= time.time():
                item.update(text="", evidence="", conditions="", expired=True)
        review = reports.delivery(run)
        tasks = reports.ready(run) if controls and not recovery else []
        counts = dict(calls=0, tokens=0, unknown=0, cost=0, unpriced=0)
        for attempt in run["attempts"]:
            usage = attempt.get("usage", {})
            if usage.get("sent") is False:
                continue
            counts["calls"] += 1
            counts["tokens"] += usage.get("tokens") or 0
            counts["unknown"] += int(usage.get("tokens") is None)
            counts["cost"] += usage.get("estimated") or 0
            counts["unpriced"] += int(usage.get("estimated") is None)
        return dict(id=key, revision=team["revision"], name=team["name"], roster=reports.template(team),
                    effective={s: mandate.effective(run, s) for s in run["seats"]},
                    reusable=[dict(run=r["id"], key=k, purpose=v["purpose"]) for r in team["runs"][:-1]
                              if current and r["scope"] == run["scope"] and run["scope"]
                              for k, v in r.get("library", {}).items() if not v["revoked"]],
                    writing=[a["seat"] for a in mandate.parallel_writes(run)],
                    coverage=reports.coverage(run), resources=resources.totals(run), activeSeconds=resources.active_seconds(run),
                    runs=[dict(id=r["id"], status=r["status"], objective=r["objective"][:100]) for r in team["runs"]],
                    current=current, controls=controls, run=run, recovery=recovery, ready=tasks, usage=counts,
                    analytics=team_analytics.report(team, run),
                    ownerVote=bool(review and current and run["status"] not in reports.FINAL and
                                   any(v.seat == OWNER for v in review.current.voters)
                                   and OWNER not in run["submissions"]),
                    delivery=review.status() if review else None)

    def _context(self, team, seat, mode, note=""):
        run = team["runs"][-1]
        require(self._controls(run), "teamController")
        require(not run["active"] and not mandate.parallel_writes(run) and run["remaining"] != 0
                and (run["status"] == "ready" or mode == "question" and run["status"] == "paused"), "teamPaused")
        if mode in ("question", "manage"):
            require(seat in run["seats"] and seat not in reports.held(run), "teamHeld")
            reports.text(note)
            if mode == "manage":
                require("mandate" in run and seat not in run.get("signals", {}) and
                        not any(o["seat"] == seat and not o.get("resolution") for o in run["objections"]), "teamHeld")
        else:
            require(not note and (seat, mode) in reports.ready(run), "teamStale")
        project = connections.project_path(self.room, run["project"], run["scope"])
        profile = run["seats"][seat]
        card = connections.connection(profile["profile"], project, demo=self.demo)
        connections.configured(card, run)
        require(card["signature"] == profile["signature"], "teamChanged")
        boundary = team_memory.guard(run, seat)
        connections.allowed(card, team_memory.inputs(run, seat))
        rules = mandate.check_context(run, seat)
        if mode == "manage":
            message = team_commands.prompt(run, seat, team["revision"], note)
        elif mode == "question":
            message = ('Answer the owner as text inside {"report":"..."}. No actions, grants or changes.\n' +
                       json.dumps(dict(question=note, task=profile["task"], objective=run["objective"],
                                       rules=rules, language=run["language"]), ensure_ascii=False))
            require(len(message.encode()) <= connections.MAX_INPUT, "teamContext")
        else:
            message = reports.prompt(run, seat, mode)
        p = providers.profile(card["id"]) if not self.demo else None
        amount = connections.estimate(p, message) if p else 0
        evidence = next((a["finished"] for a in reversed(run["attempts"])
                         if a["status"] == "submitted" and a.get("signature") == profile["signature"]
                         and a.get("adapter") == config.VERSION and a["mode"] == mode), None)
        context = dict(boundary, seat=seat, mode=mode, card=card, prompt=message, evidence=evidence,
                       pins=run.get("pins", {}).get(seat, {}), reserve=amount if amount or self.demo else None)
        resources.estimate(run, context)
        return context

    def preview(self, data):
        fields(data, "id revision seat mode", "note")
        team = self.store.load(data["id"])
        require(number(data["revision"]) and team["revision"] == data["revision"], "teamStale")
        context = self._context(team, data["seat"], data["mode"], data.get("note", ""))
        context["token"] = self._ticket("dispatch", (dict(data), digest(context)))
        return context

    def dispatch(self, data):
        fields(data, "token")
        args, signature = self._consume("dispatch", data["token"])
        key, seat, mode = args["id"], args["seat"], args["mode"]
        with self.store.transaction(key, args["revision"]) as team:
            run = team["runs"][-1]
            context = self._context(team, seat, mode, args.get("note", ""))
            require(signature == digest(context), "teamChanged")
            lease = self.store.claim(key)
            try:
                attempt = dict(id=uid(), seat=seat, mode=mode, started=time.time(), status="active",
                               adapter=config.VERSION, provider=context["card"]["provider"], model=context["card"]["model"],
                               input=digest(context["prompt"]), signature=context["card"]["signature"],
                               reserved=context["reserve"], version=reports.candidate(run))
                attempt.update(resources.estimate(run, context), expected=team["revision"], pins=context["pins"])
                attempt.update(team_learning.evidence(run, seat, mode, context["card"]))
                if mode == "meeting":
                    attempt["meeting"] = reports.meeting(run)["id"]
                team_memory.record_access(run, attempt, context)
                run["attempts"].append(attempt)
                run["active"] = attempt["id"]
                if run["remaining"] is not None:
                    run["remaining"] -= 1
                record(team, "dispatch", seat, attempt=attempt["id"])
                self.store.save(team, reserve=True)
                worker = threading.Thread(target=self._perform, args=(key, run, context, lease), daemon=True)
                with self.lock:
                    require(not self.closing.is_set(), "teamClosed")
                    self.workers.add(worker)
                    try:
                        worker.start()
                    except RuntimeError:
                        self.workers.discard(worker)
                        raise
            except BaseException:
                lease.__exit__(None, None, None)
                raise
            return dict(id=key, attempt=attempt["id"], revision=team["revision"])

    def _perform(self, key, run, context, lease):
        seat, mode, ident = context["seat"], context["mode"], run["active"]
        project = None
        last_checked = None

        def cancelled():
            nonlocal last_checked
            if self.closing.is_set() or team_memory.expired(context):
                return True
            try:
                if connections.project_path(self.room, run["project"], run["scope"]) != project:
                    return True
                # Socket cancellation is polled frequently. A snapshot is replaced as
                # a unit, so avoid decoding the full history on every socket check.
                info = self.store.path(key).stat()
                marker = info.st_ino, info.st_size, info.st_mtime_ns
                if info.st_ino and marker == last_checked:
                    return False
                current = self.store.load(key)["runs"][-1]
                if (current["active"] != ident or current["status"] == "stopped" or seat in reports.held(current)
                        or current["attempts"][-1].get("cancelled")):
                    return True
                last_checked = marker
                return False
            except (OSError, ValueError, KeyError, TypeError):
                return True

        usage, error, raw, reply = dict(unknown=True), "", "", None
        try:
            try:
                project = connections.project_path(self.room, run["project"], run["scope"])
                if self.demo:
                    raw = sample(run, seat, mode)
                    usage = dict(tokens=None, estimated=0, unknown=False, demo=True)
                else:
                    raw, error, usage = connections.request(context["card"], project, context["prompt"], cancelled)
                if not error:
                    try:
                        reply = (team_commands.decode(raw) if mode == "manage"
                                 else reports.decode_reply(raw, mode, run["criteria"]))
                        if mode == "question":
                            fields(reply, "report")
                        if mode == "recheck" and "objection" not in reply:
                            require(reply["resolved"].keys() <= {f["id"] for f in reports.open_findings(run)}, "teamReply")
                    except (ValueError, KeyError, TypeError):
                        error = "teamReply"
            except (OSError, ValueError, KeyError, RuntimeError, TypeError, RecursionError):
                error = "teamChanged"
            if cancelled():
                error = "teamCancelled"
            with self.store.transaction(key) as team:
                current = team["runs"][-1]
                if current["active"] != ident:
                    return
                attempt = current["attempts"][-1]
                if (team_memory.expired(context) or current["status"] == "stopped" or seat in reports.held(current)
                        or attempt.get("cancelled")):
                    error = "teamCancelled"
                if not error:
                    attempt["reply"] = reply
                    if mode == "manage":
                        attempt["usage"] = usage
                        outcomes = team_commands.process(current, attempt, reply, project, self.demo)
                        attempt = current["attempts"][-1]
                        attempt["outcomes"] = outcomes
                        status = "proposed" if any(v["status"] == "needsOwner" for v in outcomes.values()) else "submitted"
                    elif mode == "question":
                        status = "answered"
                    else:
                        status = reports.apply_reply(team, attempt, reply)
                else:
                    status = "failed"
                    attempt["error"] = error
                    if error == "teamReply":
                        attempt["proposal"] = raw[:16000]
                attempt.update(status=status, finished=int(time.time()), usage=usage)
                resources.finish(current, attempt)
                current["active"] = None
                if usage.get("sent") is False and current["remaining"] is not None:
                    current["remaining"] += 1
                if current["status"] != "stopped" and (current["remaining"] == 0 or usage.get("unknown")):
                    current["status"] = "paused"
                record(team, status, seat, attempt=ident)
                self.store.save(team)
        except (OSError, ValueError, KeyError, TypeError):
            # Keep the original reservation for recovery. Never retry a provider call
            # to recover a missing result, and never write raw provider errors to logs.
            return
        finally:
            # Failed settlement leaves the recorded intent intact for explicit owner recovery.
            lease.__exit__(None, None, None)
            with self.lock:
                self.workers.discard(threading.current_thread())
            self._release()

    def control(self, data):
        action = data.get("action")
        require(action in ACTIONS, "teamDecision")
        fields(data, "id run revision action " + ACTIONS[action])
        checkpoint = team_continuity.prepare(self, data) if action in ("accept", "handover", "replace") else None
        # Stop must not wait on a stale form, but must never target a successor run.
        with self.store.transaction(data["id"], None if action == "stop" else data["revision"]) as team:
            run = team["runs"][-1]
            require(data["run"] == run["id"] and number(data["revision"]), "teamStale")
            if mandate.parallel_writes(run):
                require(action in ("stop", "pause", "freeze", "recover"), "teamBusy")
            if action in ("resume", "continue"):
                run.pop("pauseReason", None)
                resources.check_time(run)
                require(not resources.exhausted(run), "teamResource")
            if action == "recover":
                require(self._recoverable(team, run), "teamBusy")
                if run["active"] or mandate.parallel_writes(run):
                    for attempt in run["attempts"]:
                        if attempt["status"] == "active":
                            attempt.update(status="interrupted", finished=int(time.time()), usage=dict(unknown=True))
                            attempt.pop("startedClock", None)
                    for batch in run.get("mandates", []):
                        if not batch.get("finished"):
                            batch.update(finished=int(time.time()), reason="interrupted")
                self._own(run)
                run["active"] = None
                if run["status"] != "stopped":
                    run["status"] = "paused"
                team_continuity.record_recovery(team, run, team_continuity.overview(self, run))
            elif action == "handover":
                require(self._controls(run) and not run["active"] and run["status"] not in reports.FINAL, "teamBusy")
                run.update(controller="", status="paused")
                record(team, "handover")
            elif action == "replace":
                require(self._controls(run), "teamController")
                project = connections.project_path(self.room, run["project"], run["scope"])
                card = connections.connection(data["profile"], project, demo=self.demo)
                reports.replace_auditor(team, data, card)
            else:
                require(action == "stop" or self._controls(run), "teamController")
                if action == "accept":
                    require(not run.get("signals") and not reports.held(run), "teamHeld")
                    require("code" not in run.get("categories", []) or
                            any(s.get("workspace") for s in run["sources"]), "wsAcceptance")
                if action in ("stop", "freeze"):
                    for attempt in run["attempts"]:
                        if attempt["status"] == "active" and (action == "stop" or attempt.get("seat") == data["seat"]):
                            attempt["cancelled"] = True
                reports.decision(team, {k: v for k, v in data.items() if k not in ("id", "run", "revision")})
            team_continuity.install(team, checkpoint, action)
            self.store.save(team)
            return dict(id=team["id"], revision=team["revision"])
