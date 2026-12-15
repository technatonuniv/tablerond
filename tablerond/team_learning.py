"""Evidence from matching assignments. No prompts, inferred model attestations or live credentials."""
from __future__ import annotations

import statistics
from collections import defaultdict

from . import team_connections as connections, team_mandate as mandate, team_memory
from .team_policy import GRADES, require
from .team_store import digest

MINIMUM = 3


def workload(run, seat, mode):
    member = run["seats"][seat]
    return digest([run["scope"], run["objective"], run["exclusions"], run["criteria"],
                   run["review"], mode, member["task"], member["grade"], member["specialty"],
                   run.get("difficulty", "unknown"), run.get("categories", []),
                   run.get("mandate", {}).get("targets", {}).get(seat), run.get("directions", {}).get(seat),
                   run.get("mandate", {}).get("instructions", []), member.get("after", []),
                   [s["version"] for s in run["sources"]], run.get("pins", {}).get(seat),
                   [s["task"] for s in run["seats"].values() if s["parent"] == seat]])


def evidence(run, seat, mode, card):
    return dict(workload=workload(run, seat, mode), requested=card["id"],
                verified=card["transport"] == "demo", taskType=mode, difficulty=run.get("difficulty", "unknown"))


def observations(history, matched):
    by_profile = defaultdict(list)
    for run in history:
        if run["status"] not in ("accepted", "stopped"):
            continue
        by_task = defaultdict(list)
        for a in run["attempts"]:
            if a.get("workload") == matched and a.get("usage", {}).get("sent") is not False:
                by_task[(a["seat"], a["signature"], a.get("effort", ""))].append(a)
        for (seat, _, _), attempts in by_task.items():
            first = attempts[0]
            key = first["requested"], first["model"], first["provider"], first.get("effort", "")
            submission = run["submissions"].get(seat)
            accepted = run["status"] == "accepted" and submission and submission.get("attempt") in {
                a["id"] for a in attempts}
            costs = [a["usage"].get("estimated") for a in attempts if "usage" in a]
            elapsed = [a.get("duration") for a in attempts]
            defects = run.get("defects", {}).get(seat) if accepted else None
            by_profile[key].append(dict(completed=bool(accepted), first=bool(accepted and len(attempts) == 1
                and not run["findings"]), returns=sum(item.get("seat") == seat and item.get("action") == "return"
                for item in run["decisions"]), calls=len(attempts), defects=defects,
                cost=sum(costs) if len(costs) == len(attempts) and None not in costs else None,
                seconds=sum(elapsed) if None not in elapsed else None, verified=all(a.get("verified") for a in attempts),
                signature=first["signature"]))
    rows = []
    for (profile, model, provider, effort), items in by_profile.items():
        def median(metric):
            values = [i[metric] for i in items]
            return statistics.median(values) if None not in values else None
        rows.append(dict(profile=profile, model=model, provider=provider, effort=effort or "default",
                         sample=len(items), completions=sum(i["completed"] for i in items),
                         firstPass=sum(i["first"] for i in items), returns=sum(i["returns"] for i in items),
                         calls=median("calls"), seconds=median("seconds"), cost=median("cost"),
                         unknownDefects=sum(i["defects"] is None for i in items), defects=sum(i["defects"] for i in items) if all(i["defects"] is not None for i in items) else None,
                         signatures=sorted({i["signature"] for i in items}), verified=all(i["verified"] for i in items)))
    return rows


def alternatives(team, run):
    previous = team["runs"][:team["runs"].index(run)]
    results = {}
    for key, seat in run["seats"].items():
        if seat["grade"] not in GRADES:
            continue
        mode = "report" if key == "S1" else "contribute"
        rows = observations(previous, workload(run, key, mode))
        evidence = [r for r in rows if r["sample"] >= MINIMUM and r["completions"] == r["sample"]
                    and r["seconds"] is not None and r["cost"] is not None and not r["returns"]
                    and r["firstPass"] == r["sample"] and len(r["signatures"]) == 1 and r["defects"] == 0]
        recommendation = None
        if len(evidence) >= 2:
            ordered = sorted(evidence, key=lambda x: (x["cost"], x["seconds"]))
            if (ordered[0]["cost"] < ordered[1]["cost"] or
                    ordered[0]["seconds"] < ordered[1]["seconds"] * 0.9):
                recommendation = ordered[0]
        results[key] = dict(rows=rows, recommendation=recommendation, minimum=MINIMUM,
                            basis="profile", confidence="medium" if recommendation else "low")
    return results


def route(teams, team, seat, *, optimize=False):
    """Choose only a pre-authorized replacement for future, unstarted delivery work."""
    run = team["runs"][-1]
    person = run["seats"][seat]
    policy = run.get("mandate", {})
    allowed = policy.get("fallbacks", {}).get(seat, [])
    if not allowed or seat == "S1" or person["grade"] not in GRADES or team_memory.restricted(run):
        return None
    if (any(a.get("seat") == seat for a in run["attempts"]) or seat in run.get("grants", {})
            or any(s["parent"] == seat for s in run["seats"].values()) or seat in run.get("directions", {})):
        return None
    project = connections.project_path(teams.room, run["project"], run["scope"])
    current = connections.connection(person["profile"], project, demo=teams.demo)
    require(person["signature"] == current["signature"], "teamChanged")
    reason, prediction = "teamLimit", None
    if current["status"] != "limit":
        if not optimize or not policy.get("optimize"):
            return None
        prediction = alternatives(team, run)[seat]["recommendation"]
        if (not prediction or prediction["profile"] not in allowed or
                prediction["effort"] != policy.get("efforts", {}).get(prediction["profile"], "default")):
            return None
        allowed = [prediction["profile"]]
        reason = "optimize"
    for profile in allowed:
        if profile == person["profile"]:
            continue
        card = connections.connection(profile, project, demo=teams.demo)
        if prediction and prediction["signatures"] != [card["signature"]]:
            continue
        if not mandate.eligible(run, profile, card) or not (teams.demo or card["rule"]["level"] == "free"):
            continue
        connections.allowed(card, run["sources"])
        return dict(previous=person["profile"], next=profile, seat=seat, card=card, reason=reason,
                    prediction=prediction)
    return None
