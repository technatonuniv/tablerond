"""The single writer of a library catalogue (docs/CHAT_EXCHANGE.md §12).

One thread owns the write connection. Callers submit short functions that receive that connection inside
a transaction and must not wait on the network, scan files or compute embeddings: prepare the data first,
then submit. Thread rules:

- `_cv` guards every queue structure; operation functions and futures run outside it.
- Priorities order ready operations only. Operations sharing a `key` run strictly in submission order,
  and an urgent operation lifts the priority of the one ahead of it on the same key.
- A ready operation that waited longer than `max_wait` goes next (no starvation), but never ahead of
  critical work, and capacity is reserved for critical submissions.
- Critical and high operations are committed one by one, so their acknowledgement is durable.
  Normal and background operations are batched under a time cap, each in its own savepoint.
- Stopping running work is not the writer's job: stop signals must reach workers without this queue.
"""
from __future__ import annotations

import collections
from concurrent.futures import Future
import enum
import json
import sqlite3
import threading
import time
from typing import Callable


class Priority(enum.IntEnum):
    CRITICAL = 0   # revocation, cancellation state, budget reservation
    HIGH = 1       # owner messages, completed replies, approvals
    NORMAL = 2     # settings, mappings, import and sync units
    BACKGROUND = 3 # indexes, embeddings, graph proposals, statistics


class WriterError(RuntimeError):
    pass


class QueueFull(WriterError):
    """The producer waited for capacity and gave up; nothing was queued."""


class WriterHalted(WriterError):
    """Storage refused writes (disk full, read-only media, removed volume). Recoverable state is kept."""


class Conflict(WriterError):
    """The object changed since the caller read it (expected revision mismatch)."""


# sqlite3 reports these as OperationalError/DatabaseError; they mean the storage, not the operation, failed.
_STORAGE_FAILURES = ("disk is full", "database or disk is full", "readonly", "read-only", "disk i/o error",
                     "unable to open database", "database disk image is malformed", "no such file")


def storage_failure(exc: BaseException) -> bool:
    if not isinstance(exc, (sqlite3.OperationalError, sqlite3.DatabaseError, OSError)):
        return False
    text = str(exc).lower()
    return isinstance(exc, OSError) or any(part in text for part in _STORAGE_FAILURES)


def expect_revision(conn: sqlite3.Connection, table: str, object_id: str, expected: int) -> None:
    """Raise Conflict unless `table.id = object_id` still has `expected` revision; bump it on success."""
    if not table.isidentifier():
        raise ValueError("bad table name")
    changed = conn.execute(f"UPDATE {table} SET revision = revision + 1 WHERE id = ? AND revision = ?",
                           (object_id, expected)).rowcount
    if changed != 1:
        raise Conflict(f"{table} {object_id} is not at revision {expected}")


class _Op:
    __slots__ = ("fn", "priority", "level", "key", "idem", "coalesce", "future", "enqueued", "ready_at", "state")

    def __init__(self, fn, priority, key, idem, coalesce):
        self.fn = fn
        self.priority = self.level = priority
        self.key, self.idem, self.coalesce = key, idem, coalesce
        self.future = Future()
        self.enqueued = self.ready_at = time.monotonic()
        self.state = "waiting"  # waiting → ready → running → done


