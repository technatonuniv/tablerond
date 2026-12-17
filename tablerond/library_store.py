"""Open the library catalogue: private SQLite storage under `config.storage()/library/` (§12, §15).

Live and demo catalogues are separate folders. One process owns writing per catalogue, proven by an OS
lock that the system releases if that process dies; any other opener gets an explicitly read-only view.
Reads use short transactions on their own connections, so navigation and search never wait for the writer.
Keep the folder on a local volume and never sync a live WAL database through file synchronization.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
import marshal
import os
from pathlib import Path
import secrets
import sqlite3
import tempfile
import threading
import time
import unicodedata
import uuid
import zlib

from . import config, library_schema, safeio
from .library_writer import Priority, Writer

__all__ = ["Spool", "Library", "Busy", "Priority", "library_dir", "new_id", "backup", "verify_backup", "pack_text",
           "unpack_text"]

CATALOG = "catalog.sqlite"
BUSY_MS = 5_000
BACKUP_FORMAT = "tablerond.library-backup"
MAX_MANIFEST = 1_000_000


class Busy(RuntimeError):
    """Another process owns writing; open with writable=False for a read-only view."""


def new_id() -> str:
    """Opaque local identity. Never derived from titles, paths or offsets."""
    return uuid.uuid4().hex


def library_dir(demo: bool | None = None) -> Path:
    if demo is None:
        demo = bool(config.CFG.get("demo"))
    return config.storage() / "library" / ("demo" if demo else "live")


# Message text in a retained copy: short text stays plain TEXT; longer text is stored as a zlib BLOB when that
# saves at least a tenth. zlib is in every Python build, so a catalogue stays readable wherever it is opened.
PACK_MIN = 512


def pack_text(text: str) -> str | bytes:
    data = text.encode()
    if len(data) < PACK_MIN:
        return text
    packed = zlib.compress(data, 6)
    return packed if len(packed) <= len(data) * 0.9 else text


def unpack_text(value) -> str:
    if isinstance(value, bytes):
        return zlib.decompress(value).decode()
    return value or ""


def _norm(text):
    return None if text is None else unicodedata.normalize("NFKC", text).casefold()


class _Slices:
    """`tr_slice(text, start, end)`: a search passage read from its message. The last few decompressed
    messages are kept, because consecutive passages usually come from the same long message."""

    def __init__(self):
        self.cache: dict[bytes, str] = {}

    def __call__(self, value, start, end):
        if value is None:
            return None
        if isinstance(value, bytes):
            text = self.cache.get(value)
            if text is None:
                text = unpack_text(value)
                if len(self.cache) >= 8:
                    self.cache.pop(next(iter(self.cache)))
                self.cache[value] = text
            value = text
        return value[start:end]


def _configure(conn: sqlite3.Connection) -> None:
    conn.execute(f"PRAGMA busy_timeout = {BUSY_MS}")
    conn.execute("PRAGMA foreign_keys = ON")
    # Search reads passages from the stored messages instead of keeping second and third copies of the text.
    conn.create_function("tr_norm", 1, _norm, deterministic=True)
    conn.create_function("tr_slice", 3, _Slices(), deterministic=True)


SPOOL_MEMORY = 16 * 2**20


class Spool:
    """Rows of one write, prepared outside it in bounded memory: kept in a list up to `memory` bytes, then
    spilled to a temporary file in the library's spool folder. A transcript of hundreds of MiB is read,
    digested and packed with little memory and still stored in one transaction. The file holds `marshal`
    values (plain data, no code runs on load), is written and read by this process only, and is removed on
    close; leftovers of a crash are removed when the library is next opened for writing."""

    def __init__(self, folder=None, memory: int = SPOOL_MEMORY):
        self.folder, self.memory = folder, memory  # folder: a callable returning the spool folder, or None
        self.rows: list = []
        self.size = self.count = 0
        self.file = None
        self.path: Path | None = None

    def add(self, row: tuple, size: int) -> None:
        self.count += 1
        if self.file is not None:
            marshal.dump(row, self.file)
            return
        self.rows.append(row)
        self.size += size
        if self.folder is not None and self.size > self.memory:
            fd, name = tempfile.mkstemp(dir=self.folder(), suffix=".spool")
            self.path = Path(name)
            self.file = open(fd, "w+b")
            for kept in self.rows:
                marshal.dump(kept, self.file)
            self.rows = []

    @property
    def spilled(self) -> bool:
        return self.file is not None

    def __iter__(self):
        if self.file is None:
            yield from self.rows
            return
        self.file.flush()
        self.file.seek(0)
        while True:
            try:
                yield marshal.load(self.file)
            except EOFError:
                return

    def close(self) -> None:
        if self.file is not None:
            self.file.close()
            self.file = None
        if self.path is not None:
            self.path.unlink(missing_ok=True)
            self.path = None
        self.rows = []

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


class Library:
    """A catalogue handle. `writer` is None for a read-only view."""

    def __init__(self, folder: Path | None = None, *, writable: bool = True, demo: bool | None = None,
                 **writer_options):
        self.folder = safeio.directory(folder or library_dir(demo), create=writable)
        self.path = self.folder / CATALOG
        self._stack = contextlib.ExitStack()
        self._readers: list[sqlite3.Connection] = []
        self._local = threading.local()
        self._lock = threading.Lock()
        self.writer: Writer | None = None
        self.recovery_copy: Path | None = None
        self.reconciled: dict | None = None
        try:
            if writable:
                try:
                    # Held for the life of this handle; the OS drops it if the process ends.
                    self._stack.enter_context(safeio.data_lock(self.folder / "writer.lock", blocking=False))
                except OSError as exc:
                    raise Busy("the library is open for writing in another process") from exc
                self._write_owner()
                self.writer = Writer(self._connect_writer, on_open=self._prepare, **writer_options)
                spool = self.folder / "spool"
                if spool.is_dir() and not spool.is_symlink():
                    for old in spool.glob("*.spool"):  # left by a process that ended inside a large write
                        old.unlink(missing_ok=True)
            else:
                if not self.path.exists():
                    raise FileNotFoundError(self.path)
                with self.read() as conn:
                    current = library_schema.version(conn)
                if current > library_schema.SCHEMA_VERSION:
                    raise library_schema.Incompatible(f"library schema {current} is newer than supported")
                if current < library_schema.SCHEMA_VERSION:
                    raise library_schema.Incompatible("the library needs a migration by its writing process")
        except BaseException:
            self.close()
            raise

    @property
    def read_only(self) -> bool:
        return self.writer is None

    def spool(self) -> Spool:
        """A bounded-memory buffer for one large write (see `Spool`)."""
        return Spool(lambda: safeio.directory(self.folder / "spool", root=self.folder, create=True))

    def _write_owner(self):
        record = {"pid": os.getpid(), "token": secrets.token_hex(8), "started": time.time()}
        safeio.write_bytes(self.folder / "owner.json", json.dumps(record).encode(), root=self.folder)

    def _connect_writer(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.path, isolation_level=None, timeout=BUSY_MS / 1000)
        _configure(conn)
        mode = conn.execute("PRAGMA journal_mode = WAL").fetchone()[0]
        if mode.lower() != "wal":
            conn.close()
            raise RuntimeError(f"the library needs WAL journaling, got {mode}")
        # FULL makes every acknowledged commit survive power loss, not only a process crash.
        conn.execute("PRAGMA synchronous = FULL")
        # A checkpoint returns the WAL file to this size, so one large import does not leave gigabytes behind.
        conn.execute("PRAGMA journal_size_limit = 67108864")
        return conn

    def _prepare(self, conn: sqlite3.Connection):
        recovery = safeio.directory(self.folder / "recovery", create=True)
        self.recovery_copy = library_schema.migrate(conn, recovery)
        self.reconciled = library_schema.reconcile(conn)
        from . import library_archive  # late import: the archive module builds on this one
        self.reconciled["staging_removed"] = library_archive.clean_staging(self)

    def checkpoint(self) -> bool:
        """Copy the WAL into the catalogue and shrink it, after a large import or index pass. It runs on its
        own short connection (never inside a write transaction) and simply gives up while readers are busy."""
        if self.writer is None:
            return False
        try:
            conn = sqlite3.connect(self.path, isolation_level=None, timeout=1)
            try:
                conn.execute("PRAGMA journal_size_limit = 67108864")
                busy = conn.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]
            finally:
                conn.close()
        except sqlite3.Error:
            return False
        return not busy

    # -- reading ---------------------------------------------------------------------------------

    def _reader(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            uri = self.path.as_uri() + "?mode=ro"
            conn = sqlite3.connect(uri, uri=True, isolation_level=None, check_same_thread=False,
                                   timeout=BUSY_MS / 1000)
            _configure(conn)
            conn.execute("PRAGMA query_only = ON")
            with self._lock:
                self._readers.append(conn)
            self._local.conn = conn
        return conn

    @contextlib.contextmanager
    def read(self):
        """A short, consistent read transaction on this thread's own read-only connection."""
        conn = self._reader()
        conn.execute("BEGIN")
        try:
            yield conn
        finally:
            conn.execute("COMMIT")

    # -- writing ---------------------------------------------------------------------------------

    def submit(self, fn, **options):
        if self.writer is None:
            raise PermissionError("read-only library view")
        return self.writer.submit(fn, **options)

    def write(self, fn, **options):
        return self.submit(fn, **options).result()

    def close(self, timeout: float = 30.0) -> bool:
        finished = True
        if self.writer is not None:
            finished = self.writer.close(timeout)
            self.writer = None
        with self._lock:
            readers, self._readers = self._readers, []
        for conn in readers:
            with contextlib.suppress(sqlite3.Error):
                conn.close()
        self._stack.close()
        return finished

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()


