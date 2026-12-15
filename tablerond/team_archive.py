"""Portable, inert checkpoint data. Passwords and encryption stay in the local browser."""
from __future__ import annotations

import base64
import json
import tempfile
import time
from pathlib import Path

from . import safeio, team_protocol, team_tools, workspace_files as files, workspace_jobs as jobs
from .team_policy import number, require
from .team_store import ID, digest, uid, valid_id
from .workspace_store import space, version

MAX = 16 * 1024 * 1024
SECTIONS = ("roster", "brief", "memory", "history", "snapshots", "artifacts")


def subset(value, keys):
    return {k: value[k] for k in keys.split() if k in value}


def pack(value):
    raw = team_protocol.encode(dict(value, checksum=digest(value)))
    require(len(raw.encode()) <= MAX, "wsSize")
    return raw


def verify(raw):
    require(type(raw) is str and len(raw.encode()) <= MAX, "archiveInvalid")
    value = safeio.load_json(raw.encode())
    require(isinstance(value, dict) and value.pop("checksum", None) == digest(value), "archiveInvalid")
    team_protocol.fields(value, "format team run name revision sections")
    require(value["format"] == 1 and number(value["revision"]), "archiveInvalid")
    valid_id(value["team"])
    valid_id(value["run"])
    sections = value["sections"]
    require(type(value["name"]) is str and type(sections) is dict and sections and sections.keys() <= set(SECTIONS),
            "archiveInvalid")
    for key in ("roster", "memory", "snapshots", "artifacts"):
        items = sections.get(key, [])
        require(type(items) is list and all(type(i) is dict for i in items), "archiveInvalid")
    for key in ("brief", "history"):
        require(type(sections.get(key, {})) is dict, "archiveInvalid")
    require(len(sections.get("snapshots", [])) <= 4096 and len(sections.get("artifacts", [])) <= 4096, "wsSize")
    seen, archives = set(), set()
    count = 0
    for item in sections.get("snapshots", []):
        team_protocol.fields(item, "id version files digest")
        ref = valid_id(item["id"]), version(item["version"])
        require(ref not in seen and type(item["files"]) is dict, "archiveInvalid")
        seen.add(ref)
        count += len(item["files"])
        require(count <= 16384, "wsSize")
        require(digest(item["files"]) == item["digest"], "archiveInvalid")
        files.names(list(item["files"]), empty=True)
        team_tools.validate(item["files"])
        require(all("\0" not in text for text in item["files"].values()), "archiveInvalid")
    require(all((copy, "V1") in seen for copy, _ in seen), "archiveInvalid")
    for item in sections.get("artifacts", []):
        team_protocol.fields(item, "id workspace snapshot sha256 data")
        key = valid_id(item["id"])
        ref = valid_id(item["workspace"]), version(item["snapshot"])
        require(key not in archives and ("snapshots" not in sections or ref in seen), "archiveInvalid")
        archives.add(key)
        content = base64.b64decode(item["data"], validate=True)
        require(len(content) <= jobs.MAX_ARTIFACT and files.fingerprint(content) == item["sha256"], "archiveInvalid")
    return value


