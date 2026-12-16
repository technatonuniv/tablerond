"""Bounded, streaming readers shared by the source adapters (§4, §15 Large libraries).

JSON Lines are read one record at a time from plain or Zstandard files. A record longer than the limit is
reported, not loaded. A file that is still being written ends at its last complete line: the incomplete
tail is deferred to the next refresh. Read-only SQLite access never changes a vendor database.
"""
from __future__ import annotations

from datetime import datetime
import json
import os
from pathlib import Path
import sqlite3
from typing import Iterator

try:  # Python 3.14 standard library; required for compressed Codex sessions.
    from compression import zstd
except ImportError:  # pragma: no cover - the launchers require 3.14, but a custom runtime may lack it
    zstd = None

MAX_LINE = 64 * 1024 * 1024
CHUNK = 1 << 20


def compressed(path: Path) -> bool:
    return path.name.endswith(".zst")


def decoder_available() -> bool:
    return zstd is not None


def _open(path: Path):
    if compressed(path):
        if zstd is None:
            raise RuntimeError("a Zstandard decoder is required (Python 3.14 standard library)")
        return zstd.open(path, "rb")
    return path.open("rb")


def lines(path: Path, *, max_line: int = MAX_LINE, complete_only: bool = True) -> Iterator[bytes | None]:
    """Yield raw lines without the newline; None stands for one oversized line that was skipped."""
    with _open(path) as stream:
        buffer = b""
        skipping = False
        while True:
            block = stream.read(CHUNK)
            if not block:
                break
            buffer += block
            while True:
                end = buffer.find(b"\n")
                if end < 0:
                    break
                line, buffer = buffer[:end], buffer[end + 1:]
                if skipping:
                    skipping = False
                    continue
                yield line.rstrip(b"\r")
            if len(buffer) > max_line and not skipping:
                buffer, skipping = b"", True
                yield None
            elif skipping and b"\n" not in buffer:
                buffer = b""
        if buffer and not skipping and not complete_only:
            yield buffer.rstrip(b"\r")


def records(path: Path, *, limit: int | None = None) -> Iterator[dict]:
    """Decoded JSON objects; malformed lines are skipped (the caller counts gaps through `gaps`)."""
    count = 0
    for line in lines(path):
        if line is None:
            yield {"__oversized__": True}
            continue
        if not line.strip():
            continue
        try:
            value = json.loads(line)
        except ValueError:
            yield {"__invalid__": True}
            continue
        if isinstance(value, dict):
            yield value
            count += 1
            if limit is not None and count >= limit:
                return


def head(path: Path, size: int = 65536) -> bytes:
    with _open(path) as stream:
        return stream.read(size)


def stamp(path: Path) -> tuple[int, int, int]:
    info = path.stat()
    return info.st_size, info.st_mtime_ns, info.st_ino


def iso_time(value) -> float | None:
    if isinstance(value, (int, float)) and value > 0:
        return float(value) / (1000 if value > 1e11 else 1)
    if isinstance(value, str) and value:
        try:
            text = value.replace("Z", "+00:00")
            return datetime.fromisoformat(text).timestamp()
        except ValueError:
            return None
    return None


def read_only_db(path: Path) -> sqlite3.Connection:
    """Query-only connection with a short busy wait; never creates, migrates or repairs anything."""
    conn = sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=2.0)
    conn.execute("PRAGMA query_only = ON")
    return conn


def columns(conn: sqlite3.Connection, table: str) -> set[str]:
    if not table.replace("_", "").isalnum():
        raise ValueError("bad table name")
    return {row[1] for row in conn.execute(f'PRAGMA table_info("{table}")')}


def text_of(content) -> str:
    """Visible text of a vendor content value: a string or a list of typed parts."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        out = []
        for part in content:
            if isinstance(part, str):
                out.append(part)
            elif isinstance(part, dict) and isinstance(part.get("text"), str):
                out.append(part["text"])
        return "\n".join(out)
    return ""


def env_path(value: str | None) -> Path | None:
    if not value:
        return None
    return Path(os.path.expandvars(os.path.expanduser(value)))


def bounded(text: str, limit: int = 200_000) -> str:
    return text if len(text) <= limit else text[:limit] + f"\n[… {len(text) - limit} characters not shown]"


__all__ = ["lines", "records", "head", "stamp", "iso_time", "read_only_db", "columns", "text_of", "env_path",
           "bounded", "compressed", "decoder_available"]
