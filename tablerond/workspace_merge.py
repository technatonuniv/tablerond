"""Build a new, owner-selected candidate from registered immutable versions."""
from __future__ import annotations

from contextlib import ExitStack

from . import team_protocol, team_reports, team_tools, workspace_files as files
from .team_policy import require
from .team_store import digest, uid, valid_id
from .workspace_store import lock_order


def collect(ws, data, key):
    team_protocol.fields(data, "binding inputs reason", "resolutions")
    resolutions = data.get("resolutions", {})
    require(type(resolutions) is dict, "wsVersion")
    variants = {}
    reason = team_reports.text(data["reason"], 2000)
    inputs = data["inputs"]
    require(type(inputs) is list and 1 <= len(inputs) <= 8, "wsVersion")
    for item in inputs:
        team_protocol.fields(item, "id version")
        valid_id(item["id"])
    ids = {i["id"] for i in inputs}
    require(len(ids) == len(inputs), "wsDuplicate")
    b = data["binding"]
    project, _ = ws.binding(b, active=True, inputs=inputs)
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
                run = team["runs"][-1]
                require(source["seat"] not in team_reports.held(run), "teamPaused")
                if run.get("candidatesByCopy") and item["id"] in run["candidatesByCopy"]:
                    choice = run.get("selection", {})
                    if run.get("mandate", {}).get("comparisons"):
                        require(choice.get("key") == item["id"] and
                                choice["version"] == record["versions"].get(item["version"]), "wsSelection")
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
                variants.setdefault(path, {})[item["id"]] = (value.get(path), mode)
            evidence = next((e for e in reversed(record["checks"]) if e["snapshot"] == item["version"]), None)
            candidates.append(dict(**item, revision=record["revision"], digest=digest(value), original=record["base"],
                                   paths=record["paths"], manifest=base, profile=record["profile"],
                                   evidence=record["baseline"] if item["version"] == "V1" else evidence))
    choices = {}
    for path, values in variants.items():
        winner = next(iter(values))
        if any(v != values[winner] for v in values.values()):
            choices[path] = {k: dict(digest=digest(v), deleted=v[0] is None) for k, v in values.items()}
            if path not in resolutions:
                conflicts.add(path)
                continue
            decision = resolutions[path]
            team_protocol.fields(decision, "id digest")
            winner = valid_id(decision["id"])
            require(winner in values and digest(values[winner]) == decision["digest"], "wsChanged")
        changes[path], mode = values[winner]
        if mode:
            modes[path] = mode
    require(resolutions.keys() <= choices.keys(), "wsChanged")
    require(allowed, "wsDenied")
    options = dict(binding=b, paths=sorted(paths), write=sorted(writable), tools=sorted(allowed), tests=checks)
    plan, old, _ = ws._plan(options, key, inputs=candidates)
    if "team" in b:
        selected = run.get("takeovers", {}).get(b["seat"])
        if selected:
            require(selected["id"] in ids and all(c["digest"] == selected["version"]
                    for c in candidates if c["id"] == selected["id"]), "wsSelection")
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
                  choices=choices, resolutions=resolutions,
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
    if "team" in options["binding"]:
        from . import team_continuity
        b = options["binding"]
        team = ws.teams.store.load(b["team"])
        checkpoint = team_continuity.prepare(ws.teams, team)
        with ws.teams.store.transaction(team["id"], team["revision"]) as current:
            team_continuity.install(current, checkpoint, "integration")
            team_continuity.record(current, "integration", workspace=key, inputs=inputs["inputs"])
            ws.teams.store.save(current)
    token = ws.teams._ticket("ws-create", (options, key, digest(plan)))
    provenance = dict(sources=result["sources"], reason=result["reason"], modes=result["modes"],
                      resolutions=result["resolutions"])
    return ws.create(dict(token=token, kind=plan["kind"]), integration=(provenance, merged))
