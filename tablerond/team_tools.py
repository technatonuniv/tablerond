"""In-memory tool simulator. No real paths, provider calls, commands or subprocesses."""
from __future__ import annotations

import difflib
import hashlib
from dataclasses import dataclass
from types import MappingProxyType

from . import safeio
from .team_policy import JOBS, READ, WRITE, number, require
from .team_protocol import fields, identifier

MAX_FILE = 256 * 1024
MAX_FILES = 1024
MAX_TOTAL = 2 * 1024 * 1024
MAX_PAGE = 4096


def path(value):
    require(type(value) is str and 0 < len(value) <= 512, "invalid path")
    for part in value.split("/"):
        require(safeio.component(part).casefold() not in {".git", ".tablerond", "data"}, "private path")
    return value


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def validate(files):
    require(len(files) <= MAX_FILES, "file count")
    entries, size = {}, 0
    for name, text in files.items():
        path(name)
        require(type(text) is str and len(text.encode()) <= MAX_FILE, "file size")
        size += len(text.encode())
        parts = name.split("/")
        for i in range(1, len(parts) + 1):
            entry = "/".join(parts[:i])
            value = (entry, i == len(parts))
            require(entries.setdefault(entry.casefold(), value) == value, "path collision")
    require(size <= MAX_TOTAL, "snapshot size")


def within(name, roots):
    return any(root == "." or name == root or name.startswith(root + "/") for root in roots)


@dataclass(frozen=True)
class Scope:
    tools: frozenset[str]
    read: tuple[str, ...] = ()
    write: tuple[str, ...] = ()
    disclose: tuple[str, ...] = ()
    jobs: frozenset[str] = frozenset()

    def __post_init__(self):
        for root in (*self.read, *self.write, *self.disclose):
            if root != ".":
                path(root)

    def visible(self, name):
        return within(name, self.read) and within(name, self.disclose)

    def check(self, operation, name):
        require(operation in self.tools and self.visible(name), "access denied")
        require(operation not in WRITE or within(name, self.write), "write denied")


@dataclass(frozen=True)
class Plan:
    snapshot: str
    paths: tuple[str, ...]
    result: dict
    files: dict | None = None


def page(items, args):
    """Keep only the requested window even if each hit repeats a long path."""
    start, count = args.get("offset", 0), args.get("limit", MAX_PAGE)
    require(number(start, 0) and number(count) and count <= MAX_PAGE, "page")
    total, parts = 0, []
    for chunk in items:
        if total < start + count and total + len(chunk) > start:
            parts.append(chunk[max(0, start - total):start + count - total])
        total += len(chunk)
    require(start <= total, "page")
    stop = min(start + count, total)
    return dict(content="".join(parts), offset=start, total=total,
                next=stop if stop < total else None, omitted=start > 0 or stop < total)


def comparison(names, old, files, base, current):
    for p in sorted(names):
        if old.get(p) == files.get(p):
            continue
        kind = "added" if p not in old else "deleted" if p not in files else "modified"
        yield f"{kind} {p}\n"
        lines = difflib.unified_diff(old.get(p, "").splitlines(True), files.get(p, "").splitlines(True),
                                     fromfile=f"{base}/{p}", tofile=f"{current}/{p}")
        for line in lines:
            yield line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"


def change(files, operation, args, scope):
    """Validate a single edit against its input version. The caller stages the entire batch."""
    schema = {"create_file": ("path text", ""), "edit_file": ("path version text", "match start end"),
              "rename_file": ("path version destination", ""), "delete_file": ("path version", "")}
    require(operation in schema, "patch operation")
    fields(args, *schema[operation])
    name = path(args["path"])
    scope.check(operation, name)
    if operation == "create_file":
        require(name not in files and type(args["text"]) is str, "create conflict")
        files[name] = args["text"]
    else:
        require(name in files and digest(files[name]) == args["version"], "stale file")
        old = files[name]
        if operation == "rename_file":
            dest = path(args["destination"])
            scope.check(operation, dest)
            require(dest not in files, "destination exists")
            files[dest] = files.pop(name)
            return name, dest
        if operation == "delete_file":
            del files[name]
        else:
            text = args["text"]
            require(type(text) is str, "replacement")
            if "match" in args:
                match = args["match"]
                require("start" not in args and "end" not in args and type(match) is str and match and
                        old.find(match) >= 0 and old.find(match) == old.rfind(match), "ambiguous match")
                start, end = old.index(match), old.index(match) + len(match)
            else:
                start, end = args.get("start"), args.get("end")
                require(number(start, 0) and number(end, 0) and start <= end <= len(old), "exact range")
            files[name] = old[:start] + text + old[end:]
    return (name,)


