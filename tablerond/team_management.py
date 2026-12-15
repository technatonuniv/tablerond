"""Versioned owner amendments to the reporting tree, dependencies and mandate."""
from __future__ import annotations

from . import team_connections as connections, team_reports as reports
from .team_policy import GRADES, number, require
from .team_protocol import fields
from .team_store import digest, record, uid

SCHEMAS = {
    "staff": "seat parent grade profile task after",
    "requirements": "objective exclusions criteria",
    "hold": "seat scope release",
    "limits": "seats hires depth reports returns",
}


def dependencies(run, key):
    return list(dict.fromkeys([s["id"] for s in run["seats"].values() if s["parent"] == key]
                             + run["seats"][key].get("after", [])))


def hires(run):
    return run.get("hires", 0) + sum((s.get("successor") == s["id"] or s["grade"] == "auditor") and not s.get("reassigned")
                                     for s in run["retired"])


def validate(run):
    seats = run["seats"]
    limits = run.get("limits", {})
    require(not limits.get("seats") or len(seats) <= limits["seats"], "teamCapacity")
    require(limits.get("hires") is None or hires(run) <= limits["hires"], "teamCapacity")
    seen, active = set(), set()

    def visit(key):
        require(key in seats and key not in active, "teamCycle")
        if key in seen:
            return
        active.add(key)
        for ref in dependencies(run, key):
            visit(ref)
        active.remove(key)
        seen.add(key)

    for key, seat in seats.items():
        visit(key)
        if seat["grade"] not in GRADES:
            continue
        direct = sum(1 for s in seats.values() if s["parent"] == key)
        depth, parent = 1, seat["parent"]
        while parent != "owner":
            depth += 1
            parent = seats[parent]["parent"]
        require(not limits.get("reports") or direct <= limits["reports"], "teamCapacity")
        require(not limits.get("depth") or depth <= limits["depth"], "teamCapacity")