# -- backup and verification -----------------------------------------------------------------------

def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def backup(library: Library, target: Path) -> dict:
    """Consistent copy of the catalogue into a new folder, verified before it is reported.

    Referenced blob files join this manifest once the content store exists; until then the catalogue is all.
    """
    target.mkdir(parents=False, exist_ok=False)
    copy = target / CATALOG
    with library.read() as source:
        schema = library_schema.version(source)
    source = sqlite3.connect(library.path.as_uri() + "?mode=ro", uri=True)
    destination = sqlite3.connect(copy)
    try:
        source.backup(destination)
        destination.execute("PRAGMA journal_mode = DELETE")
    finally:
        destination.close()
        source.close()
    manifest = {"format": BACKUP_FORMAT, "version": 1, "schema": schema, "writer": config.VERSION,
                "created": time.time(), "files": [{"name": CATALOG, "size": copy.stat().st_size,
                                                    "sha256": _sha256(copy)}]}
    safeio.write_bytes(target / "manifest.json", json.dumps(manifest, indent=1).encode(), root=target,
                       replace=False)
    verify_backup(target)
    return manifest


def verify_backup(folder: Path) -> dict:
    """Check a backup folder without changing it: manifest, hashes, schema and SQLite integrity."""
    manifest = safeio.load_json(safeio.read_bytes(folder / "manifest.json", MAX_MANIFEST, root=folder))
    if not isinstance(manifest, dict) or manifest.get("format") != BACKUP_FORMAT or manifest.get("version") != 1:
        raise ValueError("not a library backup")
    files = manifest.get("files")
    if not isinstance(files, list) or [f.get("name") for f in files if isinstance(f, dict)] != [CATALOG]:
        raise ValueError("unexpected backup contents")
    entry = files[0]
    path = folder / safeio.component(entry["name"])
    safeio.regular(path)
    if path.stat().st_size != entry.get("size") or _sha256(path) != entry.get("sha256"):
        raise ValueError("backup file does not match its manifest")
    conn = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)
    try:
        if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise ValueError("backup failed the integrity check")
        schema = library_schema.version(conn)
    finally:
        conn.close()
    if schema != manifest.get("schema") or schema > library_schema.SCHEMA_VERSION:
        raise ValueError("backup schema is not supported")
    return manifest
