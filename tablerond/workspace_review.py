"""Fresh, paged owner comparisons, Team review inputs and explicit disposition."""
from __future__ import annotations

import os

from . import (safeio, team_connections, team_protocol, team_tools, workspace_files as files,
               workspace_git as git, workspace_jobs as jobs, workspace_tools as tools)
from .team_policy import require
from .team_store import digest, record as event, uid
from . import team_mandate, team_reports

ACTIONS = ("compare", "apply", "keep", "export", "drop", "submit", "withdraw", "check", "offer", "handback", "verifySuite")


def source(record, original, snapshot):
    # Every reviewer receives exactly the same complete, immutable input, including deletions.
    evidence = next((e for e in reversed(record["checks"]) if e["snapshot"] == record["current"]), None)
    value = dict(workspace=record["id"], snapshot=record["current"], base=record["base"],
                 modes=record["modes"][record["current"]], manifest=files.description(snapshot),
                 before=files.contents(original), after=files.contents(snapshot), tests=record["tests"],
                 baseline=record["baseline"], result=evidence,
                 **({"harnessReview": record["harnessReview"]} if record.get("harnessReview", {}).get("version") == digest(snapshot) else {}))
    text = team_protocol.encode(value)
    require(len(text.encode()) <= team_connections.MAX_INPUT // 2, "teamContext")
    return dict(name=record["binding"]["seat"] + " · " + record["current"], category="derived", text=text,
                workspace=record["id"], version=digest(value), paths=record["paths"],
                ownerAuthored=bool(record.get("integration")) or any(e["actor"] == "owner" and
                    e["before"] != e["after"] for e in record["events"]))


def team_state(ws, team, record, action, original, snapshot):
    if not team:
        require(action not in ("submit", "withdraw", "offer", "handback"), "teamDecision")
        return None
    b = record["binding"]
    run = next(r for r in team["runs"] if r["id"] == b["run"])
    item = next((s for s in run["sources"] if s.get("workspace") == record["id"]), None)
    if action in ("apply", "keep", "export"):
        expected = source(record, original, snapshot)
        if item and "ownerAuthored" not in item:
            expected.pop("ownerAuthored")
            expected.pop("paths")
        require(run["status"] == "accepted" and item == expected, "wsAcceptance")
    if action == "drop" and item:
        require(run["status"] in ("accepted", "stopped"), "teamHeld")
    if action in ("submit", "withdraw", "offer", "handback"):
        require(not team_mandate.parallel_writes(run), "teamBusy")
        require(ws.teams._controls(run) and run is team["runs"][-1] and not run["active"]
                and run["status"] == "ready" and b["seat"] not in run["frozen"], "teamPaused")
        if action != "withdraw" and run.get("mandate"):
            require(set(record["paths"]) <= set(run["mandate"]["paths"]), "wsPaths")
        if action in ("offer", "handback"):
            require(not any(s.get("workspace") for s in run["sources"]), "teamHeld")
            require(not item and record["status"] == "open", "teamHeld")
            ws.project(record, active=True, team=team)
        elif action == "submit":
            ws.project(record, active=True, team=team)
            if run.get("candidatesByCopy"):
                choice = run.get("selection", {})
                selected = choice.get("key")
                inputs = record.get("integration", {}).get("sources", [])
                require(selected and ((selected == record["id"] and choice["version"] == digest(snapshot))
                        or any(source["id"] == selected and source["digest"] == choice["version"] for source in inputs)),
                        "wsSelection")
            require(not item and not any(s.get("workspace") for s in run["sources"]), "teamHeld")
            addition = source(record, original, snapshot)
            team_reports.start_delivery(dict(run, sources=run["sources"]+[addition]), "preview")
            if record["tests"]:
                latest = next((c for c in reversed(record["checks"]) if c["snapshot"] == record["current"]), None)
                require(latest and latest["profile"] == record["profile"] and latest["status"] == "pass",
                        "wsRequiredChecks")
            if jobs.changes(snapshot, record["baseline"]):
                require(record.get("harnessReview", {}).get("version") == digest(snapshot), "wsHarnessReview")
            require(sum(len(s["text"].encode()) for s in run["sources"] + [addition])
                    <= team_connections.MAX_INPUT * 2 // 3, "teamContext")
        else:
            require(item, "teamHeld")
    return dict(revision=team["revision"], accepted=run["status"] == "accepted", attached=bool(item))


def diff(old, new, first, last):
    return team_tools.comparison(old.keys() | new.keys(), files.contents(old), files.contents(new), first, last)


def plan(ws, record, data, project, team, offset=0):
    action = data["action"]
    require(action in ACTIONS, "teamDecision")
    if record["status"] == "applied":
        require(action in ("drop", "compare", "export"), "wsClosed")
        folder, snapshot = ws.store.verify(dict(record, status="open"), project)
    else:
        folder, snapshot = ws.store.verify(record, project)
    original = ws.store.snapshot(record, "V1")
    changed = files.changed(original, snapshot)
    modes = record["modes"][record["current"]]
    changed = sorted(set(changed) | set(files.changed(record["git_modes"], modes)))
    paths = files.names(data["paths"]) if "paths" in data else changed
    require("paths" not in data or (action in ("apply", "check") and set(paths) <= set(changed)), "wsPaths")
    require(action not in ("keep", "apply") or paths, "wsUnchanged")
    state = team_state(ws, team, record, action, original, snapshot)
    target = project
    present, projected = {}, {}
    diverged, conflicts = [], []
    head = None
    if action == "export":
        target = project.with_name(project.name + "-tablerond-" + record["id"])
        require(not os.path.lexists(target), "wsConflict")
    if action == "keep":
        require(record["kind"] == "git", "wsGit")
    if action in ("apply", "keep", "check"):
        require(git.kind(project) == record["kind"], "wsChanged")
        if record["kind"] == "git":
            head = git.head(project)
            require(head == record["base"], "wsChanged")
    if action in ("apply", "check"):
        present = files.manifest(project, record["paths"])
        projected = dict(present)
        base = files.contents(original)
        for path in record.get("crlf", []):
            base[path] = base[path].replace("\n", "\r\n")
        diverged = files.changed(base, files.contents(present))
        if os.name != "nt":
            diverged = sorted(set(diverged) | {p for p in original.keys() & present.keys()
                              if bool(original[p]["mode"] & 0o111) != bool(present[p]["mode"] & 0o111)})
        conflicts = sorted(set(paths) & set(diverged))
        for name in paths:
            if name in snapshot:
                mode = present.get(name, snapshot[name])["mode"]
                if os.name != "nt" and bool(mode & 0o111) != bool(snapshot[name]["mode"] & 0o111):
                    mode = (mode & ~0o111) | (snapshot[name]["mode"] & 0o111)
                text = snapshot[name]["text"]
                if name in record.get("crlf", []) and "\r" not in text:
                    text = text.replace("\n", "\r\n")
                projected[name] = dict(text=text, mode=mode)
            else:
                projected.pop(name, None)
        team_tools.validate(files.contents(projected))
        if team and action == "apply":
            expected = files.contents(snapshot)
            for path in record.get("crlf", []):
                if path in expected and "\r" not in expected[path]:
                    expected[path] = expected[path].replace("\n", "\r\n")
            require(files.contents(projected) == expected and not diverged and set(paths) == set(changed), "wsAcceptance")
            if record["tests"] and expected != files.contents(snapshot):
                proof = record.get("projection", {})
                require(proof.get("digest") == digest(projected) and proof.get("status") == "pass"
                        and proof.get("profile") == record["profile"], "wsRequiredChecks")
        require(action != "apply" or conflicts or files.changed(present, projected), "wsUnchanged")
    elif action == "export":
        projected = snapshot
    result = dict(action=action, current=record["current"], version=digest(snapshot), changed=changed,
                  paths=paths, ownerChanges=diverged, conflicts=conflicts, owner=digest(present),
                  projected=digest(projected), harness=jobs.changes(snapshot, record["baseline"]),
                  destination=str(target) if action in ("apply", "export", "check") else str(folder),
                  branch=(record["git"] or {}).get("branch"), head=head, team=state)
    if action == "verifySuite":
        require(result["harness"] and record["status"] == "open" and not (state and state["attached"]), "teamHeld")
    if action == "check":
        require("run_tests" in record["tools"], "wsDenied")
    if action in ("apply", "export", "keep", "check") and "run_tests" in record["tools"]:
        require(record["profile"] == jobs.profile(record["paths"], record["tests"]), "wsTests")
        # Show what will be checked. Starting a new job still requires an owner decision.
        result["matches"] = action not in ("apply", "check") or files.contents(snapshot) == files.contents(projected)
        if record.get("projection", {}).get("digest") == result["projected"]:
            result["checks"] = record["projection"]

    def comparison():
        for path in changed:
            if record["kind"] == "git":
                before, after = record["git_modes"].get(path), modes.get(path)
            else:
                before = oct(original[path]["mode"]) if path in original else None
                after = oct(snapshot[path]["mode"]) if path in snapshot else None
            if before != after:
                yield f"mode {path} {before or '-'} -> {after or '-'}\n"
        yield from diff(original, snapshot, "V1", record["current"])
        if action in ("apply", "check"):
            for path in paths:
                if path in projected and path in present and projected[path]["mode"] != present[path]["mode"]:
                    yield f"mode {path} {oct(present[path]['mode'])} -> {oct(projected[path]['mode'])}\n"
            yield from diff(original, present, "V1", "owner")
            yield from diff(present, projected, "owner", "projected")
        elif action == "export":
            yield from diff({}, projected, "empty", "export")

    page = team_tools.page(comparison(), dict(offset=offset))
    return result, page, (folder, snapshot, original, target, present, projected)


def team_state_snapshot(ws, record):
    binding = record["binding"]
    return ws.teams.store.load(binding["team"]) if "team" in binding else None


def review(ws, data):
    if "cursor" in data:
        team_protocol.fields(data, "cursor")
        data, fingerprint, offset = ws.teams._consume("ws-page", data["cursor"])
    else:
        team_protocol.fields(data, "id revision action", "paths")
        fingerprint, offset = None, 0
    with ws.locked(data) as record:
        team = team_state_snapshot(ws, record)
        project = ws.project(record, team=team)
        result, page, _ = plan(ws, record, data, project, team, offset)
        current = digest(result)
        require(not fingerprint or fingerprint == current, "wsChanged")
        if page["next"] is not None:
            result["cursor"] = ws.teams._ticket("ws-page", (data, current, page["next"]))
        elif data["action"] != "compare" and not result["conflicts"]:
            result["token"] = ws.teams._ticket("ws-decide", (data, current))
        return dict(result, page=page)


def dispose(folder, snapshot, record, project, commit=None):
    """Remove only registered files. Unknown children prevent removing even an empty directory."""
    files.verify(folder, snapshot, git=bool(record["git"]), allowed=record["paths"])
    for name in snapshot:
        files.remove(folder, name, snapshot[name])
    parents = {p for name in record["paths"] for p in (folder / name).parents if p != folder and p.is_relative_to(folder)}
    for parent in sorted(parents, key=lambda p: len(p.parts), reverse=True):
        if parent.exists():
            safeio.directory(parent, root=folder).rmdir()
    if record["git"]:
        require(list(folder.iterdir()) == [folder / ".git"], "wsConflict")
        git.remove(project, folder, record["git"], commit or record["base"], kept=bool(commit))
    else:
        folder.rmdir()


def decide(ws, data):
    team_protocol.fields(data, "token", "reason")
    args, fingerprint = ws.teams._consume("ws-decide", data["token"])
    action = args["action"]
    with ws.locked(args) as record:
        team = team_state_snapshot(ws, record)
        project = ws.project(record, team=team)
        with ws.store.project_lock(project):
            result, _, values = plan(ws, record, args, project, team)
            require(digest(result) == fingerprint and not result["conflicts"], "wsChanged")
            folder, snapshot, original, target, present, projected = values
            pending = tools.intent(record, action, "owner", uid(), fingerprint, action, result["paths"])
            if action == "apply":
                paths = result["paths"]
                old = {p: present[p] for p in paths if p in present}
                new = {p: projected[p] for p in paths if p in projected}
                pending.update(identity=files.identity(project), old=old, new=new, projected=digest(projected))
                tools.publish(ws.store, record, project, project, old, new, pending)
                return dict(status=record["status"], paths=paths)

            outcome = dict(snapshot=record["current"], action=action)
            if action == "verifySuite":
                reason = team_reports.text(data.get("reason"), 2000)
                record["harnessReview"] = dict(version=digest(snapshot), actor="owner", reason=reason,
                                               changes=result["harness"], suite=digest(record["tests"]))
                record.setdefault("suiteHistory", []).append(record["harnessReview"])
                record["pending"] = pending
                record["revision"] += 1
            elif action == "check":
                from .work import enabled
                require(enabled(), "wsDisabled")
                from .team_operations import reserve_checks
                reserve_checks(ws, record, 1, projection=True)
                pending["kind"] = "tool"
                ws.store.begin(record, pending)
                record["projection"] = dict(digest=result["projected"], profile=record["profile"],
                                             **jobs.checks(projected, record["tests"], record["baseline"]))
                outcome["checks"] = record["projection"]
            elif action in ("submit", "withdraw", "offer", "handback"):
                from .team_reports import invalidate
                run = team["runs"][-1]
                if action in ("offer", "handback"):
                    candidate = dict(workspace=record["id"], seat=record["binding"]["seat"],
                        assignment=record["assignment"], base=record["base"], snapshot=record["current"],
                        version=digest(snapshot), profile=record["profile"], paths=record["paths"],
                        baseline=record["baseline"], result=next((x for x in reversed(record["checks"])
                        if x["snapshot"] == record["current"]), None), changes=files.changed(original, snapshot),
                        artifacts=[a for a in record["artifacts"] if a["snapshot"] == record["current"]])
                    run.setdefault("candidatesByCopy", {})[record["id"]] = candidate
                    run.setdefault("comparisonHistory", []).append(candidate)
                    run.pop("selection", None)
                    if action == "handback":
                        run.setdefault("releasedCopies", []).append(record["id"])
                    outcome["candidate"] = candidate
                elif action == "submit":
                    run["sources"].append(source(record, original, snapshot))
                    run.get("takeovers", {}).pop(record["binding"]["seat"], None)
                    run["derived"] = True
                else:
                    run["sources"] = [s for s in run["sources"] if s.get("workspace") != record["id"]]
                if action in ("submit", "withdraw"):
                    invalidate(run, list(run["seats"]))
                with ws.teams.store.transaction(team["id"], team["revision"]):
                    require(ws.teams._controls(run), "teamController")
                    event(team, action, workspace=record["id"], snapshot=record["current"])
                    ws.teams.store.save(team)
                record["pending"] = pending
                record["revision"] += 1
            else:
                ws.store.begin(record, pending)
                try:
                    if action == "export":
                        target.mkdir(mode=0o700)
                        files.publish(target, {}, snapshot, pending["id"])
                        files.verify(target, snapshot)
                        outcome["destination"] = str(target)
                    else:
                        commit = None
                        if action == "keep":
                            commit = git.keep(project, folder, record, original, snapshot, folder.parent / "index")
                            outcome.update(branch=record["git"]["branch"], commit=commit)
                        dispose(folder, snapshot, record, project, commit)
                        record["status"] = "kept" if commit else "dropped"
                except (ValueError, OSError):
                    record["status"] = "quarantined"
                    ws.store.save(record)
                    raise
                record["transfers"].append(outcome)
            ws.store.finish(record, "completed", outcome)
            return dict(outcome, status=record["status"])
