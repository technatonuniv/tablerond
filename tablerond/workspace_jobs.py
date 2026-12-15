"""Fixed, bounded jobs on snapshot values. No project code or user command is executed."""
from __future__ import annotations

import io
import sys
import time
import zipfile

from . import safeio, team_protocol as protocol, workspace_files as files
from .team_policy import require
from .team_store import digest

VERSION = "snapshot-1"
CHECKS = ("json", "exists", "absent", "contains", "exact")
MAX_ARTIFACT = 4 * 1024 * 1024


def profile(paths, tests):
    require(type(tests) is list and len(tests) <= 100, "wsTests")
    for test in tests:
        protocol.fields(test, "path check", "expected")
        require(test["path"] in paths and test["check"] in CHECKS, "wsTests")
        value = test.get("expected")
        if test["check"] in ("contains", "exact"):
            require(type(value) is str and len(value) <= 4096 and (value or test["check"] == "exact"), "wsTests")
        else:
            require("expected" not in test, "wsTests")
    require(len(protocol.encode(tests).encode()) <= 65536, "wsTests")
    return digest([VERSION, sys.platform, sys.version_info[:2], paths, tests])


def checks(snapshot, tests, baseline=None):
    results = []
    started = time.monotonic()
    for i, test in enumerate(tests):
        kind, path = test["check"], test["path"]
        body = snapshot.get(path, {}).get("text")
        if kind == "json":
            try:
                require(body is not None, "wsTests")
                safeio.load_json(body.encode())
                passed = True
            except (ValueError, RecursionError):
                passed = False
        elif kind == "exists":
            passed = body is not None
        elif kind == "absent":
            passed = body is None
        elif kind == "contains":
            passed = body is not None and test["expected"] in body
        else:
            passed = body == test["expected"]
        result = "pass" if passed else "fail"
        previous = baseline["checks"][i]["status"] if baseline else None
        results.append(dict(id=f"C{i+1}", path=path, check=kind, status=result, previous=previous,
                            regression=previous == "pass" and not passed))
    failed = sum(r["status"] == "fail" for r in results)
    return dict(status=("fail" if failed else "pass") if results else "unverified", checks=results,
                failed=failed, passed=len(results) - failed, duration=time.monotonic() - started,
                environment=VERSION, platform=sys.platform)


def archive(snapshot):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_STORED) as output:
        for name, item in sorted(snapshot.items()):
            # Fixed metadata makes revalidation independent of the host and timestamp.
            info = zipfile.ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100600 << 16
            output.writestr(info, item["text"].encode())
    raw = buffer.getvalue()
    require(len(raw) <= MAX_ARTIFACT, "wsSize")
    with zipfile.ZipFile(io.BytesIO(raw)) as review:
        require(review.namelist() == sorted(snapshot) and review.testzip() is None, "wsIntegrity")
    return raw


def retain(folder, record, snapshot, key, actor):
    raw = archive(snapshot)
    item = dict(id=key, workspace=record["id"], snapshot=record["current"], base=record["base"],
                actor=actor, created=int(time.time()), size=len(raw), sha256=files.fingerprint(raw),
                profile=record["profile"], kind="source-zip", accepted=False)
    safeio.write_bytes(folder / (key + ".zip"), raw, root=folder, replace=False)
    read(folder, item)
    return item


def read(folder, item):
    raw = safeio.read_bytes(folder / (item["id"] + ".zip"), MAX_ARTIFACT, root=folder)
    require(len(raw) == item["size"] and files.fingerprint(raw) == item["sha256"], "wsIntegrity")
    return raw
