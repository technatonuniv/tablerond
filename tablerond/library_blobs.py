"""Content-addressed file storage of the library (docs/CHAT_EXCHANGE.md §6, §15).

Bytes are stored once under `blobs/sha256/<2>/<digest>` next to the catalogue and counted by reference.
A file is written and verified before its row is published, so a crash leaves at most an unreferenced
staged file that startup reconciliation removes. Only explicitly included files from authorized locations
are copied; a path mentioned in text grants nothing.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import re
import secrets

from .library_store import Library, Priority

DIGEST = re.compile(r"[0-9a-f]{64}")
CHUNK = 1024 * 1024


def _path(lib: Library, digest: str) -> Path:
    if not DIGEST.fullmatch(digest):
        raise ValueError("bad digest")
    return lib.folder / "blobs" / "sha256" / digest[:2] / digest


def put_stream(lib: Library, chunks, expected: str | None = None, limit: int | None = None) -> tuple[str, int]:
    """Store bytes from an iterable of chunks; returns (digest, size). Verifies `expected` when given."""
    staging = lib.folder / "blobs" / "staging"
    staging.mkdir(parents=True, exist_ok=True)
    temp = staging / f"{secrets.token_hex(8)}.part"
    h, size = hashlib.sha256(), 0
    try:
        with open(temp, "xb") as handle:
            for chunk in chunks:
                size += len(chunk)
                if limit is not None and size > limit:
                    raise ValueError("file larger than allowed")
                h.update(chunk)
                handle.write(chunk)
            handle.flush()
            os.fsync(handle.fileno())
        digest = h.hexdigest()
        if expected and digest != expected:
            raise ValueError("file content does not match its digest")
        target = _path(lib, digest)
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            temp.unlink()
        else:
            os.replace(temp, target)
    finally:
        temp.unlink(missing_ok=True)

    def op(conn):
        conn.execute("INSERT INTO blobs(digest, size, refs, state) VALUES (?, ?, 1, 'published') ON CONFLICT(digest) "
                     "DO UPDATE SET refs = refs + 1, state = 'published'", (digest, size))
    lib.write(op, priority=Priority.NORMAL, key=f"blob:{digest}")
    return digest, size


def put_file(lib: Library, path: Path, expected: str | None = None, limit: int | None = None) -> tuple[str, int]:
    def chunks():
        with open(path, "rb") as handle:
            while block := handle.read(CHUNK):
                yield block
    return put_stream(lib, chunks(), expected, limit)


def open_blob(lib: Library, digest: str):
    return open(_path(lib, digest), "rb")


def exists(lib: Library, digest: str) -> bool:
    try:
        return _path(lib, digest).is_file()
    except ValueError:
        return False


def release(conn, digest: str) -> None:
    """Drop one reference inside a write; files without references are removed by `collect_garbage`."""
    conn.execute("UPDATE blobs SET refs = max(refs - 1, 0) WHERE digest = ?", (digest,))


def collect_garbage(lib: Library) -> int:
    with lib.read() as conn:
        unused = [r[0] for r in conn.execute("SELECT digest FROM blobs WHERE refs = 0 AND NOT EXISTS (SELECT 1 FROM "
                                             "attachments a WHERE a.blob = blobs.digest)")]
    removed = 0
    for digest in unused:
        def op(conn, d=digest):
            return conn.execute("DELETE FROM blobs WHERE digest = ? AND refs = 0", (d,)).rowcount
        if lib.write(op, priority=Priority.BACKGROUND):
            _path(lib, digest).unlink(missing_ok=True)
            removed += 1
    return removed
