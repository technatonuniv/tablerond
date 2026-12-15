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
SECTIONS = ("roster", "brief", "memory", "skills", "history", "snapshots", "artifacts")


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
    for key in ("roster", "memory", "skills", "snapshots", "artifacts"):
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
        team_protocol.fields(item, "id workspace snapshot sha256 data", "provenance")
        key = valid_id(item["id"])
        ref = valid_id(item["workspace"]), version(item["snapshot"])
        require(key not in archives and ("snapshots" not in sections or ref in seen), "archiveInvalid")
        archives.add(key)
        content = base64.b64decode(item["data"], validate=True)
        require(len(content) <= jobs.MAX_ARTIFACT and files.fingerprint(content) == item["sha256"], "archiveInvalid")
    return value


def checkpoint_parts(team, run, parts):
    """Split large local milestones into independently verifiable portable records."""
    header = dict(format=1, team=team["id"], run=run["id"], name=team["name"], revision=team["revision"])

    def part(sections):
        raw = pack(dict(header, sections=sections))
        verify(raw)
        return dict(content=raw, size=len(raw.encode()), fingerprint=files.fingerprint(raw.encode()))

    # Preserve the usual single-file archive whenever it fits.
    if len(team_protocol.encode(parts).encode()) < MAX - 1024:
        return part(parts)
    records = []
    primary = subset(parts, "roster brief skills memory")
    if primary:
        records.append(part(primary))
    for name, value in parts.get("history", {}).items():
        if isinstance(value, list):
            block, size = [], 0
            for row in value:
                length = len(team_protocol.encode(row).encode()) + 1
                if size + length > MAX - 1024 and block:
                    records.append(part(dict(history={name: block})))
                    block, size = [], 0
                block.append(row)
                size += length
            if block:
                records.append(part(dict(history={name: block})))
        elif value:
            records.append(part(dict(history={name: value})))
    bases = {s["id"]: s for s in parts.get("snapshots", []) if s["version"] == "V1"}
    with_changes = set()
    for snapshot in parts.get("snapshots", []):
        if snapshot["version"] != "V1":
            records.append(part(dict(snapshots=[bases[snapshot["id"]], snapshot])))
            with_changes.add(snapshot["id"])
    for key in bases.keys() - with_changes:
        records.append(part(dict(snapshots=[bases[key]])))
    for artifact in parts.get("artifacts", []):
        records.append(part(dict(artifacts=[artifact])))
    require(records, "wsSize")
    return dict(records[0], more=records[1:])


def capture(ws, data, *, milestone=False):
    team_protocol.fields(data, "id revision run sections")
    chosen = data["sections"]
    require(type(chosen) is list and chosen and set(chosen) <= set(SECTIONS), "teamDecision")
    team = ws.teams.store.load(data["id"])
    run = next((r for r in team["runs"] if r["id"] == data["run"]), None)
    from .team_mandate import parallel_writes
    require(run and number(data["revision"]) and team["revision"] == data["revision"] and not run["active"]
            and not parallel_writes(run), "teamBusy")
    parts = {}
    if "roster" in chosen:
        parts["roster"] = [subset(s, "id grade parent specialty profile task after") for s in run["seats"].values()]
    if "brief" in chosen:
        parts["brief"] = subset(run, "objective exclusions language criteria review limits allowance plan agreements requirements categories difficulty")
        parts["brief"]["settings"] = subset(run.get("mandate", {}), "staffing planApproval targets grades instructions efforts resources")
    if "skills" in chosen:
        parts["skills"] = [subset(item, "name version purpose instructions tools inputs bindings digest")
                           for item in run.get("library", {}).values() if not item["revoked"]]
    if "memory" in chosen:
        parts["memory"] = [m for m in run.get("memory", []) if not m.get("deleted") and
                           (not m.get("expires") or m["expires"] > time.time())]
    if "history" in chosen:
        parts["history"] = subset(run, "submissions findings resolutions review_history meetings objections decisions operations disputes qualityHistory")
        parts["history"]["attempts"] = [subset(a, "id seat mode started finished status provider model usage version reply")
                                       for a in run["attempts"]]
    if "snapshots" in chosen or "artifacts" in chosen:
        for section in ("snapshots", "artifacts"):
            if section in chosen:
                parts[section] = []
        root = ws.store.root
        captured = set()
        required = set(run.get("copies", [])) | {s["workspace"] for s in run["sources"] if "workspace" in s}
        required.update(x["workspace"] for x in run.get("operations", []) if x.get("status") != "admitted")
        for folder in sorted(safeio.directory(root, root=ws.store.home).iterdir()) if root.exists() else ():
            if not ID.fullmatch(folder.name):
                continue
            with ws.store.lock(folder.name):
                try:
                    copy = ws.store.load(folder.name)
                except (KeyError, OSError, TypeError, ValueError):
                    require(folder.name not in required, "wsIntegrity")
                    continue
                binding = copy["binding"]
                if binding.get("team") != team["id"] or binding["run"] != run["id"]:
                    continue
                require(not copy["pending"] and copy["status"] not in ("creating", "quarantined"), "wsPending")
                captured.add(copy["id"])
                if "snapshots" in parts:
                    selected = {"V1", copy["current"]}
                    selected.update(a["snapshot"] for a in copy["artifacts"])
                    if copy["id"] in run.get("candidatesByCopy", {}):
                        selected.add(run["candidatesByCopy"][copy["id"]]["snapshot"])
                    for label in copy["versions"]:
                        if milestone and label not in selected:
                            continue
                        value = files.contents(ws.store.snapshot(copy, label))
                        parts["snapshots"].append(dict(id=copy["id"], version=label, files=value, digest=digest(value)))
                        require(milestone or len(team_protocol.encode(parts).encode()) <= MAX, "wsSize")
                if "artifacts" in parts:
                    for item in copy["artifacts"]:
                        raw = jobs.read(folder, item)
                        provenance = subset(item, "actor created profile name purpose version size parameters evidence accepted decisions")
                        parts["artifacts"].append(dict(subset(item, "id workspace snapshot sha256"),
                                                       provenance=provenance, data=base64.b64encode(raw).decode("ascii")))
                        require(milestone or len(team_protocol.encode(parts).encode()) <= MAX, "wsSize")
        require(required <= captured, "wsIntegrity")
    require(ws.teams.store.load(team["id"])["revision"] == team["revision"], "teamStale")
    if milestone:
        return checkpoint_parts(team, run, parts)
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
    if imported:
        if ws.teams.store.path(value["team"]).exists():
            active = ws.teams.store.load(value["team"])
            removed = {m["version"] for r in active["runs"] for m in r.get("memory", []) if m.get("deleted")}
            require(all(m.get("version") not in removed for m in value["sections"].get("memory", [])),
                    "memoryStale")
        require(not (target.parent / (digest(value) + ".deleted")).exists(), "teamRetained")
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
