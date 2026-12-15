"""Owner controls shared by ordinary chats and supervised Team assignments."""
from __future__ import annotations

import threading
import time
from contextlib import contextmanager

from . import (api_access, providers, safeio, team_connections as connections, team_reports as reports, work,
               workspace_files as files, workspace_git as git, workspace_jobs as jobs, workspace_tools as tools)
from .team_policy import GRADES, TOOLS, number, require
from .team_protocol import fields
from .team_store import digest, uid, valid_id
from .workspace_store import Registry
from . import team_mandate, team_operations


def baseline(project, paths):
    kind = git.kind(project)
    repository = git.repository(project) if kind == "git" else None
    current = files.manifest(project, paths)
    endings = []
    if kind == "git":
        base = git.head(project)
        original, modes = git.baseline(project, base, paths)
        endings = git.checkout_endings(project, original, current)
    else:
        original, modes = current, {}
        base = digest(original)
    return dict(kind=kind, base=base, git_modes=modes, repository=repository,
                manifest=files.description(original), owner=digest(current), crlf=endings,
                excluded=sorted(set(files.changed(files.contents(original), files.contents(current))) - set(endings))), original


class Workspaces:
    def __init__(self, teams):
        self.teams = teams
        self.room = teams.room
        self.store = Registry(teams.demo)
        self.active = {}

    def cancellation(self, key):
        with self.teams.lock:
            return self.active.setdefault(valid_id(key), threading.Event())

    def revoke(self):
        with self.teams.lock:
            for stop in list(self.active.values()):
                stop.set()
            self.active.clear()
            for token, (_, kind, _) in list(self.teams.pending.items()):
                if kind.startswith("ws-"):
                    self.teams.pending.pop(token)

    def stop(self, data):
        fields(data, "id")
        key = valid_id(data["id"])
        with self.teams.lock:
            if key in self.active:
                self.active.pop(key).set()
            for token, (_, kind, value) in list(self.teams.pending.items()):
                if ((kind == "ws-tool" and value[0] == key) or
                        (kind == "ws-send" and value[0]["id"] == key) or
                        (kind == "ws-repeat" and value["id"] == key)):
                    self.teams.pending.pop(token)

    def binding(self, data, *, active=False, team=None, previous=None, inputs=(), destination=None):
        """A renamed folder, a new assignment or a successor run never inherits a grant."""
        if "chat" in data:
            fields(data, "chat")
            pid, _, folder = self.room.split(data["chat"])
            self.room.peek(data["chat"])
            marker = files.identity(folder)
        else:
            fields(data, "team run seat")
            team = team or self.teams.store.load(data["team"])
            run = next((r for r in team["runs"] if r["id"] == data["run"]), None)
            require(run, "teamRoster")
            seat = run["seats"].get(data["seat"])
            if not active and not seat:
                seat = next((s for s in reversed(run.get("retired", [])) if s["id"] == data["seat"]), None)
            require(seat, "teamRoster")
            require(seat["grade"] in GRADES, "teamRoster")
            if active:
                require(run is team["runs"][-1] and self.teams._controls(run) and not run["active"]
                        and run["status"] == "ready" and data["seat"] not in run["frozen"], "teamPaused")
                ordinary = any(k == data["seat"] and mode in ("contribute", "report")
                               for k, mode in reports.ready(run))
                takeover = run.get("takeovers", {}).get(data["seat"])
                if takeover:
                    require(isinstance(takeover, dict) and seat["assignment"] == takeover["assignment"] and
                            ((destination and takeover["destination"] == destination) or
                             (not takeover["destination"] and any(i["id"] == takeover["id"] for i in inputs))) and
                            data["seat"] not in reports.held(run) and not any(o["seat"] == data["seat"] and
                            not o.get("resolution") for o in run["objections"]), "teamHeld")
                else:
                    require(ordinary, "teamHeld")
            pid = run["project"]
            marker = seat["assignment"]
            if not active and previous and previous != marker:
                require(any(s["id"] == data["seat"] and s["assignment"] == previous
                            for s in run.get("retired", [])), "wsIdentity")
                marker = previous
        project = connections.project_path(self.room, pid)
        require(project, "teamProject")
        home, origin = self.store.home.resolve(), project.resolve(strict=True)
        require(not home.is_relative_to(origin) and not origin.is_relative_to(home), "wsRoot")
        scope = api_access.scope(project)
        if "team" in data:
            require(scope == run["scope"], "teamProject")
        return project, digest([scope, files.identity(project), marker])

    def project(self, record, *, active=False, team=None):
        project, stamp = self.binding(record["binding"], active=active, team=team, previous=record.get("assignment"),
                                      destination=record["id"])
        require(stamp == record["scope"], "wsIdentity")
        files.names(record["paths"])
        return project

    def index(self, data):
        fields(data, "binding")
        project, _ = self.binding(data["binding"])
        options = list(connections.DEMO) if self.teams.demo else list(providers.profiles())
        policy = None
        if "team" in data["binding"]:
            b = data["binding"]
            team = self.teams.store.load(b["team"])
            run = next(r for r in team["runs"] if r["id"] == b["run"])
            options = [run["seats"][b["seat"]]["profile"]] if b["seat"] in run["seats"] else []
            if "mandate" in run:
                policy = dict(paths=run["mandate"]["paths"], tools=[])
                for op in TOOLS:
                    try:
                        team_mandate.permit_tool(run, b["seat"], op, policy["paths"], controller=self.teams.controller)
                        policy["tools"].append(op)
                    except (KeyError, ValueError):
                        pass
        cards = [connections.connection(k, project, demo=self.teams.demo) for k in options]
        return dict(enabled=work.enabled(), tools=sorted(TOOLS), cards=cards,
                    policy=policy, copies=self.store.index(data["binding"]))

    def _plan(self, data, key, *, inputs=()):
        fields(data, "binding paths write tools tests")
        require(work.enabled(), "wsDisabled")
        binding = data["binding"]
        team = self.teams.store.load(binding["team"]) if "team" in binding else None
        project, stamp = self.binding(binding, active=True, team=team, inputs=inputs)
        assignment = team["runs"][-1]["seats"][binding["seat"]]["assignment"] if team else None
        paths = files.names(data["paths"])
        write = files.names(data["write"], empty=True)
        permitted = data["tools"]
        require(set(write) <= set(paths) and type(permitted) is list and permitted and
                len(set(permitted)) == len(permitted) and set(permitted) <= TOOLS, "wsDenied")
        tests = data["tests"]
        if team and "mandate" in team["runs"][-1]:
            run = team["runs"][-1]
            require(set(paths) <= set(run["mandate"]["paths"]), "wsPaths")
            for name in permitted:
                scope = write if name in team_mandate.WRITE else paths
                team_mandate.permit_tool(run, binding["seat"], name, scope, controller=self.teams.controller)
            team_mandate.check_context(run, binding["seat"])
        profile = jobs.profile(paths, tests)
        require(not tests or "run_tests" in permitted, "wsTests")
        info, original = baseline(project, paths)
        return dict(id=key, binding=binding, assignment=assignment, scope=stamp, paths=paths, write=write, tools=sorted(permitted),
                    tests=tests, profile=profile, **info,
                    destination=str(self.store.path(key) / "tree"), source=str(project)), original, project

    def preflight(self, data):
        plan, _, _ = self._plan(data, uid())
        return dict(plan, token=self.teams._ticket("ws-create", (data, plan["id"], digest(plan))))

    def create(self, data, *, integration=None):
        fields(data, "token kind")
        args, key, fingerprint = self.teams._consume("ws-create", data["token"])
        with self.store.lock(key):
            inputs = integration[0].get("sources", []) if integration else []
            plan, original, project = self._plan(args, key, inputs=inputs)
            require(digest(plan) == fingerprint and plan["kind"] == data["kind"], "wsChanged")
            if plan["tests"]:
                team_operations.reserve_checks(self, plan, 2 if integration else 1, inputs=inputs)
            record = dict(plan, format=1, revision=1, created=int(time.time()), status="creating", current="V1",
                          versions={}, git=None, pending=None, events=[], receipts={}, transfers=[], artifacts=[],
                          checks=[], review=None, baseline=jobs.checks(original, plan["tests"]))
            record["baseline"].update(snapshot="V1", profile=record["profile"])
            self.store.path(key).mkdir(mode=0o700)
            self.store.stage(record, "V1", original)
            record["modes"] = {"V1": record["git_modes"]}
            if integration:
                record["integration"], merged = integration
                record["modes"]["V2"] = record["integration"].get("modes", {
                    p: record["git_modes"].get(p, "100644") for p in merged}) if record["kind"] == "git" else {}
                self.store.stage(record, "V2", merged)
                record["current"] = "V2"
                if "run_tests" in record["tools"]:
                    result = jobs.checks(merged, record["tests"], record["baseline"])
                    record["checks"].append(dict(id=uid(), snapshot="V2", actor="owner",
                                                 profile=record["profile"], **result))
                original = merged
            self.store.save(record, create=True)
            folder = self.store.folder(key) / "tree"
            try:
                if plan["kind"] == "git":
                    record["git"] = git.create(project, folder, "tablerond/copy-" + key, plan["base"], plan["repository"])
                else:
                    folder.mkdir(mode=0o700)
                record["identity"] = files.identity(folder)
                self.store.save(record)
                files.publish(folder, {}, original, uid())
                record["status"] = "open"
                self.store.verify(record, project)
            except (OSError, ValueError):
                record["status"] = "quarantined"
                self.store.save(record)
                raise
            self.store.save(record)
            b = record["binding"]
            if "team" in b:
                from .team_store import record as event
                with self.teams.store.transaction(b["team"]) as team:
                    run = next(r for r in team["runs"] if r["id"] == b["run"])
                    run.setdefault("copies", []).append(key)
                    takeover = run.get("takeovers", {}).get(b["seat"])
                    if takeover and not takeover["destination"] and inputs and any(
                            i["id"] == takeover["id"] and i["digest"] == takeover["version"] for i in inputs):
                        takeover["destination"] = key
                    event(team, "workspace", b["seat"], workspace=key)
                    self.teams.store.save(team)
            return dict(id=key, revision=record["revision"])

    def view(self, data):
        key = valid_id(data.get("id"))
        with self.store.lock(key):
            record = self.store.load(key)
            summary = {k: v for k, v in record.items() if k not in ("receipts", "git", "pending", "scope")}
            summary.update(pending=(record["pending"] or {}).get("action"), enabled=work.enabled(),
                           branch=(record["git"] or {}).get("branch"))
            snapshot = self.store.snapshot(record)
            summary["files"] = files.description(snapshot)
            summary["harnessChanges"] = jobs.changes(snapshot, record["baseline"])
            with self.teams.lock:
                # The operator may return after a normal allowance pause. Only
                # the issuing process still knows a live one-use proposal.
                for token, (expires, kind, value) in self.teams.pending.items():
                    if (kind == "ws-tool" and value[:2] == (key, record["revision"])
                            and expires > time.monotonic() and not value[-1].is_set()):
                        summary["approval"] = token
                        break
            if record["status"] == "open" and not record["pending"]:
                try:
                    self.store.verify(record, self.project(record))
                except (OSError, KeyError, ValueError):
                    summary["problem"] = "wsChanged"
            return summary

    @contextmanager
    def locked(self, data):
        with self.store.lock(data["id"]):
            record = self.store.load(data["id"])
            require(number(data["revision"]) and record["revision"] == data["revision"], "wsChanged")
            yield record

    @contextmanager
    def assignment(self, record):
        require(work.enabled() and not self.teams.closing.is_set(), "wsDisabled")
        binding = record["binding"]
        # Git plumbing and manifest scans may take seconds. Never hold the
        # scheduler lock during that work. Recheck authority after the scan.
        verified = self.store.verify(record, self.project(record))
        if "team" in binding:
            with self.teams.store.transaction(binding["team"]) as team:
                project = self.project(record, active=True, team=team)
                run = team["runs"][-1]
                require(record["id"] not in run.get("releasedCopies", []), "teamHeld")
                require(not any(s.get("workspace") == record["id"] for s in run["sources"]), "teamHeld")
                yield project, team, verified
        else:
            with self.room.chat_lock(binding["chat"]):
                yield self.project(record), None, verified

    def execute(self, data):
        call = tools.parse(data)
        with self.store.lock(data["id"]):
            record = self.store.load(data["id"])
            replay = tools.repeated(record, "owner", call)
            if replay:
                return replay
            require(number(data["revision"]) and record["revision"] == data["revision"], "wsChanged")
            with self.assignment(record) as (project, team, verified):
                return team_operations.execute(self, team, record, project, "owner", call, verified)

    def recover(self, data):
        fields(data, "id revision")
        with self.locked(data) as record:
            pending = record["pending"]
            require(pending and record["status"] == "open", "wsPending")
            project = self.project(record)
            with self.store.project_lock(project):
                if pending["kind"] == "turn":
                    with safeio.data_lock(self.store.folder(record["id"]) / "turn.lock", blocking=False):
                        self.store.finish(record, "interrupted", dict(snapshot=record["current"]))
                elif pending["kind"] == "tool":
                    # Never replay a job after an unknown outcome.
                    self.store.finish(record, "interrupted", dict(snapshot=record["current"]))
                else:
                    self.store.reconcile(record, project)
            return dict(id=record["id"], status=record["status"], current=record["current"])

    def artifact(self, data):
        key, ident = valid_id(data.get("id")), valid_id(data.get("artifact"))
        with self.store.lock(key):
            record = self.store.load(key)
            item = next((a for a in record["artifacts"] if a["id"] == ident), None)
            require(item, "wsIntegrity")
            return jobs.read(self.store.folder(key), item)

    def inspect_artifact(self, data):
        fields(data, "id revision artifact", "other")
        with self.locked(data) as record:
            def verified(key):
                item = next((a for a in record["artifacts"] if a["id"] == valid_id(key)), None)
                require(item, "wsIntegrity")
                snapshot = self.store.snapshot(record, item["snapshot"])
                require(jobs.read(self.store.folder(record["id"]), item) == jobs.archive(snapshot), "wsIntegrity")
                return item, files.description(snapshot)

            item, manifest = verified(data["artifact"])
            result = dict(item=item, files=manifest)
            if data.get("other"):
                other, before = verified(data["other"])
                result.update(other=other, before=before, changed=files.changed(before, manifest))
            else:
                result["token"] = self.teams._ticket("artifact", (data, digest(item)))
            return result

    def decide_artifact(self, data):
        fields(data, "token action", "reason")
        request, expected = self.teams._consume("artifact", data["token"])
        with self.locked(request) as record:
            item = next((a for a in record["artifacts"] if a["id"] == request["artifact"]), None)
            require(item and expected == digest(item), "wsChanged")
            folder = self.store.folder(record["id"])
            jobs.read(folder, item)
            if data["action"] == "folder":
                jobs.open_directory(folder)
                return dict(opened=True)
            require(data["action"] in ("accept", "reject") and not record["pending"], "teamDecision")
            item.update(accepted=data["action"] == "accept", retained=True)
            item.setdefault("decisions", []).append(dict(actor="owner", created=int(time.time()),
                action=data["action"], sha256=item["sha256"], reason=reports.text(data.get("reason"), 2000)))
            record["revision"] += 1
            self.store.save(record)
            return dict(revision=record["revision"], accepted=item["accepted"])