def capture(ws, data):
    team_protocol.fields(data, "id revision run sections")
    chosen = data["sections"]
    require(type(chosen) is list and chosen and set(chosen) <= set(SECTIONS), "teamDecision")
    team = ws.teams.store.load(data["id"])
    run = next((r for r in team["runs"] if r["id"] == data["run"]), None)
    require(run and number(data["revision"]) and team["revision"] == data["revision"] and not run["active"], "teamBusy")
    parts = {}
    if "roster" in chosen:
        parts["roster"] = [subset(s, "id grade parent specialty profile task after") for s in run["seats"].values()]
    if "brief" in chosen:
        parts["brief"] = subset(run, "objective exclusions language criteria review limits allowance plan agreements requirements")
    if "memory" in chosen:
        parts["memory"] = [m for m in run.get("memory", []) if not m.get("deleted") and
                           (not m.get("expires") or m["expires"] > time.time())]
    if "history" in chosen:
        parts["history"] = subset(run, "submissions findings resolutions review_history meetings objections decisions")
        parts["history"]["attempts"] = [subset(a, "id seat mode started finished status provider model usage version reply")
                                       for a in run["attempts"]]
    if "snapshots" in chosen or "artifacts" in chosen:
        for section in ("snapshots", "artifacts"):
            if section in chosen:
                parts[section] = []
        root = ws.store.root
        captured = set()
        for folder in safeio.directory(root, root=ws.store.home).iterdir() if root.exists() else ():
            if not ID.fullmatch(folder.name):
                continue
            with ws.store.lock(folder.name):
                copy = ws.store.load(folder.name)
                binding = copy["binding"]
                if binding.get("team") != team["id"] or binding["run"] != run["id"]:
                    continue
                require(not copy["pending"] and copy["status"] not in ("creating", "quarantined"), "wsPending")
                captured.add(copy["id"])
                if "snapshots" in parts:
                    for label in copy["versions"]:
                        value = files.contents(ws.store.snapshot(copy, label))
                        parts["snapshots"].append(dict(id=copy["id"], version=label, files=value, digest=digest(value)))
                        require(len(team_protocol.encode(parts).encode()) <= MAX, "wsSize")
                if "artifacts" in parts:
                    for item in copy["artifacts"]:
                        raw = jobs.read(folder, item)
                        parts["artifacts"].append(dict(subset(item, "id workspace snapshot sha256"),
                                                       data=base64.b64encode(raw).decode("ascii")))
                        require(len(team_protocol.encode(parts).encode()) <= MAX, "wsSize")
        require(all(s["workspace"] in captured for s in run["sources"] if "workspace" in s), "wsIntegrity")
    require(ws.teams.store.load(team["id"])["revision"] == team["revision"], "teamStale")
    raw = pack(dict(format=1, team=team["id"], run=run["id"], name=team["name"],
                    revision=team["revision"], sections=parts))
    verify(raw)
    return dict(content=raw, size=len(raw.encode()), fingerprint=files.fingerprint(raw.encode()))


def directory(ws):
    ws.store.initialize()
    return safeio.directory(ws.store.home / ("archives-demo" if ws.teams.demo else "archives"),
                            root=ws.store.home, create=True)


def path(ws, key):
    return directory(ws) / (valid_id(key) + ".json")


def save(ws, data, *, imported=False):
    team_protocol.fields(data, "content fingerprint")
    raw = data["content"]
    value = verify(raw)
    require(files.fingerprint(raw.encode()) == data["fingerprint"], "archiveInvalid")
    key = uid()
    target = path(ws, key)
    space(target.parent, len(raw.encode()))
    # Imported records are never placed in the scheduler namespace. Even a forged
    # manifest cannot choose a local path, enable a profile or create a live session.
    safeio.write_bytes(target, raw.encode(), root=ws.store.home, replace=False)
    require(verify(safeio.read_bytes(target, MAX, root=ws.store.home).decode()) == value, "archiveInvalid")
    return dict(id=key, imported=imported, status="paused", fingerprint=data["fingerprint"])


def checkpoint(ws, data):
    team_protocol.fields(data, "id revision run sections fingerprint")
    value = capture(ws, {k: v for k, v in data.items() if k != "fingerprint"})
    require(value["fingerprint"] == data["fingerprint"], "teamStale")
    return save(ws, subset(value, "content fingerprint"))


def index(ws, query):
    items = []
    for item in directory(ws).glob("*.json"):
        if not ID.fullmatch(item.stem):
            continue
        try:
            raw = safeio.read_bytes(item, MAX, root=ws.store.home).decode()
            value = verify(raw)
            if query.get("team") and value["team"] != query["team"]:
                continue
            items.append(dict(id=item.stem, name=value["name"], run=value["run"], sections=list(value["sections"]),
                              created=int(item.stat().st_mtime), size=len(raw.encode()), status="paused"))
        except (ValueError, KeyError, TypeError, OSError, AttributeError):
            items.append(dict(id=item.stem, status="damaged"))
    return dict(items=sorted(items, key=lambda x: -x.get("created", 0)))


