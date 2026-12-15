"""Private, versioned Team snapshots. No project file is a source of scheduler state."""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import shutil
import threading
import time
from contextlib import contextmanager

from . import config, safeio
from .team_policy import number, require

ID = re.compile("[0-9a-f]{24}")
MAX_TEAM = 32 * 1024 * 1024
MARGIN = 4 * 1024 * 1024
_LOCKS = [threading.RLock() for _ in range(32)]


def uid():
    return secrets.token_hex(12)


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def valid_id(key):
    require(isinstance(key, str) and ID.fullmatch(key), "teamId")
    return key


def record(team, action, actor="owner", *, subject=None, **details):
    run = subject if subject is not None else team["runs"][-1]
    run["events"].append(dict(id=uid(), time=int(time.time()), actor=actor, action=action,
                              previous=team["revision"], **details))
    team["revision"] += 1


class Store:
    def __init__(self, demo):
        self.home = config.storage()
        self.root = self.home / ("teams-demo" if demo else "teams")

    def directory(self):
        safeio.directory(self.home, create=True)
        return safeio.directory(self.root, root=self.home, create=True)

    def path(self, key, suffix=".json"):
        return self.root / (valid_id(key) + suffix)

    def load(self, key):
        # Windows readers can prevent os.replace while their handles are open. Share the
        # short transaction lock across inspectors, pollers and writers on every platform.
        with self.transaction(key) as data:
            return data

    def _read(self, key):
        data = safeio.load_json(safeio.read_bytes(self.path(key), MAX_TEAM, root=self.home))
        require(isinstance(data, dict) and data.get("format") == 1 and data.get("id") == key and
                isinstance(data.get("runs"), list) and data["runs"] and number(data.get("revision")) and
                isinstance(data.get("roster"), list) and isinstance(data.get("name"), str), "teamFormat")
        require(data.pop("checksum", None) == digest(data), "teamIntegrity")
        return data

    def save(self, data, *, create=False, reserve=False):
        # Expired content is hidden immediately. Scrub it on the next authorized write,
        # retaining the decision's scope until the owner resolves it.
        now = int(time.time())
        for run in data["runs"]:
            for note in run.get("memory", []):
                if note.get("expires") and note["expires"] <= now:
                    note.update(text="", evidence="", conditions="", expired=True)
        encoded = json.dumps(dict(data, checksum=digest(data)), ensure_ascii=False,
                             separators=(",", ":"), allow_nan=False).encode()
        # Leave room for the pending response and recovery records before spending any quota.
        margin = MARGIN if reserve else 0
        require(len(encoded) + margin < MAX_TEAM and
                shutil.disk_usage(self.root).free > len(encoded) + margin, "teamSpace")
        safeio.write_bytes(self.path(data["id"]), encoded, root=self.home, replace=not create)

    def has_space(self, key=None):
        # A first preflight may precede creation of the portable data folder.
        parent = self.root
        while not parent.exists() and parent.parent != parent:
            parent = parent.parent
        size = safeio.regular(self.path(key)).st_size if key else 0
        return size + MARGIN < MAX_TEAM and shutil.disk_usage(parent).free > size + MARGIN

    @contextmanager
    def transaction(self, key, revision=None):
        """Short updates only. No waiting on a participant while holding the state lock."""
        self.directory()
        path = self.path(key, ".lock")
        with _LOCKS[int(key[:2], 16) % len(_LOCKS)], safeio.data_lock(path):
            data = self._read(key)
            if revision is not None:
                require(number(revision) and revision == data["revision"], "teamStale")
            yield data

    def claim(self, key):
        """The nonblocking scheduler lease is distinct from the short transaction lock."""
        handle = safeio.data_lock(self.path(key, ".controller"), blocking=False)
        try:
            handle.__enter__()
        except OSError:
            raise ValueError("teamBusy") from None
        return handle

    def abandoned(self, key):
        try:
            handle = self.claim(key)
        except ValueError:
            return False
        handle.__exit__(None, None, None)
        return True

    def index(self, recoverable=None):
        if not self.root.exists():
            return []
        rows = []
        for path in self.directory().glob("*.json"):
            if not ID.fullmatch(path.stem):
                continue
            try:
                with self.transaction(path.stem) as team:
                    last = team["runs"][-1]
                    status = last["status"]
                    if status == "ready" and recoverable and recoverable(team, last):
                        status = "paused"
                rows.append(dict(id=path.stem, name=team["name"], revision=team["revision"],
                                 count=len(team["runs"]), status=status, updated=last["events"][-1]["time"]))
            except (OSError, ValueError, KeyError, TypeError, IndexError):
                rows.append(dict(id=path.stem, status="damaged", updated=0))
        return sorted(rows, key=lambda x: -x["updated"])
