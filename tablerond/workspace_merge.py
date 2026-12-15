"""Build a new, owner-selected candidate from registered immutable versions."""
from __future__ import annotations

from contextlib import ExitStack

from . import team_protocol, team_reports, team_tools, workspace_files as files
from .team_policy import require
from .team_store import digest, uid, valid_id
from .workspace_store import lock_order


def collect(ws, data, key):
    team_protocol.fields(data, "binding inputs reason")
    reason = team_reports.text(data["reason"], 2000)
    inputs = data["inputs"]
    require(type(inputs) is list and 1 <= len(inputs) <= 8, "wsVersion")
    for item in inputs:
        team_protocol.fields(item, "id version")
        valid_id(item["id"])
    ids = {i["id"] for i in inputs}
    require(len(ids) == len(inputs), "wsDuplicate")
    b = data["binding"]
    project, _ = ws.binding(b, active=True)
    candidates, changes, conflicts, paths, writable = [], {}, set(), set(), set()
    allowed, checks = None, []
    modes = {}
    with ExitStack() as stack:
        # All multi-copy operations use a deterministic order. Never acquire a second
        # filesystem lock for the same record, even when two snapshots are identical.
        for ident in sorted(ids, key=lock_order):
            stack.enter_context(ws.store.lock(ident))
        for item in inputs:
            record = ws.store.load(item["id"])
            source = record["binding"]
            require(source == b or ("team" in b and source.get("team") == b["team"]
                    and source["run"] == b["run"]), "wsDenied")
            require(ws.project(record) == project and not record["pending"]
                    and record["status"] in ("open", "applied", "dropped", "kept"), "wsClosed")
            if record["status"] == "open":
                ws.store.verify(record, project)
            if "team" in b:
                team = ws.teams.store.load(b["team"])
                require(source["seat"] not in team_reports.held(team["runs"][-1]), "teamPaused")
            base = ws.store.snapshot(record, "V1")
            value = ws.store.snapshot(record, item["version"])
            paths.update(record["paths"])
            writable.update(record["write"])
            allowed = set(record["tools"]) if allowed is None else allowed.intersection(record["tools"])
            for test in record["tests"]:
                if test not in checks:
                    checks.append(test)
            for path in files.changed(base, value):
                mode = record["modes"][item["version"]].get(path)
                if path in changes and (changes[path] != value.get(path) or modes.get(path) != mode):
                    conflicts.add(path)
                changes[path] = value.get(path)
                if mode:
                    modes[path] = mode
            evidence = next((e for e in reversed(record["checks"]) if e["snapshot"] == item["version"]), None)
            candidates.append(dict(**item, revision=record["revision"], digest=digest(value), original=record["base"],
                                   paths=record["paths"], manifest=base, profile=record["profile"],
                                   evidence=record["baseline"] if item["version"] == "V1" else evidence))
    require(allowed, "wsDenied")
    options = dict(binding=b, paths=sorted(paths), write=sorted(writable), tools=sorted(allowed), tests=checks)
    plan, old, _ = ws._plan(options, key)
    for candidate in candidates:
        if plan["kind"] == "git":
            require(candidate["original"] == plan["base"], "wsChanged")
        require(candidate.pop("manifest") == {p: old[p] for p in candidate["paths"] if p in old}, "wsChanged")
    merged = dict(old)
    for path, item in changes.items():
        if item is None:
            merged.pop(path, None)
        else:
            merged[path] = item
    team_tools.validate(files.contents(merged))
    result = dict(plan=plan, sources=candidates, reason=reason, conflicts=sorted(conflicts), changes=sorted(changes),
                  modes={p: modes.get(p, plan["git_modes"].get(p, "100644")) for p in merged} if plan["git_modes"] or modes else {},
                  result=files.description(merged), equivalentChecks=len({c["profile"] for c in candidates}) == 1)
    return result, options, old, merged


def preview(ws, data):
    if "cursor" in data:
        team_protocol.fields(data, "cursor")
        data, key, fingerprint, offset = ws.teams._consume("ws-merge-page", data["cursor"])
    else:
        key, fingerprint, offset = uid(), None, 0
    result, _, base, combined = collect(ws, data, key)
    current = digest(result)
    require(fingerprint is None or fingerprint == current, "wsChanged")
    chunks = team_tools.comparison(base.keys() | combined.keys(), files.contents(base), files.contents(combined),
                                   "V1", "candidate")
    page = team_tools.page(chunks, dict(offset=offset))
    if not result["conflicts"]:
        if page["next"] is not None:
            result["cursor"] = ws.teams._ticket("ws-merge-page", (data, key, current, page["next"]))
        else:
            result["token"] = ws.teams._ticket("ws-merge", (data, key, current))
    return dict(result, page=page)


def create(ws, data):
    team_protocol.fields(data, "token")
    inputs, key, fingerprint = ws.teams._consume("ws-merge", data["token"])
    result, options, old, merged = collect(ws, inputs, key)
    require(digest(result) == fingerprint and not result["conflicts"], "wsChanged")
    plan = result["plan"]
    token = ws.teams._ticket("ws-create", (options, key, digest(plan)))
    provenance = dict(sources=result["sources"], reason=result["reason"], modes=result["modes"])
    return ws.create(dict(token=token, kind=plan["kind"]), integration=(provenance, merged))