class Writer:
    def __init__(self, connect: Callable[[], sqlite3.Connection], *, max_queue: int = 10_000,
                 critical_reserve: int = 64, background_limit: int = 2_000, max_wait: float = 1.0,
                 batch_seconds: float = 0.05, batch_size: int = 64, checkpoint_every: int = 256,
                 on_open: Callable[[sqlite3.Connection], object] | None = None):
        if critical_reserve >= max_queue:
            raise ValueError("critical reserve must be smaller than the queue")
        self._connect, self._on_open = connect, on_open
        self.max_queue, self.critical_reserve, self.background_limit = max_queue, critical_reserve, background_limit
        self.max_wait, self.batch_seconds, self.batch_size = max_wait, batch_seconds, batch_size
        self.checkpoint_every = checkpoint_every
        self._cv = threading.Condition()
        self._levels = {p: collections.deque() for p in Priority}
        self._keys: dict[str, collections.deque] = {}
        self._coalesced: dict[str, _Op] = {}
        self._size = 0
        self._background = 0
        self._closing = False
        self._halted: str | None = None
        self.opened: object = None
        self._stats = {"committed": 0, "failed": 0, "batches": 0, "throttled": 0, "coalesced": 0,
                       "promoted": 0, "max_wait": 0.0, "checkpoint": None}
        self._started = threading.Event()
        self._open_error: BaseException | None = None
        self._thread = threading.Thread(target=self._run, name="tablerond-library-writer", daemon=True)
        self._thread.start()
        self._started.wait()
        if self._open_error:
            raise self._open_error

    # -- producers -------------------------------------------------------------------------------

    def submit(self, fn: Callable[[sqlite3.Connection], object], *, priority: Priority = Priority.NORMAL,
               key: str | None = None, idem: str | None = None, coalesce: str | None = None,
               timeout: float = 10.0) -> Future:
        """Queue `fn(conn)`; the future resolves after its transaction commits (or fails).

        `idem` makes a retry return the first committed result (results must be JSON values).
        `coalesce` (background only) replaces the not yet started operation with the same name.
        """
        priority = Priority(priority)
        if coalesce is not None and priority != Priority.BACKGROUND:
            raise ValueError("only background work can be coalesced")
        deadline = time.monotonic() + timeout
        with self._cv:
            while True:
                self._check_open()
                old = self._coalesced.get(coalesce) if coalesce is not None else None
                if old is not None and old.state in ("waiting", "ready") and old.key == key:
                    old.fn, old.idem = fn, idem
                    self._stats["coalesced"] += 1
                    return old.future
                if self._has_room(priority):
                    break
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise QueueFull("library write queue is full")
                self._stats["throttled"] += 1
                self._cv.wait(remaining)
            op = _Op(fn, priority, key, idem, coalesce)
            self._size += 1
            if priority == Priority.BACKGROUND:
                self._background += 1
            if coalesce is not None:
                self._coalesced[coalesce] = op
            if key is None:
                self._make_ready(op)
            else:
                line = self._keys.setdefault(key, collections.deque())
                line.append(op)
                if len(line) == 1:
                    self._make_ready(op)
                else:
                    self._inherit(line[0], priority)
            self._cv.notify_all()
            return op.future

    def write(self, fn, **options):
        """Submit and wait for the committed result."""
        return self.submit(fn, **options).result()

    def stats(self) -> dict:
        with self._cv:
            now = time.monotonic()
            oldest = min((d[0].ready_at for d in self._levels.values() if d), default=None)
            return {**self._stats, "backlog": {p.name.lower(): len(d) for p, d in self._levels.items()},
                    "queued": self._size, "oldest_age": 0.0 if oldest is None else now - oldest,
                    "halted": self._halted, "closing": self._closing}

    def close(self, timeout: float = 30.0) -> bool:
        """Finish queued writes, checkpoint and close the connection. Returns False if work was abandoned."""
        with self._cv:
            self._closing = True
            self._cv.notify_all()
        self._thread.join(timeout)
        return not self._thread.is_alive() and self._size == 0

    # -- queue internals (call with _cv held) ---------------------------------------------------------

    def _check_open(self):
        if self._halted:
            raise WriterHalted(self._halted)
        if self._closing:
            raise WriterError("library writer is closing")

    def _has_room(self, priority):
        if priority == Priority.CRITICAL:
            return self._size < self.max_queue
        if self._size >= self.max_queue - self.critical_reserve:
            return False
        return priority != Priority.BACKGROUND or self._background < self.background_limit

    def _make_ready(self, op):
        op.state, op.ready_at = "ready", time.monotonic()
        self._levels[op.level].append(op)

    def _inherit(self, head, priority):
        # Causal order wins over priority: the urgent operation cannot pass the head, so lift the head instead.
        if priority < head.level:
            if head.state == "ready":
                self._levels[head.level].remove(head)
                head.level = priority
                self._levels[priority].append(head)
            else:
                head.level = priority
            self._stats["promoted"] += 1

    def _pick(self) -> list[_Op]:
        if self._levels[Priority.CRITICAL]:
            return [self._levels[Priority.CRITICAL].popleft()]
        now = time.monotonic()
        starved = [d for p, d in self._levels.items() if p != Priority.CRITICAL and d
                   and now - d[0].ready_at >= self.max_wait]
        if starved:
            queue = min(starved, key=lambda d: d[0].ready_at)
        else:
            queue = next((self._levels[p] for p in Priority if self._levels[p]), None)
            if queue is None:
                return []
        first = queue.popleft()
        batch = [first]
        if first.level >= Priority.NORMAL:
            while queue and len(batch) < self.batch_size and queue[0].level == first.level:
                batch.append(queue.popleft())
        return batch

    def _finish(self, op):
        op.state = "done"
        self._size -= 1
        if op.priority == Priority.BACKGROUND:
            self._background -= 1
        if op.coalesce is not None and self._coalesced.get(op.coalesce) is op:
            del self._coalesced[op.coalesce]
        if op.key is not None:
            line = self._keys[op.key]
            line.popleft()
            if line:
                nxt = line[0]
                nxt.level = min(o.priority for o in line)
                self._make_ready(nxt)
            else:
                del self._keys[op.key]

    # -- writer thread -----------------------------------------------------------------------------

    def _run(self):
        conn = None
        try:
            conn = self._connect()
            if self._on_open:
                self.opened = self._on_open(conn)
        except BaseException as exc:
            if conn is not None:
                conn.close()
            self._open_error = exc
            self._started.set()
            return
        self._started.set()
        commits = 0
        try:
            while True:
                with self._cv:
                    while not self._size and not self._closing:
                        self._cv.wait()
                    if not self._size and self._closing:
                        break
                    batch = self._pick()
                    if not batch:
                        self._cv.wait(0.05)
                        continue
                    now = time.monotonic()
                    for op in batch:
                        op.state = "running"
                        self._stats["max_wait"] = max(self._stats["max_wait"], now - op.enqueued)
                outcome = self._execute(conn, batch)
                if outcome is None:
                    break  # halted; queued work was failed under the lock
                done, leftover = outcome
                with self._cv:
                    for op in reversed(leftover):  # not started because the batch hit its time cap
                        op.state = "ready"
                        self._levels[op.level].appendleft(op)
                    for op, ok, _ in done:
                        self._finish(op)
                        self._stats["committed" if ok else "failed"] += 1
                    self._stats["batches"] += 1
                    self._cv.notify_all()
                for op, ok, value in done:  # resolve outside the lock: callbacks may submit again
                    (op.future.set_result if ok else op.future.set_exception)(value)
                commits += 1
                if self.checkpoint_every and commits % self.checkpoint_every == 0:
                    self._checkpoint(conn, "PASSIVE")
            self._checkpoint(conn, "TRUNCATE")
        finally:
            conn.close()

    def _checkpoint(self, conn, mode):
        try:
            busy, log, done = conn.execute(f"PRAGMA wal_checkpoint({mode})").fetchone()
            self._stats["checkpoint"] = {"mode": mode, "busy": busy, "log": log, "checkpointed": done}
        except sqlite3.Error as exc:
            self._stats["checkpoint"] = {"mode": mode, "error": str(exc)}

    def _execute(self, conn, batch):
        started = time.monotonic()
        done, leftover = [], []
        try:
            conn.execute("BEGIN IMMEDIATE")
            for index, op in enumerate(batch):
                if done and time.monotonic() - started > self.batch_seconds:
                    leftover = batch[index:]
                    break
                done.append((op, *self._apply(conn, op)))
            conn.execute("COMMIT")
        except BaseException as exc:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            if storage_failure(exc):
                self._halt(f"storage refused writes: {exc}", batch)
                return None
            # The commit itself failed for a non-storage reason: nothing in this batch was acknowledged.
            return [(op, False, exc) for op in batch], []
        return done, leftover

    def _apply(self, conn, op):
        if op.idem is not None:
            row = conn.execute("SELECT result FROM receipts WHERE key = ?", (op.idem,)).fetchone()
            if row:
                return True, json.loads(row[0])
        conn.execute("SAVEPOINT op")
        try:
            value = op.fn(conn)
            if op.idem is not None:
                conn.execute("INSERT INTO receipts(key, purpose, result, created) VALUES (?, 'write', ?, ?)",
                             (op.idem, json.dumps(value), time.time()))
            conn.execute("RELEASE op")
            return True, value
        except BaseException as exc:
            conn.execute("ROLLBACK TO op")
            conn.execute("RELEASE op")
            if storage_failure(exc):
                raise
            return False, exc

    def _halt(self, reason, batch):
        with self._cv:
            self._halted = reason
            pending = list(batch)
            for queue in self._levels.values():
                pending.extend(queue)
                queue.clear()
            for line in self._keys.values():
                pending.extend(op for op in line if op not in pending)
            self._keys.clear()
            self._coalesced.clear()
            self._size = self._background = 0
            self._cv.notify_all()
        error = WriterHalted(reason)
        for op in pending:
            if not op.future.done():
                op.future.set_exception(error)
