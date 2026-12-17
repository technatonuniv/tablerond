"""Retained copies and their versions (docs/CHAT_EXCHANGE.md §3, §6, §10).

A copy's current messages live in `messages`; replacing them with a revised version first moves the current
ones to `message_history` under the revision number they had, so nothing retained is ever discarded.
Identical input is a no-op. All functions here run inside a writer transaction (`conn`).
"""
from __future__ import annotations

import hashlib
import json
import time

from .library_sources import SourceMessage, fingerprint
from .library_store import Library, Spool, new_id, pack_text, unpack_text

COLUMNS = ("seq", "native_id", "parent_id", "author", "role", "kind", "t", "t_precision", "text", "state",
           "superseded_by", "digest", "usage")


def message_digest(m: SourceMessage) -> str:
    return fingerprint(m.author, m.role, m.kind, m.text)


def _entry(m: SourceMessage) -> str:
    message = message_digest(m)
    return json.dumps([m.seq, m.native_id, message, bool(m.superseded)]), message


def content_digest(messages) -> str:
    """Order-sensitive digest of a timeline; the portable version of a copy."""
    if isinstance(messages, Prepared):
        return messages.digest
    h = hashlib.sha256()
    for m in messages:
        h.update(_entry(m)[0].encode())
    return h.hexdigest()


class Prepared:
    """A timeline made ready for storage before the write: text packed, digests computed, rows kept in a
    `Spool` (bounded memory when it has a folder). Built from a stream of messages, read once."""

    def __init__(self, messages, spool: Spool | None = None):
        self.spool = spool if spool is not None else Spool()
        h = hashlib.sha256()
        for m in messages:
            entry, message = _entry(m)
            h.update(entry.encode())
            self.spool.add((m.seq, m.native_id, m.parent, m.author, m.role, m.kind, m.t, m.t_precision,
                            pack_text(m.text), m.state, message, json.dumps(m.usage) if m.usage else None,
                            "source" if m.superseded else None,
                            tuple((a.name, a.media, a.size, a.source, a.digest, a.status) for a in m.attachments)),
                           len(m.text) + 200)
        self.digest = h.hexdigest()

    def close(self) -> None:
        self.spool.close()


def prepare(messages, spool: Spool | None = None) -> Prepared:
    return messages if isinstance(messages, Prepared) else Prepared(messages, spool)


def store_messages(conn, conversation_id: str, messages) -> None:
    for row in prepare(messages).spool:
        mid = new_id()
        conn.execute("INSERT INTO messages(id, conversation_id, seq, native_id, parent_id, author, role, kind, t, "
                     "t_precision, text, state, digest, usage, superseded_by) "
                     "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)", (mid, conversation_id, *row[:13]))
        for name, media, size, source, digest, status in row[13]:
            # Descriptors only: bytes are copied when the owner includes files explicitly.
            conn.execute("INSERT INTO attachments(id, conversation_id, message_id, name, media, size, source, "
                         "digest, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                         (new_id(), conversation_id, mid, name, media, size, source, digest,
                          status if status != "local" else "excluded"))


def current(conn, conversation_id: str) -> tuple[int, str | None]:
    row = conn.execute("SELECT revision, digest FROM copy_revisions WHERE conversation_id = ? ORDER BY revision DESC "
                       "LIMIT 1", (conversation_id,)).fetchone()
    return (row[0], row[1]) if row else (0, None)


def start(conn, conversation_id: str, messages, origin: str) -> None:
    """First retained version of a conversation. `messages`: a list, or `Prepared` before the write."""
    messages = prepare(messages)
    store_messages(conn, conversation_id, messages)
    conn.execute("INSERT INTO copy_revisions(conversation_id, revision, digest, origin, created) VALUES (?, 1, ?, ?, ?)",
                 (conversation_id, content_digest(messages), origin, time.time()))


