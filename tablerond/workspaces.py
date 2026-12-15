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

    def binding(self, data, *, active=False, team=None, previous=None):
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
            require(run and data["seat"] in run["seats"], "teamRoster")
            seat = run["seats"][data["seat"]]
            require(seat["grade"] in GRADES, "teamRoster")
            if active:
                require(run is team["runs"][-1] and self.teams._controls(run) and not run["active"]
                        and run["status"] == "ready" and data["seat"] not in run["frozen"], "teamPaused")
                require(any(k == data["seat"] and mode in ("contribute", "report")
                            for k, mode in reports.ready(run)), "teamHeld")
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
        project, stamp = self.binding(record["binding"], active=active, team=team, previous=record.get("assignment"))
        require(stamp == record["scope"], "wsIdentity")
        files.names(record["paths"])
        return project

    def index(self, data):
        fields(data, "binding")
        project, _ = self.binding(data["binding"])
        options = list(connections.DEMO) if self.teams.demo else list(providers.profiles())
        if "team" in data["binding"]:
            b = data["binding"]
            team = self.teams.store.load(b["team"])
            run = next(r for r in team["runs"] if r["id"] == b["run"])
            options = [run["seats"][b["seat"]]["profile"]]
        cards = [connections.connection(k, project, demo=self.teams.demo) for k in options]
        return dict(enabled=work.enabled(), tools=sorted(TOOLS), cards=cards,
                    copies=self.store.index(data["binding"]))

    def _plan(self, data, key):
        fields(data, "binding paths write tools tests")
        require(work.enabled(), "wsDisabled")
        binding = data["binding"]
        team = self.teams.store.load(binding["team"]) if "team" in binding else None
        project, stamp = self.binding(binding, active=True, team=team)
        assignment = team["runs"][-1]["seats"][binding["seat"]]["assignment"] if team else None
        paths = files.names(data["paths"])
        write = files.names(data["write"], empty=True)
        permitted = data["tools"]
        require(set(write) <= set(paths) and type(permitted) is list and permitted and
                len(set(permitted)) == len(permitted) and set(permitted) <= TOOLS, "wsDenied")
        tests = data["tests"]
        profile = jobs.profile(paths, tests)
        require(not tests or "run_tests" in permitted, "wsTests")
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
        return dict(id=key, binding=binding, assignment=assignment, scope=stamp, paths=paths, write=write, tools=sorted(permitted),
                    tests=tests, profile=profile, kind=kind, base=base, git_modes=modes, repository=repository,
                    manifest=files.description(original), owner=digest(current),
                    crlf=endings, excluded=sorted(set(files.changed(files.contents(original), files.contents(current))) - set(endings)),
                    destination=str(self.store.path(key) / "tree"), source=str(project)), original, project

    def preflight(self, data):
        plan, _, _ = self._plan(data, uid())
        return dict(plan, token=self.teams._ticket("ws-create", (data, plan["id"], digest(plan))))

    def create(self, data, *, integration=None):
        fields(data, "token kind")
        args, key, fingerprint = self.teams._consume("ws-create", data["token"])
        with self.store.lock(key):
            plan, original, project = self._plan(args, key)
            require(digest(plan) == fingerprint and plan["kind"] == data["kind"], "wsChanged")
            record = dict(plan, format=1, revision=1, created=int(time.time()), status="creating", current="V1",
                          versions={}, git=None, pending=None, events=[], receipts={}, transfers=[], artifacts=[],
                          checks=[], review=None, baseline=jobs.checks(original, plan["tests"]))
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
            with self.assignment(record) as (project, _, verified):
                return tools.execute(self.store, record, project, "owner", call, verified)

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
