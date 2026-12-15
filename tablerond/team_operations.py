"""Admission for concurrent workspace requests and journaled local operations."""
from __future__ import annotations

import time

from . import team_mandate as mandate, team_resources as resources, workspace_tools as tools
from .team_policy import JOBS, WRITE, require
from .team_store import digest, record, uid


def marker(run, seat):
    # Independent work on a sibling must not invalidate an exact proposal.
    # Include every input which can change that proposal's authority or context.
    return digest([run["id"], run["controller"], run["seats"][seat], run.get("mandateVersion"),
                   run.get("revocations"), run["objective"], run["criteria"], run["exclusions"],
                   run["directions"].get(seat), run.get("pins", {}).get(seat), run.get("memory"),
                   run.get("grants", {}).get(seat), run.get("guards", {}).get(seat), run.get("guard"), run.get("signals", {}).get(seat),
                   [a for a in run["agreements"] if seat in a["affected"]],
                   [s["version"] for s in run["sources"]], run["submissions"].get(seat),
                   [s["assignment"] for s in run["seats"].values() if s["parent"] == seat]])


def conflicts(run, seat, copy, write):
    for attempt in mandate.parallel_writes(run):
        require(attempt["seat"] != seat and attempt["copy"] != copy, "teamBusy")
        require(run.get("mandate", {}).get("comparisons") or
                not set(write).intersection(attempt["write"]), "wsOverlap")


def allowed_auto(run, seat, selected):
    require(seat not in run.get("signals", {}), "teamRepeated")
    if "mandate" not in run:
        return
    policy = run["mandate"]
    require(not set(selected) & WRITE or policy["edits"] == "repeat", "wsDenied")
    require("run_tests" not in selected or policy["tests"] == "automatic", "wsDenied")
    require("build" not in selected or policy["builds"] == "automatic", "wsDenied")


def constituents(store, copy, snapshot, call, plan):
    _, operation, _, args = call
    yield operation, plan.paths
    if operation == "apply_patch":
        for change in args["changes"]:
            values = change["arguments"]
            paths = [values["path"]]
            if "destination" in values:
                paths.append(values["destination"])
            yield change["operation"], paths
    elif operation == "restore":
        old = store.snapshot(copy, args["checkpoint"])
        for path in plan.paths:
            yield ("delete_file" if path not in old else "edit_file" if path in snapshot else "create_file"), [path]


def execute(ws, team, copy, project, actor, call, verified, *, stop=None, deadline=None):
    if not team:
        return tools.execute(ws.store, copy, project, actor, call, verified, stop=stop, deadline=deadline)
    run = team["runs"][-1]
    seat = copy["binding"]["seat"]
    conflicts(run, seat, copy["id"], copy["write"])
    plan = tools.prepare(ws.store, copy, verified[1], call)
    exceptions = []
    for operation, paths in constituents(ws.store, copy, verified[1], call, plan):
        grant = mandate.permit_tool(run, seat, operation, paths, controller=ws.teams.controller)
        if deadline is not None:
            allowed_auto(run, seat, [operation])
        if grant:
            exceptions.append(grant)
    resources.check(run, seat, "tool", dict(operations=1, jobs=int(call[1] in JOBS)))
    require(stop is None or not stop.is_set(), "teamCancelled")
    for grant in exceptions:
        require(grant["remaining"] > 0, "wsDenied")
        grant["remaining"] -= 1
    item = dict(id=uid(), action=call[1], request=call[0], seat=seat, actor=actor, workspace=copy["id"],
                assignment=copy["assignment"], snapshot=copy["current"], purpose=resources.purpose(run, seat, "tool"),
                branch=resources.lineage(run, seat), exceptions=[g["id"] for g in exceptions], paths=plan.paths,
                status="reserved", started=int(time.time()))
    run.setdefault("operations", []).append(item)
    record(team, "tool", seat, operation=item["id"])
    ws.teams.store.save(team, reserve=True)
    try:
        result = tools.execute(ws.store, copy, project, actor, call, verified, stop=stop, deadline=deadline)
        item.update(status=result["status"], result=copy["current"])
        if plan.files is not None:
            versions = run.setdefault("versionsByCopy", {}).setdefault(copy["id"], [])
            versions.append(copy["versions"][copy["current"]])
            count = run.get("resources", resources.DEFAULTS)["cycles"]
            if count and len(versions) >= 2*count and versions[-2*count:] == versions[-2:] * count:
                run.setdefault("signals", {})[seat] = dict(reason="teamCycleRisk", versions=versions[-2*count:],
                    manager=run["seats"][seat]["parent"], usage=resources.totals(run, seat))
        return result
    except (ValueError, KeyError, OSError):
        item["status"] = "uncertain" if copy["pending"] else "failed"
        raise
    finally:
        if item["status"] != "reserved":
            if resources.exhausted(run):
                run.update(status="paused", pauseReason="teamResource")
            record(team, "toolResult", seat, operation=item["id"], outcome=item["status"])
            ws.teams.store.save(team)

def reserve_checks(ws, plan, count, *, inputs=(), projection=False):
    """Charge protected baseline, integrated and projected checks before inspecting the snapshot."""
    from . import team_reports
    binding = plan["binding"]
    if "team" not in binding:
        return
    with ws.teams.store.transaction(binding["team"]) as team:
        run = next(r for r in team["runs"] if r["id"] == binding["run"])
        seat = binding["seat"]
        require(seat in run["seats"] and run["seats"][seat]["assignment"] == plan["assignment"]
                and seat not in team_reports.held(run), "teamHeld")
        if projection:
            require(run["status"] == "accepted" or (run is team["runs"][-1] and ws.teams._controls(run)
                    and run["status"] == "ready" and not run["active"] and not mandate.parallel_writes(run)), "teamPaused")
        else:
            ws.binding(binding, active=True, team=team, inputs=inputs)
        resources.check(run, seat, "integration", dict(operations=count, jobs=count))
        exception = mandate.permit_tool(run, seat, "run_tests", plan["paths"], controller=ws.teams.controller)
        if exception:
            require(exception["remaining"] >= count, "wsDenied")
            exception["remaining"] -= count
        labels = ["projection"] if projection else ["V1", "V2"][:count]
        for label in labels:
            run.setdefault("operations", []).append(dict(id=uid(), action="run_tests", seat=seat, actor="owner",
                workspace=plan["id"], assignment=plan["assignment"], snapshot=label, purpose="integration",
                branch=resources.lineage(run, seat), exceptions=[exception["id"]] if exception else [],
                paths=plan["paths"], status="admitted", started=int(time.time())))
        if resources.exhausted(run) and run["status"] == "ready":
            run.update(status="paused", pauseReason="teamResource")
        record(team, "checks", seat, subject=run, workspace=plan["id"], checks=labels)
        ws.teams.store.save(team, reserve=True)
