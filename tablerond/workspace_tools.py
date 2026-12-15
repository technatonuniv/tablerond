"""Execute a single owner-approved request on a locked registration."""
from __future__ import annotations

import threading
import time

from . import team_protocol, team_tools, workspace_files as files, workspace_jobs as jobs
from .team_policy import JOBS, require
from .team_store import digest, uid

_JOB = threading.BoundedSemaphore(2)


def intent(record, action, actor, request, signature, kind, paths):
    return dict(id=uid(), action=action, actor=actor, request=request, input=signature,
                before=record["current"], kind=kind, paths=list(paths), receipt=digest([actor, request]))


def parse(data):
    team_protocol.fields(data, "id revision request")
    return team_protocol.tool(data["request"], native=isinstance(data["request"], dict))


def repeated(record, actor, call):
    item = record["receipts"].get(digest([actor, call[0]]))
    if item:
        require(item["input"] == digest(call), "wsDuplicate")
        return dict(request_id=call[0], duplicate=True, **item)


def prepare(store, record, snapshot, call):
    _, operation, version, args = call
    require(version == record["current"] and operation in record["tools"], "wsDenied")
    if operation in JOBS:
        team_protocol.fields(args, "profile")
        require(args["profile"] == ("checks" if operation == "run_tests" else "source"), "wsTests")
        require(record["profile"] == jobs.profile(record["paths"], record["tests"]), "wsTests")
        return team_tools.Plan(version, tuple(snapshot), {})
    paths = tuple(record["paths"])
    scope = team_tools.Scope(frozenset(record["tools"]), paths, tuple(record["write"]), paths)
    virtual = team_tools.Copy(files.contents(snapshot))
    virtual.current = version
    virtual.snapshots = {version: virtual.snapshots["V1"]}
    if operation in ("get_diff", "restore"):
        label = args.get("base" if operation == "get_diff" else "checkpoint")
        require(isinstance(label, str), "wsVersion")
        virtual.snapshots[label] = files.contents(store.snapshot(record, label))
    plan = virtual.prepare(operation, version, args, scope)
    require(set(plan.paths) <= set(paths), "wsPaths")
    if plan.files is not None:
        require(set(plan.paths) <= set(record["write"]) and plan.files.keys() <= set(paths), "wsPaths")
        require(all("\0" not in text for text in plan.files.values()), "wsBinary")
    return plan


def run_job(store, record, snapshot, pending):
    require(_JOB.acquire(blocking=False), "teamBusy")
    try:
        if pending["action"] == "run_tests":
            result = jobs.checks(snapshot, record["tests"], record["baseline"])
            record["checks"].append(dict(id=pending["id"], snapshot=record["current"], actor=pending["actor"],
                                         profile=record["profile"], **result))
            return {k: result[k] for k in ("status", "passed", "failed", "reviewRequired")} | {
                "regressions": [t["id"] for t in result["checks"] if t["regression"]]}
        artifact = jobs.retain(store.folder(record["id"]), record, snapshot, pending["id"], pending["actor"])
        record["artifacts"].append(artifact)
        return dict(status="pass", artifact=artifact["id"], size=artifact["size"], sha256=artifact["sha256"])
    finally:
        _JOB.release()


def publish(store, record, project, root, old, new, pending):
    store.begin(record, pending)
    try:
        if pending["kind"] == "apply":
            pending["staged"] = files.stage_transfer(root, old, new, pending["id"])
            store.save(record)
        files.publish(root, old, new, pending["id"], staged=pending.get("staged"))
    except (OSError, ValueError):
        # Even an error after the last write can mean the entire batch was published.
        if not store.reconcile(record, project, checked=True):
            raise ValueError("wsRollback") from None
    else:
        require(store.reconcile(record, project, checked=True), "wsRollback")


def execute(store, record, project, actor, call, verified, *, stop=None, deadline=None):
    root, snapshot = verified
    request, operation, label, args = call
    plan = prepare(store, record, snapshot, call)
    require(stop is None or not stop.is_set(), "teamCancelled")
    require(deadline is None or time.monotonic() < deadline, "batchDeadline")
    pending = intent(record, operation, actor, request, digest(call), "tool", plan.paths)
    if plan.files is not None:
        modes = {p: item["mode"] for p, item in snapshot.items()}
        tracked = record["modes"][label]
        git_modes = {p: tracked.get(p, record["git_modes"].get(p, "100644")) for p in plan.files}
        for entry in args["changes"] if operation == "apply_patch" else [dict(operation=operation, arguments=args)]:
            if entry["operation"] == "rename_file":
                params = entry["arguments"]
                modes[params["destination"]] = modes[params["path"]]
                git_modes[params["destination"]] = tracked.get(params["path"], "100644")
            elif entry["operation"] == "restore":
                old = store.snapshot(record, args["checkpoint"])
                modes.update({p: old[p]["mode"] for p in plan.paths if p in old})
                previous = record["modes"][args["checkpoint"]]
                git_modes.update({p: previous[p] for p in plan.paths if p in previous})
        new = {p: dict(text=text, mode=modes.get(p, files.mode_default())) for p, text in plan.files.items()}
        require(new != snapshot, "wsUnchanged")
        # A failed or interrupted attempt may have left an unreferenced evidence file.
        number = len(record["versions"]) + 1
        while (store.folder(record["id"]) / f"V{number}.json").exists():
            number += 1
        pending.update(kind="mutation", after=f"V{number}")
        record["modes"][pending["after"]] = git_modes if record["kind"] == "git" else {}
        store.stage(record, pending["after"], new)
        publish(store, record, project, root, snapshot, new, pending)
    else:
        if operation in JOBS:
            store.begin(record, pending)
            try:
                result = run_job(store, record, snapshot, pending)
            except (OSError, ValueError):
                store.finish(record, "failed", dict(snapshot=label))
                raise
        else:
            record["pending"] = pending
            record["revision"] += 1
            result = plan.result
        store.finish(record, "completed", dict(snapshot=label, **result))
    return dict(request_id=request, **record["receipts"][pending["receipt"]])
