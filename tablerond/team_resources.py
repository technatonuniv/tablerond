"""Run and subtree admission. Costs use the same integer unit as the provider ledger."""
from __future__ import annotations

import time
from copy import deepcopy

from .team_policy import GRADES, number, require
from .team_protocol import fields
from .team_store import digest

COUNTERS = ("calls", "tokens", "cost", "operations", "jobs")
PURPOSES = ("integration", "review", "correction", "delivery")
DEFAULTS = dict(deadline=None, seconds=None, parallel=None, milestone="", failures=3, cycles=3,
                caps={}, branches={}, reserves={}, strict=[], disconnected=False)


def lineage(run, seat):
    chain = []
    while seat != "owner":
        require(seat in run["seats"] and seat not in chain, "teamRoster")
        chain.append(seat)
        seat = run["seats"][seat]["parent"]
    return chain


def counts(values, *, allow_zero=False):
    fields(values, "", " ".join(COUNTERS))
    require(all(v is None or number(v, 0 if allow_zero else 1) and v <= 2**53-1 for v in values.values()),
            "teamAllowance")


def configure(run, data):
    fields(data, "", " ".join(DEFAULTS))
    value = {**deepcopy(DEFAULTS), **deepcopy(data)}
    for key in ("deadline", "seconds", "parallel", "failures", "cycles"):
        require(value[key] is None or number(value[key]) and value[key] < 2**53, "teamAllowance")
    require(value["milestone"] in ("", "plan", "report", "audit", "delivery") and
            type(value["disconnected"]) is bool, "teamAllowance")
    counts(value["caps"])
    fields(value["branches"], "", " ".join(run["seats"]))
    for limits in value["branches"].values():
        counts(limits)
    fields(value["reserves"], "", " ".join(PURPOSES))
    for limits in value["reserves"].values():
        counts(limits, allow_zero=True)
    for counter in COUNTERS:
        reserved = sum(p.get(counter) or 0 for p in value["reserves"].values())
        maximum = value["caps"].get(counter)
        require(maximum is None or reserved <= maximum, "teamAllowance")
    require(type(value["strict"]) is list and set(value["strict"]) <= {"tokens", "cost", "invocations"},
            "teamAllowance")
    run["resources"] = value


def purpose(run, seat, mode):
    if run["seats"][seat]["grade"] not in GRADES:
        return "review"
    if mode == "report":
        return "delivery"
    if mode == "integration":
        return mode
    if mode == "recheck" or seat in run["directions"]:
        return "correction"
    return "deliveryWork"


def charges(attempt):
    usage = attempt.get("usage", {})
    if usage.get("sent") is False:
        return {}
    values = {"calls": 1}
    for metric, reported, fallback in (("cost", "estimated", "reserved"), ("tokens", "tokens", "tokenBound")):
        actual = usage.get(reported)
        values[metric] = actual if actual is not None else attempt.get(fallback)
    return values


def records(run):
    for entry in run["attempts"]:
        yield entry, charges(entry)
    for entry in run.get("operations", []):
        yield entry, {"operations": 1, "jobs": int(entry["action"] in ("build", "run_tests"))}


def totals(run, branch=None, category=None):
    result = dict.fromkeys(COUNTERS, 0)
    for entry, row in records(run):
        if branch and branch not in entry.get("branch", [entry.get("seat")]):
            continue
        if category and entry.get("purpose") != category:
            continue
        for key, amount in row.items():
            if amount is None:
                result[key] = None
            elif result[key] is not None:
                result[key] += amount
    return result


def active_seconds(run):
    # A monotonic interval is captured at admission and settled with the attempt.
    # Overlapping requests are counted only once, including parallel workspaces.
    intervals = []
    for row in run["attempts"]:
        if "started" not in row:
            continue
        start = row["started"]
        if row.get("status") == "active" and "startedClock" in row:
            duration = time.monotonic() - row["startedClock"]
        else:
            duration = row.get("duration", row.get("finished", time.time()) - start)
        intervals.append((start, start + max(0, duration)))
    active = last = 0
    for start, finish in sorted(intervals):
        active += max(0, finish - max(last, start))
        last = max(last, finish)
    return active


def check_time(run):
    policy = run.get("resources", DEFAULTS)
    if policy["deadline"]:
        require(time.time() < policy["deadline"], "batchDeadline")
    if policy["seconds"]:
        require(active_seconds(run) < policy["seconds"], "batchDeadline")


def exhausted(run, branch=None):
    value = run.get("resources", DEFAULTS)
    limits = value["caps"] if not branch else value["branches"].get(branch, {})
    if not any(n is not None for n in limits.values()):
        return False
    used = totals(run, branch)
    return any(used[k] is None or used[k] >= n for k, n in limits.items() if n is not None)


