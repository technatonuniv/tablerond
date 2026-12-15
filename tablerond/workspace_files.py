"""Exact file manifests and recoverable publication of selected UTF-8 paths."""
from __future__ import annotations

import hashlib
import os
import stat
import unicodedata
from pathlib import Path

from . import config, safeio, team_tools
from .team_policy import require


def names(items, *, empty=False):
    """Treat every path as a file, never an implicit directory or glob."""
    require(isinstance(items, list) and (empty or items) and len(items) <= team_tools.MAX_FILES, "wsPaths")
    chat = config.chat_root(Path(".")).parts[0].casefold()
    seen = set()
    for name in items:
        team_tools.path(name)
        parts = name.split("/")
        require(all(not p.startswith(".") and p.casefold() != chat and len(p.encode()) <= 240
                    and "~" not in p and not any(unicodedata.category(c) == "Cf" for c in p) for p in parts),
                "wsPaths")
        canonical = unicodedata.normalize("NFC", name).casefold()
        require(canonical not in seen and unicodedata.normalize("NFC", name) == name, "wsPaths")
        seen.add(canonical)
    team_tools.validate(dict.fromkeys(items, ""))
    return sorted(items)


def fingerprint(data):
    return hashlib.sha256(data).hexdigest()


def identity(folder):
    info = safeio.directory(folder).stat()
    require(info.st_ino, "wsIdentity")
    return [info.st_dev, info.st_ino]


def read(root, name):
    """None means absent. Broken links, devices and aliases are not absent."""
    target = root / name
    try:
        safeio.directory(target.parent, root=root)
        info = safeio.regular(target)
        require(target.resolve(strict=True).relative_to(root.resolve(strict=True)).as_posix() == name, "wsPaths")
        raw = safeio.read_bytes(target, team_tools.MAX_FILE, root=root)
    except FileNotFoundError:
        if os.path.lexists(target):
            raise ValueError("wsChanged") from None
        return None
    require(b"\0" not in raw, "wsBinary")
    return dict(text=raw.decode("utf-8"), mode=stat.S_IMODE(info.st_mode) & 0o777)


def manifest(root, paths):
    result = {}
    total = 0
    for name in paths:
        item = read(root, name)
        if item is not None:
            total += len(item["text"].encode())
            require(total <= team_tools.MAX_TOTAL, "wsSize")
            result[name] = item
    return result


def contents(files):
    return {name: item["text"] for name, item in files.items()}


def description(files):
    return {name: dict(mode=item["mode"], size=len(item["text"].encode()),
                       sha256=fingerprint(item["text"].encode())) for name, item in files.items()}


def changed(before, after):
    return sorted(name for name in before.keys() | after.keys() if before.get(name) != after.get(name))


def verify(root, expected, *, git=False, allowed=None):
    """Reject additional files, symlinks, case aliases and unregistered directories."""
    actual = set()
    parents = {p.as_posix() for name in (allowed or expected) for p in Path(name).parents}
    stack = [root]
    while stack:
        folder = safeio.directory(stack.pop(), root=root)
        for child in folder.iterdir():
            rel = child.relative_to(root).as_posix()
            if git and rel == ".git":
                safeio.regular(child)
            elif stat.S_ISDIR(child.lstat().st_mode):
                require(rel in parents, "wsChanged")
                safeio.directory(child, root=root)
                stack.append(child)
            else:
                require(rel in expected, "wsChanged")
                actual.add(rel)
    require(actual == expected.keys() and manifest(root, actual) == expected, "wsChanged")


def _backup(name, tx):
    return str(Path(name).with_name(".tablerond-" + tx + "-" + fingerprint(name.encode())[:16] + ".bak").as_posix())


def _write(root, name, item):
    target = root / name
    safeio.directory(target.parent, root=root, create=True)
    safeio.write_bytes(target, item["text"].encode(), root=root, replace=False, mode=item["mode"])
    require(read(root, name) == item, "wsChanged")