def add_revision(conn, conversation_id: str, messages, origin: str) -> int | None:
    """Make `messages` the current version, keeping the previous one. Returns the new revision or None."""
    messages = prepare(messages)
    number, digest = current(conn, conversation_id)
    incoming = content_digest(messages)
    if digest == incoming:
        return None
    if number == 0 and conn.execute("SELECT 1 FROM messages WHERE conversation_id = ? LIMIT 1",
                                    (conversation_id,)).fetchone():
        number = 1  # a copy made before revisions were recorded
        conn.execute("INSERT INTO copy_revisions(conversation_id, revision, digest, origin, created) "
                     "VALUES (?, 1, '', 'unrecorded', ?)", (conversation_id, time.time()))
    # Copied file bytes follow their message into the new version; descriptors are recreated from it.
    kept = conn.execute("SELECT a.id, m.native_id, a.name, a.blob FROM attachments a JOIN messages m ON "
                        "m.id = a.message_id WHERE a.conversation_id = ? AND a.blob IS NOT NULL",
                        (conversation_id,)).fetchall()
    conn.execute("DELETE FROM attachments WHERE conversation_id = ? AND blob IS NULL AND message_id IS NOT NULL",
                 (conversation_id,))
    if number:
        conn.execute(f"INSERT INTO message_history(conversation_id, revision, {', '.join(COLUMNS)}) "
                     f"SELECT conversation_id, ?, {', '.join(COLUMNS)} FROM messages WHERE conversation_id = ?",
                     (number, conversation_id))
        conn.execute("DELETE FROM messages WHERE conversation_id = ?", (conversation_id,))
    store_messages(conn, conversation_id, messages)
    for old, native, name, blob in kept:
        row = conn.execute("SELECT a.id FROM attachments a JOIN messages m ON m.id = a.message_id WHERE "
                           "a.conversation_id = ? AND m.native_id = ? AND a.name = ? AND a.blob IS NULL LIMIT 1",
                           (conversation_id, native, name)).fetchone()
        if row:  # the reference moves with the row; an unmatched file stays as history of the older version
            conn.execute("UPDATE attachments SET blob = ?, status = 'local' WHERE id = ?", (blob, row[0]))
            conn.execute("DELETE FROM attachments WHERE id = ?", (old,))
    conn.execute("INSERT INTO copy_revisions(conversation_id, revision, digest, origin, created) VALUES (?, ?, ?, ?, ?)",
                 (conversation_id, number + 1, incoming, origin, time.time()))
    conn.execute("UPDATE conversations SET retention = CASE WHEN retention = 'index' THEN 'snapshot' ELSE retention "
                 "END, availability = 'readable', revision = revision + 1 WHERE id = ?", (conversation_id,))
    return number + 1


def revisions(lib: Library, conversation_id: str) -> list[dict]:
    with lib.read() as conn:
        return [{"revision": r[0], "digest": r[1], "origin": r[2], "created": r[3]} for r in conn.execute(
            "SELECT revision, digest, origin, created FROM copy_revisions WHERE conversation_id = ? ORDER BY revision",
            (conversation_id,))]


def read_revision(lib: Library, conversation_id: str, revision: int) -> list[dict]:
    """Messages of an earlier version (or the current one)."""
    with lib.read() as conn:
        number, _ = current(conn, conversation_id)
        if revision == number:
            rows = conn.execute("SELECT seq, native_id, author, role, kind, t, text, state, superseded_by FROM messages "
                                "WHERE conversation_id = ? ORDER BY seq", (conversation_id,)).fetchall()
        else:
            rows = conn.execute("SELECT seq, native_id, author, role, kind, t, text, state, superseded_by FROM "
                                "message_history WHERE conversation_id = ? AND revision = ? ORDER BY seq",
                                (conversation_id, revision)).fetchall()
            if not rows:
                raise KeyError("no such revision")
    return [{"seq": r[0], "id": r[1], "author": r[2], "role": r[3], "kind": r[4], "t": r[5], "text": unpack_text(r[6]),
             "state": r[7], "superseded": bool(r[8])} for r in rows]
