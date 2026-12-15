"""Fixed, bounded jobs on snapshot values. No project code or user command is executed."""
from __future__ import annotations

import io
import re
import sys
import time
import zipfile

from . import safeio, team_protocol as protocol, workspace_files as files
from .team_policy import require
from .team_store import digest

VERSION = "snapshot-1"
CHECKS = ("json", "exists", "absent", "contains", "exact")
MAX_ARTIFACT = 4 * 1024 * 1024
HARNESS = re.compile(r"(?:^|[/_.-])(?:tests?|specs?|fixtures?|snapshots?|mocks?|conftest|pytest|"
                     r"coverage|tox|noxfile|pyproject|package|makefile|ci|gradle|requirements)(?:$|[/_.-])", re.I)
SIGNALS = {"cases": r"\b(?:test_\w+|test|it|describe)\s*\(", "assertions": r"\b(?:assert\w*|expect|should)\b",
           "disabled": r"\b(?:skip\w*|xfail|todo|disabled|ignore|xit|xdescribe)\b"}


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


def harness(snapshot):
    # Changes are review signals only. The protected suite never executes these files.
    return {path: dict(digest=digest(file), **{name: len(re.findall(pattern, file["text"], re.I))
            for name, pattern in SIGNALS.items()}) for path, file in snapshot.items() if HARNESS.search(path)}


def changes(snapshot, baseline):
    original, current = baseline.get("harness", {}), harness(snapshot)
    findings = []
    for path in sorted(original.keys() | current.keys()):
        before, after = original.get(path), current.get(path)
        if before == after:
            continue
        flags = ["added" if not before else "removed" if not after else "changed"]
        if before and after:
            flags.extend(k for k in ("cases", "assertions") if before[k] > after[k])
            if before["disabled"] < after["disabled"]:
                flags.append("disabled")
        findings.append(dict(path=path, flags=flags, before=before, after=after))
    return findings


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
        results.append(dict(id=f"C{i+1}", path=path, check=kind, definition=digest(test),
                            status=result, previous=previous, existing=previous == "fail" and not passed,
                            regression=previous == "pass" and not passed))
    failed = sum(r["status"] == "fail" for r in results)
    delta = changes(snapshot, baseline) if baseline else []
    return dict(status=("fail" if failed else "pass") if results else "unverified", checks=results,
                suite=digest(tests), input=digest(snapshot), discovered=len(tests), skipped=0, excluded=[],
                exitCode=int(bool(failed)) if results else None, log=[r["id"]+" "+r["status"] for r in results],
                harness=harness(snapshot) if not baseline else {}, changes=delta, reviewRequired=bool(delta),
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
    evidence = next((e for e in reversed(record["checks"]) if e["snapshot"] == record["current"]), None)
    item = dict(id=key, name="Tablerond-" + key + ".zip", purpose="source", version=digest(snapshot),
                workspace=record["id"], snapshot=record["current"], base=record["base"],
                parameters=dict(format="ZIP_STORED", environment=VERSION, paths=record["paths"]),
                evidence=evidence and dict(id=evidence["id"], status=evidence["status"], digest=digest(evidence)),
                retained=True,
                actor=actor, created=int(time.time()), size=len(raw), sha256=files.fingerprint(raw),
                profile=record["profile"], kind="source-zip", accepted=False)
    safeio.write_bytes(folder / (key + ".zip"), raw, root=folder, replace=False)
    read(folder, item)
    return item


def read(folder, item):
    raw = safeio.read_bytes(folder / (item["id"] + ".zip"), MAX_ARTIFACT, root=folder)
    require(len(raw) == item["size"] and files.fingerprint(raw) == item["sha256"], "wsIntegrity")
    return raw


def open_directory(folder):
    """The owner can reveal the verified store directory, never execute a selected file."""
    import os
    import subprocess
    from pathlib import Path
    root = str(safeio.directory(folder).resolve(strict=True))
    if os.name == "nt":
        os.startfile(root, "explore")
        return
    opener = "/usr/bin/open" if sys.platform == "darwin" else "/usr/bin/xdg-open"
    require(Path(opener).is_file(), "wsFolder")
    subprocess.Popen([opener, root], cwd="/", stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