def inspect(ws, data):
    team_protocol.fields(data, "id", "test")
    raw = safeio.read_bytes(path(ws, data["id"]), MAX, root=ws.store.home).decode()
    value = verify(raw)
    count = 0
    if data.get("test"):
        for item in value["sections"].get("snapshots", []):
            with tempfile.TemporaryDirectory(dir=directory(ws)) as tmp:
                folder = Path(tmp)
                snapshot = {p: dict(text=text, mode=files.mode_default()) for p, text in item["files"].items()}
                files.publish(folder, {}, snapshot, uid())
                files.verify(folder, snapshot)
                count += 1
    return dict(content=raw, verified=count, checked=int(time.time()), fingerprint=files.fingerprint(raw.encode()))


def restore(ws, data):
    try:
        return save(ws, data, imported=True)
    except (ValueError, KeyError, AttributeError, TypeError, OverflowError, RecursionError, json.JSONDecodeError):
        raise ValueError("archiveInvalid") from None


def rebind(ws, data, key):
    """Treat imported text as inert input. Grant no edit, job, session or recipient permissions."""
    team_protocol.fields(data, "id workspace version binding")
    archive = verify(safeio.read_bytes(path(ws, data["id"]), MAX, root=ws.store.home).decode())
    entry = next((s for s in archive["sections"].get("snapshots", []) if
                  s["id"] == data["workspace"] and s["version"] == data["version"]), None)
    require(entry, "wsVersion")
    original = next((s for s in archive["sections"]["snapshots"] if
                     s["id"] == entry["id"] and s["version"] == "V1"), None)
    require(original, "archiveInvalid")
    paths = sorted(entry["files"].keys() | original["files"].keys())
    options = dict(binding=data["binding"], tools=["list_files", "read_file", "get_diff", "search_code"],
                   paths=paths, write=[], tests=[])
    plan, old, _ = ws._plan(options, key)
    merged = {name: dict(text=text, mode=old.get(name, {}).get("mode", files.mode_default()))
              for name, text in entry["files"].items()}
    # A portable restore never imports the previous device's absolute path or file permissions.
    result = dict(plan=plan, digest=entry["digest"], archive=digest(archive), original=original["digest"],
                  changed=files.changed(files.contents(old), original["files"]))
    return result, options, old, merged


def rebind_preview(ws, data):
    if "cursor" in data:
        team_protocol.fields(data, "cursor")
        data, key, fingerprint, offset = ws.teams._consume("restore-page", data["cursor"])
    else:
        key, fingerprint, offset = uid(), None, 0
    result, _, base, combined = rebind(ws, data, key)
    current = digest(result)
    require(fingerprint is None or fingerprint == current, "wsChanged")
    chunks = team_tools.comparison(base.keys() | combined.keys(), files.contents(base), files.contents(combined),
                                   "project", "recovered")
    page = team_tools.page(chunks, dict(offset=offset))
    if page["next"] is not None:
        result["cursor"] = ws.teams._ticket("restore-page", (data, key, current, page["next"]))
    else:
        result["token"] = ws.teams._ticket("restore-copy", (data, key, current))
    return dict(result, page=page)


def rebind_create(ws, data):
    team_protocol.fields(data, "token")
    inputs, key, signature = ws.teams._consume("restore-copy", data["token"])
    result, options, _, snapshot = rebind(ws, inputs, key)
    require(digest(result) == signature, "wsChanged")
    plan = result["plan"]
    token = ws.teams._ticket("ws-create", (options, key, digest(plan)))
    provenance = dict(archive=result["archive"], workspace=inputs["workspace"], snapshot=inputs["version"])
    return ws.create(dict(token=token, kind=plan["kind"]), integration=(provenance, snapshot))