def _move(root, source, target, *, private=False):
    """Move to a fresh sibling, never overwrite a file that appeared after preview."""
    src, dst = root / source, root / target
    safeio.directory(src.parent, root=root)
    safeio.regular(src)
    require(src.parent == dst.parent, "wsPaths")
    if os.name == "nt":
        os.rename(src, dst)  # Windows rename refuses an existing destination.
    else:
        with safeio._parent(src, root) as (fd, name, _):
            if private:
                # The public name can change concurrently. Capture it atomically,
                # then verify what was moved before deleting or replacing anything.
                reserved = os.open(dst.name, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600, dir_fd=fd)
                os.close(reserved)
                os.replace(name, dst.name, src_dir_fd=fd, dst_dir_fd=fd)
                return
            os.link(name, dst.name, src_dir_fd=fd, dst_dir_fd=fd, follow_symlinks=False)
            os.unlink(name, dir_fd=fd)


def remove(root, name, expected):
    require(read(root, name) == expected, "wsChanged")
    with safeio._parent(root / name, root) as (fd, entry, _):
        os.unlink(entry, dir_fd=fd)


def _file_id(root, path):
    safeio.directory((root / path).parent, root=root)
    info = safeio.regular(root / path)
    require(info.st_ino, "wsIdentity")
    return [info.st_dev, info.st_ino, info.st_mtime_ns]


def _staged(name, tx):
    return _backup(name, tx) + ".new"


def stage_transfer(root, old, new, tx):
    # Persist file identity before exposing *any* staged output in the owner tree.
    # Matching contents alone cannot prove who created a file during recovery.
    identities = {}
    for path in changed(old, new):
        require(read(root, path) == old.get(path), "wsChanged")
        if path in new:
            name = _staged(path, tx)
            _write(root, name, new[path])
            identities[path] = _file_id(root, name)
    return identities


def publish(root, old, new, tx, *, staged=None):
    """The caller persists the intent and both complete manifests before entering here."""
    paths = changed(old, new)
    for name in paths:
        require(read(root, name) == old.get(name) and read(root, _backup(name, tx)) is None, "wsChanged")
    for name in paths:
        if name in old:
            backup = _backup(name, tx)
            _move(root, name, backup, private=True)
            # If another editor won the race, return their file without replacing a newer one.
            if read(root, backup) != old[name]:
                _move(root, backup, name)
                raise ValueError("wsChanged")
        if name in new:
            if staged is None:
                _write(root, name, new[name])
            else:
                temp = _staged(name, tx)
                require(_file_id(root, temp) == staged[name] and read(root, temp) == new[name], "wsChanged")
                _move(root, temp, name)
    require(manifest(root, paths) == {k: new[k] for k in paths if k in new}, "wsChanged")


def reconcile(root, old, new, tx, *, staged=None):
    """Finish an entirely published batch or roll a known partial state back. Unknowns block both."""
    paths = changed(old, new)
    current = {name: read(root, name) for name in paths}
    backups = {name: read(root, _backup(name, tx)) for name in paths}
    for name in paths:
        require(backups[name] is None or backups[name] == old.get(name), "wsConflict")
        value = current[name]
        require(value in (old.get(name), new.get(name)) or (value is None and backups[name]), "wsConflict")
        if staged is not None:
            temp = _staged(name, tx)
            if read(root, temp) is not None:
                require(_file_id(root, temp) == staged.get(name) and read(root, temp) == new.get(name), "wsConflict")
            if name in new and value == new[name]:
                require(_file_id(root, name) == staged.get(name), "wsConflict")
    complete = all(current[k] == new.get(k) for k in paths)
    if not complete:
        for name in reversed(paths):
            if current[name] == old.get(name):
                continue
            if name in old:
                require(backups[name] is not None, "wsConflict")
            if current[name] is not None:
                if staged is not None:
                    temp = _staged(name, tx)
                    _move(root, name, temp, private=True)
                    if _file_id(root, temp) != staged[name] or read(root, temp) != current[name]:
                        _move(root, temp, name)
                        raise ValueError("wsConflict")
                else:
                    remove(root, name, current[name])
            if name in old:
                _move(root, _backup(name, tx), name)
                backups[name] = None
    for name in paths:
        if staged is not None and name in staged:
            temp = _staged(name, tx)
            if read(root, temp) is not None:
                require(_file_id(root, temp) == staged[name], "wsConflict")
                remove(root, temp, new[name])
        if backups[name] is not None:
            remove(root, _backup(name, tx), old[name])
        require(read(root, name) == (new if complete else old).get(name), "wsConflict")
    return complete


def mode_default():
    return 0o666 if os.name == "nt" else 0o600
