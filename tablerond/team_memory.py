"""Explicitly scoped owner memory. No transcript mining, model calls or cross-project recall."""
from __future__ import annotations

import time

from . import team_reports as reports
from .team_policy import number, require
from .team_protocol import fields
from .team_store import digest, record, uid, valid_id

KINDS = ("decision", "fact", "hypothesis", "failure", "skill", "issue")
SCOPES = ("project", "team", "group", "participant")


def visible(run, seat):
    result = []
    for item in run.get("memory", []):
        if item.get("deleted") or item.get("superseded"):
            continue
        if item["scope"] in ("participant", "group") and (
                item["seat"] not in run["seats"] or
                item.get("assignment") != run["seats"][item["seat"]]["assignment"]):
            continue
        applies = item["scope"] in ("project", "team") or item["seat"] == seat
        if item["scope"] == "group":
            key = seat
            while key != "owner" and key in run["seats"]:
                applies |= key == item["seat"]
                key = run["seats"][key]["parent"]
        if not applies:
            continue
        if item.get("expires") and time.time() >= item["expires"]:
            require(item["kind"] != "decision", "memoryStale")
            continue
        if item["kind"] != "decision" and item["context"] != context(run):
            continue
        result.append({k: item[k] for k in ("kind", "text", "evidence", "confidence", "version", "conditions")})
    return sorted(result, key=lambda x: x["kind"] != "decision")


def context(run):
    return digest([run["scope"], run["objective"], run["criteria"], run["exclusions"],
                   [s["version"] for s in run["sources"]]])


def inputs(run, seat):
    # Plans, reports, replies and agreements can quote protected material, even
    # after its source entry was removed. Never downgrade their disclosure rules.
    return run["sources"] + ([dict(category="derived")] if visible(run, seat) or restricted(run) else [])


def restricted(run):
    return bool(run.get("derived") or any(not item.get("deleted") for item in run.get("memory", [])))


def find(run, key):
    valid_id(key)
    item = next((v for v in run.get("memory", []) if v["id"] == key), None)
    require(item and not item.get("deleted") and not item.get("superseded"), "memoryStale")
    return item


def build(teams, data):
    fields(data, "id revision action", "entry key source run scope target")
    action = data["action"]
    team = teams.store.load(data["id"])
    run = next((r for r in team["runs"] if r["id"] == data.get("target", team["runs"][-1]["id"])), None)
    require(run, "teamId")
    require(number(data["revision"]) and data["revision"] == team["revision"], "teamStale")
    require(not run["active"] and ((run["status"] in reports.FINAL and action in ("clear", "delete")) or
            (teams._controls(run) and run["status"] not in reports.FINAL)), "teamBusy")
    remove, entry, origin = [], None, None
    if action == "clear":
        require(data.get("scope") in SCOPES, "teamDecision")
        remove = [m["id"] for m in run.get("memory", []) if m.get("scope") == data["scope"] and
                  not m.get("deleted") and not m.get("superseded")]
        require(remove, "memoryStale")
    elif action == "import":
        other = teams.store.load(data["source"])
        source = next((v for v in other["runs"] if v["id"] == data["run"]), None)
        require(source and source["scope"] and source["scope"] == run["scope"] and source["id"] != run["id"],
                "teamProject")
        value = find(source, data["key"])
        require(value["scope"] == "project" and (not value["expires"] or value["expires"] > time.time()), "memoryStale")
        require(value["kind"] == "decision" or value["context"] == context(source), "memoryStale")
        entry = {k: value[k] for k in ("kind", "scope", "seat", "text", "conditions", "confidence", "evidence", "expires")}
        origin = dict(team=other["id"], run=source["id"], id=value["id"], version=value["version"])
    elif action in ("add", "replace", "delete"):
        if action != "add":
            remove = [find(run, data["key"])["id"]]
        if action != "delete":
            entry = data["entry"]
            fields(entry, "kind scope seat text evidence confidence conditions expires")
            require(entry["kind"] in KINDS and entry["scope"] in SCOPES and
                    entry["confidence"] in ("low", "medium", "high"), "teamDecision")
            if entry["scope"] in ("group", "participant"):
                require(entry["seat"] in run["seats"], "teamRoster")
            else:
                require(entry["seat"] == "", "teamRoster")
            for key in ("text", "conditions", "evidence"):
                reports.text(entry[key], 4000, optional=key == "conditions")
            expiry = entry["expires"]
            require(expiry is None or number(expiry) and time.time() < expiry < 2**40, "memoryStale")
    else:
        raise ValueError("teamDecision")
    version = digest(entry) if entry else None
    require(not entry or run["scope"] or teams.demo, "memoryProject")
    if entry and action == "import":
        require(not any(m.get("version") == version for m in run.get("memory", [])), "memoryStale")
    result = dict(entry=entry, version=version, origin=origin, remove=remove, affected=list(run["submissions"]),
                  context=context(run), revision=team["revision"])
    return result


def preview(teams, data):
    result = build(teams, data)
    return dict(result, token=teams._ticket("memory", (data, digest(result))))


def apply(teams, data):
    fields(data, "token")
    options, signature = teams._consume("memory", data["token"])
    result = build(teams, options)
    require(digest(result) == signature, "teamStale")
    with teams.store.transaction(options["id"], options["revision"]) as team:
        run = next(r for r in team["runs"] if r["id"] == options.get("target", team["runs"][-1]["id"]))
        final = run["status"] in reports.FINAL
        require(final or teams._controls(run), "teamController")
        now = int(time.time())
        items = run.setdefault("memory", [])
        for i, item in enumerate(items):
            if item["id"] in result["remove"]:
                # Retain no deleted text in the event stream or a derived search index.
                items[i] = dict(id=item["id"], version=item["version"], deleted=now)
        if result["entry"]:
            assignment = run["seats"].get(result["entry"]["seat"], {}).get("assignment")
            items.append(dict(result["entry"], id=uid(), version=result["version"], origin=result["origin"],
                              verified=now, context=result["context"], replaces=result["remove"], assignment=assignment))
        if not final:
            reports.invalidate(run, list(run["seats"]))
            run["plan"] = None
        record(team, "memory", target=run["id"], operation=options["action"],
               removed=result["remove"], version=result["version"])
        teams.store.save(team)
        return dict(revision=team["revision"])