class Copy:
    def __init__(self, files, jobs=None):
        validate(files)
        self.snapshots = {"V1": MappingProxyType(dict(files))}
        self.current = "V1"
        self.jobs = dict(jobs or {})

    def prepare(self, name, snapshot, args, scope: Scope):
        require(name in scope.tools, "tool denied")
        require(snapshot == self.current, "stale snapshot")
        files = self.snapshots[snapshot]
        if name in READ:
            paths, result = self._read(name, args, scope, files)
            return Plan(snapshot, paths, result)
        if name in JOBS:
            fields(args, "profile")
            profile = identifier(args["profile"])
            require(profile in scope.jobs and (name, profile, snapshot) in self.jobs, "unverified job")
            require(all(scope.visible(p) for p in files), "job disclosure")
            outcome = self.jobs[name, profile, snapshot]
            require(outcome in ("pass", "fail", "unverified"), "job outcome")
            return Plan(snapshot, tuple(files), dict(simulated=True, status=outcome, profile=profile))
        require(name in WRITE, "unsupported tool")
        staged, paths = dict(files), []
        if name == "apply_patch":
            fields(args, "changes")
            batch = args["changes"]
            require(type(batch) is list and 1 <= len(batch) <= 64, "patch size")
            for item in batch:
                fields(item, "operation arguments")
                paths.extend(change(staged, identifier(item["operation"]), item["arguments"], scope))
        elif name == "restore":
            fields(args, "checkpoint paths")
            old = self.snapshots.get(identifier(args["checkpoint"]))
            require(old is not None and type(args["paths"]) is list and 1 <= len(args["paths"]) <= 64, "checkpoint")
            for entry in args["paths"]:
                p = path(entry)
                scope.check(name, p)
                if p in old:
                    scope.check("edit_file" if p in files else "create_file", p)
                    staged[p] = old[p]
                else:
                    scope.check("delete_file", p)
                    require(p in files, "missing file")
                    del staged[p]
                paths.append(p)
        else:
            paths.extend(change(staged, name, args, scope))
        require(len(paths) == len(set(paths)), "overlapping operations")
        validate(staged)
        return Plan(snapshot, tuple(paths), dict(changed=paths), staged)

    def commit(self, plan):
        require(plan.snapshot == self.current, "stale plan")
        if plan.files is not None:
            self.current = f"V{len(self.snapshots) + 1}"
            self.snapshots[self.current] = MappingProxyType(dict(plan.files))
        return dict(snapshot=self.current, previous=plan.snapshot, **plan.result)

    def _read(self, name, args, scope, files):
        required = {"list_files": "", "search_code": "query", "read_file": "path", "get_diff": "base"}
        fields(args, required[name], "offset limit")
        if name == "read_file":
            p = path(args["path"])
            scope.check(name, p)
            require(p in files, "missing file")
            return (p,), dict(version=digest(files[p]), **page([files[p]], args))
        names = {p for p in files if scope.visible(p)}
        redacted = len(names) != len(files)
        if name == "list_files":
            content = ["\n".join(sorted(names))]
        elif name == "search_code":
            query = args["query"]
            require(type(query) is str and query, "empty query")
            content = (f"{p}:{i}: {line}\n" for p in sorted(names)
                       for i, line in enumerate(files[p].splitlines(), 1) if query in line)
        else:
            old = self.snapshots.get(identifier(args["base"]))
            require(old is not None, "unknown baseline")
            names.update(p for p in old if scope.visible(p))
            redacted |= not old.keys() <= names
            content = comparison(names, old, files, args["base"], self.current)
        return tuple(sorted(names)), dict(redacted=redacted, **page(content, args))
