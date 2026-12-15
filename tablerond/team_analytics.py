"""Local forecasts and usage summaries. Never spend a call to explain an observation."""
from __future__ import annotations

import statistics
import time
from collections import Counter, defaultdict

from . import team_reports as reports
from .team_policy import GRADES
from .team_store import digest


def comparable(run):
    """Match the actual work, inputs and review conditions before pooling outcomes."""
    return digest([run["scope"], run["objective"], run["exclusions"], run["criteria"], run["review"],
                   run.get("difficulty"), run.get("categories"), run.get("mandate", {}).get("efforts", {}),
                   [s["version"] for s in run["sources"]],
                   [[s["grade"], s["task"], s["signature"], s.get("after", []), s["parent"]]
                    for s in run["seats"].values()]])


def purpose(attempt):
    if attempt["status"] in ("failed", "interrupted"):
        return "failed"
    return {"plan": "planning", "meeting": "planning", "audit": "review", "advise": "review",
            "arbitrate": "review", "recheck": "correction", "report": "report", "manage": "planning", "question": "consultation"}.get(attempt.get("mode"), "implementation")


def metrics(attempts):
    calls = tokens = unknown = cost = unpriced = elapsed = missing = 0
    intervals = []
    for row in attempts:
        usage = row.get("usage", {})
        if usage.get("sent") is False:
            continue
        calls += 1
        tokens += usage.get("tokens") or 0
        cost += usage.get("estimated") or 0
        unknown += int(usage.get("tokens") is None)
        unpriced += int(usage.get("estimated") is None)
        if "finished" in row and "started" in row:
            start = row["started"]
            end = start + row["duration"] if "duration" in row else row["finished"]
            elapsed += max(0, end - start)
            intervals.append((start, end))
        else:
            missing += 1
    end = active = 0
    for start, finish in sorted(intervals):
        active += max(0, finish - max(end, start))
        end = max(end, finish)
    return dict(calls=calls, tokens=tokens, unknown=unknown, cost=cost, unpriced=unpriced,
                participantSeconds=elapsed, activeSeconds=active, unfinished=missing)


def history(run):
    data = metrics(run["attempts"])
    events = run["events"]
    if events:
        end = events[-1]["time"] if run["status"] in reports.FINAL else int(time.time())
        data["elapsed"] = max(0, end - events[0]["time"])
        data["waiting"] = max(0, data["elapsed"] - data["activeSeconds"]) if not data["unfinished"] else None
    data["returns"] = sum(d["action"] == "return" for d in run["decisions"])
    data["accepted"] = run["status"] == "accepted"
    data["firstPass"] = (len(run["candidates"]) == 1 and not data["returns"] and not run["findings"]
                         if data["accepted"] else None)
    return data


def forecast(run, prior=()):
    cohort = comparable(run)
    samples = [history(old) for old in prior if old["status"] == "accepted" and comparable(old) == cohort]
    delivery = reports.delivery(run)
    submissions = run["submissions"]
    outstanding = [k for k in run["seats"] if k not in submissions]
    if run["status"] not in reports.FINAL and delivery and delivery.current.arbitrator and delivery.current.tally() != "arbitrator":
        outstanding = [k for k in outstanding if k != delivery.current.arbitrator.seat]
    minimum = len(outstanding) + int(run["planning"] and not run["plan"])
    if run["status"] in reports.FINAL or delivery and delivery.status()["ready"]:
        minimum = 0
    used = metrics(run["attempts"])
    risks = []
    if run["remaining"] is not None and run["remaining"] < minimum:
        risks.append("plannedPause")
    if reports.held(run) or any(not o.get("resolution") for o in run["objections"]):
        risks.append("teamHeld")
    if reports.open_findings(run):
        risks.append("critical")
    if used["unknown"] or used["unpriced"]:
        risks.append("unknownUsage")

    def interval(name, missing=None):
        values = [s[name] for s in samples if s.get(name) is not None and (not missing or not s[missing])]
        if len(values) < 3:
            return None
        return [min(values), max(values)]

    calls = interval("calls")
    low = used["calls"] + minimum
    return dict(minimum=minimum, seats=len(run["seats"]), ready=len(reports.ready(run)),
                calls=[low, max(low, calls[1]) if calls else None], seconds=interval("elapsed"),
                waiting=interval("waiting"), cost=interval("cost", "unpriced"), tokens=interval("tokens", "unknown"),
                samples=len(samples), firstPass=sum(s["firstPass"] for s in samples), risks=risks,
                confidence="medium" if len(samples) >= 5 else "low")


def report(team, run):
    from .team_learning import alternatives
    groups = {k: defaultdict(list) for k in ("member", "branch", "model", "effort", "purpose")}
    people = {s["id"]: s for s in run.get("retired", [])}
    people.update(run["seats"])
    for row in run["attempts"]:
        seat = row.get("seat", "unknown")
        parent = seat
        while parent in people and people[parent]["parent"] not in ("owner", "S1"):
            parent = people[parent]["parent"]
        groups["member"][seat].append(row)
        branch = row.get("branch")
        groups["branch"][branch[-2] if branch and len(branch) > 1 else parent].append(row)
        groups["model"][row.get("provider", "?") + " / " + row.get("model", "?")].append(row)
        groups["effort"][row.get("effort", "unknown") or "default"].append(row)
        groups["purpose"][purpose(row)].append(row)
    summary = {k: {name: metrics(items) for name, items in rows.items()} for k, rows in groups.items()}
    prior = team["runs"][:team["runs"].index(run)]
    now = forecast(run, prior)
    suggestions = ["noModelRank"]
    if now["ready"] > 1:
        suggestions.append("parallelHint")
    if "plannedPause" in now["risks"]:
        suggestions.append("reserveHint")
    if now["samples"] < 3:
        suggestions.append("needSamples")
    if now["seats"] > 1 and not any(s["grade"] not in GRADES for s in run["seats"].values()):
        suggestions.append("auditHint")
    inbox = Counter("decision" for o in run["objections"] if not o.get("resolution"))
    inbox["critical"] += len(reports.open_findings(run))
    inbox["decision"] += int(bool(reports.candidate(run)) and run["status"] not in reports.FINAL)
    inbox["decision"] += sum(row["outcome"]["status"] == "needsOwner" for row in run.get("receipts", {}).values())
    inbox["decision"] += int(bool(run["plan"] and run.get("mandate", {}).get("planApproval") and not run.get("planConfirmed")))
    inbox["critical"] += len(run.get("signals", {}))
    inbox["important"] += int(run["status"] == "paused")
    inbox["routine"] += len(reports.ready(run))
    inbox["info"] += len(run["events"])
    return dict(actual=history(run), initial=run.get("forecast"), latest=now, groups=summary, alternatives=alternatives(team, run),
                recommendations=suggestions, inbox=dict(inbox))


def optimize(run, queue):
    """Only reorder eligible peers with observed durations. Never infer identity or alter staffing."""
    from .team_learning import workload
    durations = defaultdict(list)
    for row in run["attempts"]:
        if row.get("status") == "submitted" and row.get("workload") and row.get("duration") is not None:
            durations[row["signature"], row["workload"], row.get("effort", "")].append(row["duration"])
    prediction = {}
    for seat, mode in queue:
        member = run["seats"][seat]
        effort = run.get("mandate", {}).get("efforts", {}).get(member["profile"], "")
        sample = durations[member["signature"], workload(run, seat, mode), effort]
        if len(sample) < 3:
            return queue, {}
        prediction[seat] = statistics.median(sample)
    return sorted(queue, key=lambda pair: -prediction[pair[0]]), prediction
