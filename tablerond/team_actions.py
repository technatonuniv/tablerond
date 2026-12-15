"""Explicit owner intents, permission amendments and review of management proposals."""
from __future__ import annotations

from . import (team_commands as commands, team_connections as connections, team_mandate as mandate,
               team_reports as reports, team_resources as resources)
from .team_policy import GRADES, TOOLS, number, require
from .team_protocol import fields
from .team_store import digest, record, uid

SCHEMA = {"outcome": "seat count", "reuseSkill": "source key", "policy": "value", "decision": "key allow", "skill": "value", "pin": "seat name version",
          "revokeSkill": "key", "allow": "value", "revoke": "key", "approvePlan": "",
          "question": "seat text", "suggestion": "seat text", "direction": "seat text", "retract": "key",
          "releaseManagerHold": "key", "holdTool": "seat tool path", "releaseTool": "key", "acknowledge": "seat",
          "reallocate": "seat destination metric amount", "changeReview": "value",
          "retire": "seat parent", "fallback": "seat profile", "approveWork": "key", "takeover": "seat key"}
URGENT = {"revoke", "revokeSkill", "holdTool"}


def reopen(run, seats):
    return reports.invalidate(run, [key for key in seats if key in run["seats"]])


def change(teams, team, data):
    run = team["runs"][-1]
    action = data["action"]
    require(action in SCHEMA, "teamDecision")
    fields(data, "id revision run action reason " + SCHEMA[action])
    if action == "outcome":
        selected = next((r for r in team["runs"] if r["id"] == data["run"]), None)
        seat = data["seat"]
        require(selected and selected["status"] == "accepted" and seat in selected["seats"]
                and seat in selected["submissions"] and selected["seats"][seat]["grade"] in GRADES
                and number(data["count"], 0) and data["count"] < 2**31, "teamDecision")
        previous = selected.setdefault("defects", {}).get(seat)
        selected["defects"][seat] = data["count"]
        decision = dict(action=action, version=reports.candidate(selected), seat=seat, affected=[],
                        previous=previous, count=data["count"], reason=reports.text(data["reason"], 2000))
        selected.setdefault("qualityHistory", []).append(decision)
        return decision
    require(run["id"] == data["run"] and run["status"] not in reports.FINAL and teams._controls(run), "teamController")
    require(action in URGENT or (not run["active"] and not mandate.parallel_writes(run)), "teamBusy")
    key = data.get("key")
    seat = data.get("seat", "S1")
    require(seat in run["seats"], "teamRoster")
    reports.text(data["reason"], 2000)
    project = connections.project_path(teams.room, run["project"], run["scope"])
    result = dict(action=action, affected=[], previous=run.get("mandateVersion", 0), reason=data["reason"])
    if action == "policy":
        if run.get("mandate"):
            result["before"] = run["mandate"]
        result["after"] = mandate.configure(run, data["value"], project, teams.demo)
        detached = [s for s in run["sources"] if s.get("workspace") and
                    (not s.get("paths") or not set(s["paths"]) <= set(run["mandate"]["paths"]))]
        if detached:
            result["withdrawn"] = [s["workspace"] for s in detached]
            run["sources"] = [s for s in run["sources"] if s not in detached]
        result["affected"] = reopen(run, list(run["seats"]))
    elif action == "decision":
        row = run["receipts"][key]
        req, actor = row["request"], row["actor"]
        require(type(data["allow"]) is bool and row["outcome"]["status"] == "needsOwner", "teamStale")
        result["proposal"] = req
        if req["action"] == "hire":
            result["reuse"] = commands.reusable(run, actor, req["arguments"])
            result["minimumExtraCalls"] = 0 if result["reuse"] else 1 + int(not run["planning"])
        if data["allow"]:
            require(run["remaining"] != 0 and row["stamp"] == commands.stamp(run, actor, req), "teamStale")
            outcome = commands.execute(run, actor, req, project, teams.demo, owner=True)
            result["target"] = outcome.get("seat")
            result["destination"] = run.get("catalog", {}).get(req["arguments"].get("profile"))
        run["receipts"][key]["outcome"] = dict(status="applied" if data["allow"] else "refused", owner=True)
    elif action == "reuseSkill":
        old = next((r for r in team["runs"][:-1] if r["id"] == data["source"]), None)
        require(old and old["scope"] == run["scope"] and run["scope"], "teamProject")
        value = old["library"][key]
        require(not value["revoked"], "teamSkill")
        result["source"] = value
        params = {k: value[k] for k in ("name", "purpose", "instructions", "inputs", "tools", "bindings")}
        require(value["digest"] == digest(params), "teamSkill")
        result["version"] = mandate.skill(run, params)
    elif action == "skill":
        result["version"] = mandate.skill(run, data["value"])
    elif action == "pin":
        mandate.pin(run, seat, data["name"], data["version"])
        result["context"] = mandate.effective(run, seat)
        result["affected"] = reopen(run, [seat])
    elif action == "revokeSkill":
        require(key in run.get("library", {}) and not run["library"][key]["revoked"], "teamSkill")
        run["library"][key]["revoked"] = True
        affected = []
        for target, pins in run.get("pins", {}).items():
            for name in list(pins):
                if pins[name] == key:
                    del pins[name]
                    affected.append(target)
        if affected:
            affected = list(run["seats"])
            run.update(plan=None, planConfirmed=False, derived=True, takeovers={})
            if reports.meeting(run):
                reports.meeting(run).update(outcome="revokeSkill", adopted=False)
        result["affected"] = reopen(run, affected)
    elif action == "allow":
        require("mandate" in run, "teamAuthority")
        mandate.issue(run, data["value"], teams.controller)
        result["exception"] = data["value"]
    elif action == "revoke":
        grant = next((e for e in run.get("exceptions", []) if e["id"] == key and not e["revoked"]), None)
        require(grant, "teamStale")
        grant["revoked"] = True
        result["affected"] = [grant["seat"]]
    elif action == "approvePlan":
        require(run["plan"], "teamStale")
        run["planConfirmed"] = True
        result["plan"] = run["plan"]
    elif action in ("direction", "suggestion", "question"):
        value = reports.text(data["text"])
        result.update(seat=seat, text=value)
        if action == "direction":
            run["directions"][seat] = value
            result["affected"] = reopen(run, [seat])
        run.setdefault("messages", []).append(dict(id=uid(), kind=action, seat=seat, text=value, active=True))
    elif action == "retract":
        item = next((m for m in run.get("messages", []) if m["id"] == key and m["active"]), None)
        require(item, "teamStale")
        item["active"] = False
        if item["kind"] == "direction" and run["directions"].get(item["seat"]) == item["text"]:
            run["directions"].pop(item["seat"])
            result["affected"] = reopen(run, [item["seat"]])
    elif action == "holdTool":
        op, path = data["tool"], data["path"]
        require(op in TOOLS or op == "", "wsDenied")
        if path:
            from .team_tools import path as validate_path
            validate_path(path)
        run.setdefault("toolHolds", {})[uid()] = dict(seat=seat, tool=op, path=path)
        result["affected"] = [seat]
    elif action == "releaseManagerHold":
        require(key in run.get("holdOwners", {}) and key in run.get("holds", {}), "teamStale")
        result["affected"] = run["holds"].pop(key)
        result["issuer"] = run["holdOwners"].pop(key)
    elif action == "releaseTool":
        require(key in run.get("toolHolds", {}), "teamStale")
        del run["toolHolds"][key]
    elif action == "acknowledge":
        require(seat in run.get("signals", {}), "teamStale")
        result["signal"] = run["signals"].pop(seat)
    elif action == "reallocate":
        resources.move(run, seat, data["destination"], data["metric"], data["amount"])
        result["branches"] = run["resources"]["branches"]
    elif action == "changeReview":
        require(not reports.open_findings(run), "teamHeld")
        result["before"] = run["review"]
        run["review"] = result["after"] = data["value"]
        if run["review"].get("level") == 1 and not any(s["grade"] == "auditor" for s in run["seats"].values()):
            require(not any(s.get("workspace") and "ownerAuthored" not in s for s in run["sources"]), "wsIndependent")
        reports.start_delivery(run, "preview")
        result["affected"] = reopen(run, ["S1"])
    elif action == "retire":
        require(seat != "S1" and run["seats"][seat]["grade"] in GRADES, "teamRoster")
        req = dict(action="retire", task=run["seats"]["S1"]["assignment"],
                   arguments=dict(seat=seat, parent=data["parent"], reason=data["reason"]))
        commands.effect(run, "S1", req, project, teams.demo, owner=True)
        result["affected"] = [seat, data["parent"]]
    elif action == "fallback":
        args = dict(seat=seat, profile=data["profile"], reason=data["reason"])
        require(data["profile"] in run["mandate"]["fallbacks"].get(seat, []), "teamProfile")
        args["model"] = run["catalog"][data["profile"]]["model"]
        args["effort"] = run["catalog"][data["profile"]]["effort"]
        commands.effect(run, "S1", dict(action="replace", task=run["seats"]["S1"]["assignment"],
                                        arguments=args), project, teams.demo, owner=True)
        result["recipient"] = run["catalog"][data["profile"]]
    elif action in ("approveWork", "takeover"):
        require(not any(s.get("workspace") for s in run["sources"]), "teamHeld")
        require(key in run.get("candidatesByCopy", {}), "wsVersion")
        result["selected"] = run["candidatesByCopy"][key]
        result["comparable"] = all((item["base"], item["profile"]) ==
            (result["selected"]["base"], result["selected"]["profile"]) for item in run["candidatesByCopy"].values())
        run["takeovers"] = {}
        if action == "takeover":
            require(key in run.get("releasedCopies", []) and seat not in reports.held(run)
                    and result["selected"]["seat"] not in reports.held(run) and
                    run["seats"][seat]["grade"] in GRADES and seat != result["selected"]["seat"], "teamHeld")
            require((not run["planning"] or run["plan"]) and
                    (not run.get("mandate", {}).get("planApproval") or run["planConfirmed"]), "teamHeld")
            run["takeovers"][seat] = dict(id=key, version=result["selected"]["version"],
                                             assignment=run["seats"][seat]["assignment"], destination=None)
            result["affected"] = reopen(run, [seat])
        run["selection"] = dict(key=key, version=result["selected"]["version"], reason=data["reason"])
    if action in URGENT:
        run["revocations"] = run.get("revocations", 0) + 1
        for attempt in run["attempts"]:
            if attempt["status"] == "active" and attempt.get("seat") in result["affected"]:
                attempt["cancelled"] = True
    return result


def preview(teams, data):
    require(number(data.get("revision")), "teamStale")
    with teams.store.transaction(data["id"], data["revision"]) as team:
        result = change(teams, team, data)
    return dict(result, token=teams._ticket("owner-intent", (data, digest(result))))


def apply(teams, data):
    fields(data, "token")
    options, signature = teams._consume("owner-intent", data["token"])
    from . import team_continuity
    checkpoint = team_continuity.prepare(teams, options) if options["action"] in ("fallback", "retire", "changeReview") else None
    with teams.store.transaction(options["id"], options["revision"]) as team:
        result = change(teams, team, options)
        require(signature == digest(result), "teamChanged")
        decision = {k: v for k, v in options.items() if k != "value"}
        decision["impact"] = result["affected"]
        subject = next(r for r in team["runs"] if r["id"] == options["run"])
        subject["decisions"].append(decision)
        record(team, options["action"], subject=subject, reason=options["reason"], decision=len(subject["decisions"]) - 1)
        team_continuity.install(team, checkpoint, options["action"])
        teams.store.save(team)
        return dict(revision=team["revision"])