def can_start(run, seat):
    check_time(run)
    require(not any(exhausted(run, s) for s in [None, *lineage(run, seat)]), "teamResource")


def check(run, seat, mode, increment, *, demo=False):
    policy = run.get("resources", DEFAULTS)
    can_start(run, seat)
    if "calls" in increment:
        require(run["remaining"] != 0, "teamPaused")
        # No text adapter attests backend inference count, tokenization or final billing.
        require(demo or not policy["strict"], "teamStrict")
        parallel = policy["parallel"]
        require(not parallel or sum(a["status"] == "active" for a in run["attempts"]) < parallel, "teamBusy")
    category = purpose(run, seat, mode)
    for branch in [None, *lineage(run, seat)]:
        caps = policy["caps"] if not branch else policy["branches"].get(branch, {})
        if not caps and (branch or not policy["reserves"]):
            continue
        used = totals(run, branch)
        for key, amount in increment.items():
            protected = 0
            if not branch:
                for purpose_name, value in policy["reserves"].items():
                    if purpose_name != category and value.get(key):
                        spent = totals(run, category=purpose_name)[key]
                        protected += max(0, value[key] - (spent or 0))
                if key == "calls" and run["remaining"] is not None:
                    require(amount + protected <= run["remaining"], "teamReserve")
            if caps.get(key) is not None:
                require(used[key] is not None and amount is not None and
                        used[key] + amount + protected <= caps[key], "teamResource")


def estimate(run, ctx):
    card = ctx["card"]
    demo = card["transport"] == "demo"
    limit = 0 if demo else len(ctx["prompt"].encode()) + ctx.get("overhead", 0) + 256 + card["maximum"]
    cost = ctx["reserve"] if ctx["reserve"] or demo or card.get("local") else None
    check(run, ctx["seat"], ctx["mode"], dict(calls=1, tokens=limit, cost=cost), demo=demo)
    return dict(tokenBound=limit, purpose=purpose(run, ctx["seat"], ctx["mode"]),
                branch=lineage(run, ctx["seat"]), assignment=run["seats"][ctx["seat"]]["assignment"],
                effort=card.get("effort", ""), startedClock=time.monotonic())


def finish(run, attempt, *, finished_clock=None):
    if "startedClock" in attempt:
        attempt["duration"] = max(0, (finished_clock or time.monotonic()) - attempt.pop("startedClock"))
    policy = run.get("resources", DEFAULTS)
    if run["status"] in ("stopped", "accepted"):
        return
    reason = None
    if policy["milestone"] == attempt.get("mode") and attempt["status"] == "submitted":
        reason = "batchMilestone"
    if policy["milestone"] == "delivery":
        from .team_reports import delivery
        candidate = delivery(run)
        if candidate and candidate.status()["ready"]:
            reason = "batchMilestone"
    try:
        check_time(run)
    except ValueError:
        reason = "batchDeadline"
    if exhausted(run):
        reason = "teamResource"
    if reason:
        run.update(status="paused", pauseReason=reason)
    if attempt.get("seat"):
        monitor(run, attempt)


def monitor(run, attempt):
    policy = run.get("resources", DEFAULTS)
    seat = attempt["seat"]
    history = [a for a in run["attempts"] if a.get("seat") == seat and
               a.get("mode") == attempt["mode"] and a["status"] != "active"]
    count = policy["failures"]
    cycle = policy["cycles"]
    reason = ""
    if count and len(history) >= count and all(a["status"] in ("failed", "interrupted") for a in history[-count:]):
        reason = "teamRepeated"
        history = history[-count:]
    elif cycle and len(history) >= cycle * 2:
        history = history[-cycle * 2:]
        values = [digest(a.get("reply")) for a in history]
        if all(a.get("reply") for a in history) and values == values[:2] * cycle:
            reason = "teamCycleRisk"
    if reason:
        run.setdefault("signals", {})[seat] = dict(reason=reason, attempts=[a["id"] for a in history],
            usage=totals(run, seat), manager=run["seats"][seat]["parent"], options=["return", "staff", "hold"])


def move(run, origin, destination, metric, amount):
    """Only unused sibling budgets can move. A subtree cap never adds to the global pool."""
    require(metric in COUNTERS and number(amount) and origin != destination and
            run["seats"][origin]["parent"] == run["seats"][destination]["parent"] and
            all(run["seats"][s]["grade"] in GRADES for s in (origin, destination)), "teamResource")
    limits = run["resources"]["branches"]
    source, target = limits.get(origin, {}).get(metric), limits.get(destination, {}).get(metric)
    used = totals(run, origin)[metric]
    require(source is not None and target is not None and used is not None and
            source - amount >= max(1, used), "teamResource")
    limits[origin][metric] -= amount
    limits[destination][metric] += amount
    require(limits[destination][metric] < 2**53, "teamResource")
    run["mandate"]["resources"]["branches"] = deepcopy(limits)