def amend(teams, team, data):
    run = team["runs"][-1]
    action = data["action"]
    require(action in SCHEMAS, "teamDecision")
    fields(data, "id revision action reason " + SCHEMAS[action])
    require(teams._controls(run) and not run["active"] and run["status"] not in reports.FINAL, "teamBusy")
    from .team_mandate import parallel_writes, revoke
    require(action == "hold" or not parallel_writes(run), "teamBusy")
    reason = reports.text(data["reason"])
    seats = run["seats"]
    result = dict(action=action, reason=reason)
    if action == "hold":
        key = data["seat"]
        require(key in seats and data["scope"] in ("seat", "task", "subtree") and type(data["release"]) is bool,
                "teamRoster")
        held = [key]
        if data["scope"] == "subtree":
            for parent in held:
                held.extend(s["id"] for s in seats.values() if s["parent"] == parent)
        code = key + "-" + data["scope"]
        holds = run.setdefault("holds", {})
        require((code in holds) == data["release"], "teamStale")
        if data["release"]:
            del holds[code]
        else:
            holds[code] = held
            for seat_id in held:
                run.setdefault("guards", {})[seat_id] = uid()
            for attempt in parallel_writes(run):
                if attempt["seat"] in held:
                    attempt["cancelled"] = True
        result.update(affected=held, scope=data["scope"], release=data["release"])
    elif action == "limits":
        limits = {}
        for name in SCHEMAS[action].split():
            value = data[name]
            require(value is None or number(value, 0 if name in ("hires", "returns") else 1), "teamAllowance")
            limits[name] = value
        run["limits"] = limits
        if "mandate" in run:
            run["mandate"]["limits"] = limits
        result.update(limits=limits)
    else:
        require(not reports.meeting(run) and not reports.held(run) and
                not any(not o.get("resolution") for o in run["objections"]), "teamHeld")
        affected = list(seats)
        if action == "requirements":
            require(isinstance(data["criteria"], list) and 1 <= len(data["criteria"]) <= 20, "teamCriteria")
            before = {k: run[k] for k in ("objective", "exclusions", "criteria")}
            if run["findings"]:
                require(reports.candidate(run) and not reports.open_findings(run), "teamHeld")
                run["review_history"].append(dict(version=reports.candidate(run), findings=run["findings"],
                                                  resolutions=run["resolutions"], criteria=run["criteria"]))
                run["findings"], run["resolutions"] = [], []
            run.setdefault("requirements", []).append(dict(before, reason=reason))
            run.update(objective=reports.text(data["objective"], 12000),
                       exclusions=reports.text(data["exclusions"], optional=True),
                       criteria={f"C{i+1}": reports.text(v, 800) for i, v in enumerate(data["criteria"])})
            if run.get("mandate", {}).get("targets"):
                if before["objective"] == run["objective"] and before["exclusions"] == run["exclusions"]:
                    changed = {k for k in before["criteria"] if before["criteria"][k] != run["criteria"].get(k)}
                    affected = ["S1"] + [s for s, keys in run["mandate"]["targets"].items() if changed.intersection(keys)]
                for seat, targets in run["mandate"]["targets"].items():
                    run["mandate"]["targets"][seat] = [k for k in targets if before["criteria"].get(k) == run["criteria"].get(k) and k in run["criteria"]]
            result.update(previous=before, objective=run["objective"], exclusions=run["exclusions"], criteria=run["criteria"])
        else:
            key = data["seat"]
            grade = data["grade"]
            parent = data["parent"]
            require(grade in GRADES and (key == "S1") == (grade == "architect"), "teamRoster")
            require((parent == "owner" and key == "S1") or (parent in seats and seats[parent]["grade"] in GRADES
                    and GRADES.index(seats[parent]["grade"]) < GRADES.index(grade)), "teamRoster")
            require(type(data["after"]) is list and all(k in seats and seats[k]["grade"] in GRADES
                    for k in data["after"]) and len(set(data["after"])) == len(data["after"]), "teamRoster")
            project = connections.project_path(teams.room, run["project"], run["scope"])
            card = connections.connection(data["profile"], project, demo=teams.demo)
            connections.allowed(card, run["sources"])
            if key:
                require(key in seats and seats[key]["grade"] == grade, "teamRoster")
                old = seats[key]
                revoke(run, key)
                result["before"] = old
                run["retired"].append(dict(old, reason=reason, successor=key))
            else:
                key = "S" + str(len(seats) + len(run["retired"]) + 1)
                run["hires"] = run.get("hires", 0) + 1
            seat = dict(id=key, parent=parent, grade=grade, task=reports.text(data["task"], 2000),
                        after=data["after"], specialty=seats.get(key, {}).get("specialty", ""),
                        signature=card["signature"], profile=card["id"], assignment=uid())
            seats[key] = seat
            if teams.demo:
                seat.update(verifiedProvider=card["provider"], verifiedModel=card["model"])
            result.update(seat={k: v for k, v in seat.items() if k != "assignment"}, destination=card)
            from .team_resources import lineage, totals
            result["scope"] = dict(ancestors=lineage(run, key), blockedUntil=data["after"], rights=run.get("grants", {}).get(key),
                                   limits=run.get("resources", {}).get("branches", {}), committed=totals(run))
            if key == "S1":
                run["status"] = "paused"
        # Never grant a new participant access to an accepted input or a pending tool grant.
        run["sources"] = [s for s in run["sources"] if not s.get("workspace")]
        run["planning"] = bool(run.get("mandate", {}).get("planApproval")) or sum(s["grade"] in GRADES for s in seats.values()) > 1
        run["plan"], run["planConfirmed"] = None, False
        run["takeovers"] = {}
        result["invalidated"] = reports.invalidate(run, affected if action == "requirements" else list(seats))
    validate(run)
    reports.start_delivery(run, "preview")
    return result


def preview(teams, data):
    require(number(data.get("revision")), "teamStale")
    with teams.store.transaction(data["id"], data["revision"]) as team:
        result = amend(teams, team, data)
    return dict(result, token=teams._ticket("amend", (data, digest(result))))


def apply(teams, data):
    fields(data, "token")
    options, signature = teams._consume("amend", data["token"])
    from . import team_continuity
    checkpoint = team_continuity.prepare(teams, options) if options["action"] in ("staff", "requirements") else None
    with teams.store.transaction(options["id"], options["revision"]) as team:
        result = amend(teams, team, options)
        require(digest(result) == signature, "teamChanged")
        run = team["runs"][-1]
        run["decisions"].append(options)
        record(team, options["action"], reason=options["reason"], decision=len(run["decisions"]) - 1)
        team_continuity.install(team, checkpoint, options["action"])
        teams.store.save(team)
        return dict(revision=team["revision"])
