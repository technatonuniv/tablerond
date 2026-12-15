"""Private registrations, journaled manifests and receipts for managed workspaces."""
from __future__ import annotations

import json
import os
import re
import shutil
import threading
import time
from contextlib import contextmanager

from . import config, safeio, team_tools, workspace_files as files, workspace_git as git
from .team_policy import require
from .team_store import ID, digest, valid_id

_LOCKS = [threading.RLock() for _ in range(32)]
MAX_RECORD = 16 * 1024 * 1024


def lock_order(key):
    return int(valid_id(key)[:2], 16) % len(_LOCKS), key


def space(path, count):
    require(shutil.disk_usage(path).free > count + 8 * 1024 * 1024, "wsDisk")


def version(value):
    require(isinstance(value, str) and re.fullmatch(r"V[1-9][0-9]{0,8}", value), "wsVersion")
    return value


class Registry:
    def __init__(self, demo):
        self.home = config.storage()
        self.root = self.home / ("copies-demo" if demo else "copies")

    def initialize(self):
        safeio.directory(self.home, create=True)
        safeio.directory(self.root, root=self.home, create=True)

    def path(self, key):
        return self.root / valid_id(key)

    def folder(self, key):
        return safeio.directory(self.path(key), root=self.home)

    @contextmanager
    def lock(self, key):
        self.initialize()
        key = valid_id(key)
        with _LOCKS[lock_order(key)[0]], safeio.data_lock(self.root / (key + ".lock")):
            yield

    def project_lock(self, project):
        # Shared between demo and normal servers and independent chat and team instances.
        return safeio.data_lock(self.home / ("publish-" + digest(os.path.normcase(str(project.resolve()))) + ".lock"))

    def write(self, path, item, *, replace=True):
        encoded = json.dumps(dict(item, checksum=digest(item)), ensure_ascii=False, allow_nan=False,
                             separators=(",", ":")).encode()
        require(len(encoded) <= MAX_RECORD, "wsSize")
        safeio.write_bytes(path, encoded, root=self.home, replace=replace)

    def read(self, path):
        item = safeio.load_json(safeio.read_bytes(path, MAX_RECORD, root=self.home))
        require(isinstance(item, dict) and item.pop("checksum", None) == digest(item), "wsIntegrity")
        return item

    def load(self, key):
        record = self.read(self.folder(key) / "record.json")
        require(record.get("format") == 1 and record.get("id") == key, "wsIntegrity")
        return record

    def save(self, record, *, create=False):
        self.write(self.folder(record["id"]) / "record.json", record, replace=not create)

    def snapshot(self, record, key=None):
        label = version(key or record["current"])
        expected = record["versions"].get(label)
        require(expected, "wsVersion")
        value = self.read(self.folder(record["id"]) / (label + ".json"))
        require(value["workspace"] == record["id"] and value["version"] == label
                and digest(value["files"]) == expected, "wsIntegrity")
        return value["files"]

    def stage(self, record, label, value):
        team_tools.validate(files.contents(value))
        require(value.keys() <= set(record["paths"]) and all("\0" not in f["text"] for f in value.values()), "wsPaths")
        path = self.folder(record["id"]) / (version(label) + ".json")
        space(path.parent, 2 * MAX_RECORD)
        data = dict(workspace=record["id"], version=label, files=value)
        self.write(path, data, replace=False)
        require(self.read(path) == data, "wsIntegrity")
        record["versions"][label] = digest(value)

    def copy_root(self, record, project, *, checked=False):
        folder = self.folder(record["id"])
        root = safeio.directory(folder / "tree", root=folder)
        require(files.identity(root) == record["identity"], "wsIdentity")
        if record["kind"] == "git" and not checked:
            require(record["git"]["branch"] == "tablerond/copy-" + record["id"], "wsIdentity")
            git.verify(project, root, record["git"], record["base"])
        return root

    def verify(self, record, project):
        require(record["status"] == "open" and not record["pending"], "wsClosed")
        root = self.copy_root(record, project)
        snapshot = self.snapshot(record)
        files.verify(root, snapshot, git=record["kind"] == "git", allowed=record["paths"])
        return root, snapshot

    def begin(self, record, pending):
        require(not record["pending"], "wsPending")
        record["pending"] = pending
        record["revision"] += 1
        self.save(record)

    def finish(self, record, status, result):
        intent = record["pending"]
        record["events"].append(dict(id=intent["id"], action=intent["action"], time=int(time.time()),
                                     actor=intent["actor"], before=intent["before"], after=record["current"],
                                     paths=intent.get("paths", []), status=status))
        record["receipts"][intent["receipt"]] = dict(input=intent["input"], status=status, result=result)
        if intent["kind"] in ("tool", "mutation") and intent["actor"] != "owner":
            record["last"] = dict(actor=intent["actor"], snapshot=record["current"],
                                  result=dict(request_id=intent["request"], status=status, output=result))
        record["pending"] = None
        self.save(record)

    def reconcile(self, record, project, *, checked=False):
        intent = record["pending"]
        require(intent and record["status"] == "open", "wsPending")
        try:
            if intent["kind"] == "mutation":
                root = self.copy_root(record, project, checked=checked)
                old = self.snapshot(record, intent["before"])
                new = self.snapshot(record, intent["after"])
                complete = files.reconcile(root, old, new, intent["id"])
                files.verify(root, new if complete else old, git=record["kind"] == "git", allowed=record["paths"])
                if complete:
                    record["current"] = intent["after"]
                    record["review"] = None
                else:
                    # Keep the failed proposal on disk without making it a restorable checkpoint.
                    del record["versions"][intent["after"]]
                    record["modes"].pop(intent["after"], None)
            elif intent["kind"] == "apply":
                root = project
                require(files.identity(root) == intent["identity"], "wsIdentity")
                complete = files.reconcile(root, intent["old"], intent["new"], intent["id"],
                                           staged=intent.get("staged", {}))
                if complete:
                    require(digest(files.manifest(root, record["paths"])) == intent["projected"], "wsConflict")
                record["transfers"].append(dict(action="apply", snapshot=intent["before"], complete=complete))
                if complete:
                    record["status"] = "applied"
            else:
                raise ValueError("wsConflict")
        except (ValueError, KeyError, OSError):
            record["status"] = "quarantined"
            self.save(record)
            raise ValueError("wsConflict") from None
        self.finish(record, "applied" if complete else "rolled_back",
                    dict(snapshot=record["current"], changed=intent["paths"] if complete else []))
        return complete

    def index(self, binding):
        if not self.root.exists():
            return []
        rows = []
        for folder in safeio.directory(self.root, root=self.home).iterdir():
            if not ID.fullmatch(folder.name):
                continue
            try:
                with self.lock(folder.name):
                    record = self.load(folder.name)
                    if record["binding"] == binding:
                        rows.append(dict(id=folder.name, status=record["status"], current=record["current"],
                                         pending=bool(record["pending"]), created=record["created"], kind=record["kind"]))
            except (OSError, KeyError, ValueError):
                continue
        return sorted(rows, key=lambda x: -x["created"])
