"""Validated owner checkpoints and inactive, portable team templates."""
from __future__ import annotations

import shutil
import time

from . import safeio, team_archive, team_mandate, team_protocol as protocol, team_reports as reports
from .team_policy import GRADES, number, require
from .team_store import digest, record, uid, valid_id


def prepare(teams, data):
    """Gather files before the team transaction. Installation checks the exact same revision."""
    from .workspaces import Workspaces
    team = teams.store.load(data["id"])
    run = team["runs"][-1]
    require(number(data["revision"]) and team["revision"] == data["revision"] and
            teams._controls(run) and not run["active"] and not team_mandate.parallel_writes(run), "teamStale")
    require(run["status"] not in reports.FINAL, "teamClosed")
    ws = Workspaces(teams)
    request = dict(id=team["id"], run=run["id"], revision=data["revision"], sections=list(team_archive.SECTIONS))
    return ws, team_archive.capture(ws, request, milestone=True)


def install(team, plan, reason):
    if not plan:
        return
    ws, data = plan
    run = team["runs"][-1]
    chunks = [data, *data.get("more", [])]
    group = uid()
    for index, chunk in enumerate(chunks, 1):
        value = team_archive.verify(chunk["content"])
        require(value["team"] == team["id"] and value["run"] == run["id"], "teamStale")
        result = team_archive.save(ws, team_archive.subset(chunk, "content fingerprint"))
        run.setdefault("checkpoints", []).append(dict(id=result["id"], reason=reason, revision=value["revision"],
            group=group, part=index, total=len(chunks), created=int(time.time()), status="verified",
            version=reports.candidate(run), fingerprint=chunk["fingerprint"]))


def overview(teams, run):
    from .workspaces import Workspaces
    ws = Workspaces(teams)
    items = []
    for checkpoint in run.get("checkpoints", []):
        try:
            raw = safeio.read_bytes(team_archive.path(ws, checkpoint["id"]), team_archive.MAX, root=ws.store.home)
            valid = (team_archive.files.fingerprint(raw) == checkpoint["fingerprint"] and
                     team_archive.verify(raw.decode())["run"] == run["id"])
        except (ValueError, KeyError, TypeError, OSError):
            valid = False
        items.append(dict(id=checkpoint["id"], status="verified" if valid else "damaged"))
    return dict(checkpoints=items, free=shutil.disk_usage(teams.store.root).free,
                interrupted=[a["id"] for a in run["attempts"] if a["status"] in ("interrupted", "active")],
                unsettled=[a["id"] for a in run["attempts"] if a.get("usage", {}).get("unknown")],
                holds=sorted(reports.held(run)), signals=run.get("signals", {}))


def template(ws, data):
    """Read an inert import into an *unsaved* form. Every profile must be selected afresh."""
    protocol.fields(data, "id")
    raw = safeio.read_bytes(team_archive.path(ws, valid_id(data["id"])), team_archive.MAX, root=ws.store.home)
    value = team_archive.verify(raw.decode())
    sections = value["sections"]
    require(type(sections.get("roster")) is list and sections["roster"] and
            type(sections.get("brief")) is dict, "archiveInvalid")
    brief = sections["brief"]
    # Index once. Untrusted chains must not cause repeated scans before grade checks.
    children, seen = {}, {"owner"}
    for person in sections["roster"]:
        require(type(person) is dict and {"id", "parent", "grade"} <= person.keys(), "archiveInvalid")
        key, parent = protocol.identifier(person["id"]), protocol.identifier(person["parent"])
        require(key not in seen and person["grade"] in (*GRADES, "auditor", "expert"), "archiveInvalid")
        seen.add(key)
        children.setdefault(parent, []).append(person)
    old = sorted(children.get("owner", []), key=lambda s: s["grade"] != "architect")
    for person in old:
        old.extend(children.get(person["id"], ()))
    require(len(old) == len(seen) - 1, "archiveInvalid")
    lookup = {s["id"]: f"S{i+1}" for i, s in enumerate(old)}
    lookup["owner"] = "owner"
    members = [dict(grade=s["grade"], specialty=s.get("specialty", ""), parent=lookup[s["parent"]],
                    profile="choose-again") for s in old]
    reports.roster(members)
    require(type(brief.get("criteria")) is dict and 1 <= len(brief["criteria"]) <= 20 and
            set(brief["criteria"]) == {f"C{i+1}" for i in range(len(brief["criteria"]))}, "archiveInvalid")
    criteria = [reports.text(brief["criteria"][f"C{i+1}"], 800) for i in range(len(brief["criteria"]))]
    return dict(name=reports.text(value["name"], 80), roster=[dict(s, profile="", task=reports.text(
        old[i].get("task", ""), 2000, optional=True)) for i, s in enumerate(members)],
        objective=reports.text(brief["objective"], 12000), exclusions=reports.text(
            brief.get("exclusions", ""), optional=True), criteria=criteria, fingerprint=digest(value))


def purge_preview(ws, data):
    protocol.fields(data, "id")
    key = valid_id(data["id"])
    raw = safeio.read_bytes(team_archive.path(ws, key), team_archive.MAX, root=ws.store.home)
    value = team_archive.verify(raw.decode())
    managed = False
    if ws.teams.store.path(value["team"]).exists():
        team = ws.teams.store.load(value["team"])
        managed = any(item["id"] == key for run in team["runs"] for item in run.get("checkpoints", []))
    require(not managed, "teamRetained")
    return dict(name=value["name"], sections=list(value["sections"]), size=len(raw),
                token=ws.teams._ticket("archive-remove", (key, digest(value))))


def purge(ws, data):
    protocol.fields(data, "token")
    key, expected = ws.teams._consume("archive-remove", data["token"])
    path = team_archive.path(ws, key)
    with safeio.data_lock(path.with_suffix(".lock")):
        raw = safeio.read_bytes(path, team_archive.MAX, root=ws.store.home)
        require(digest(team_archive.verify(raw.decode())) == expected, "teamStale")
        # A local tombstone prevents silently re-importing the same removed archive.
        tombstone = path.parent / (expected + ".deleted")
        if not tombstone.exists():
            safeio.write_bytes(tombstone, b"1", root=ws.store.home, replace=False)
        path.unlink()
    return dict(removed=True)


def migrate(ws, data):
    """A separate copy is the only migration target. Rebuild and compare every snapshot first."""
    protocol.fields(data, "id fingerprint")
    result = team_archive.inspect(ws, dict(id=data["id"], test=True))
    require(result["fingerprint"] == data["fingerprint"], "archiveInvalid")
    archive = team_archive.verify(result["content"])
    converted = team_archive.pack(archive)
    require(team_archive.verify(converted) == archive, "archiveInvalid")
    return team_archive.restore(ws, dict(content=converted, fingerprint=team_archive.files.fingerprint(converted.encode())))


def record_recovery(team, run, info):
    run["recoveryCheck"] = info
    run["exceptions"] = []
    run["guard"] = uid()
    record(team, "recover", interrupted=info["interrupted"], unresolved=info["unsettled"])
