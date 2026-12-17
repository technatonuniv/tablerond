"""Search over the library: exact text, meaning and hybrid ranking (docs/CHAT_EXCHANGE.md §6, §13).

A fragment is a character range of a stored message (only a passage without a stored message, from a source
indexed in place or a title, keeps its own text), so the text is kept once. The search key is the passage
normalized with NFKC and case folding. With FTS5 there are two contentless full-text tables over that key:
words (unicode61, diacritics removed, with positions for phrases and bm25) and trigrams without positions
(substrings, file paths, code punctuation and languages written without spaces). A trigram lookup only
narrows the candidates; every substring match is confirmed on the passage itself. A query part that
neither can represent, such as a one- or two-character substring, uses a literal scan; without FTS5 the
literal scan answers everything, and `status()` says so.

Meaning is optional: an `Embedder` supplied by the separate package encodes passages and queries in one
declared space; only a completely built (published) space answers, and vectors of different spaces are
never compared. Hybrid fuses the ranked lists by reciprocal rank fusion, promotes exact code and filename
matches, collapses duplicate passages and caps results per conversation. Filters and access rules (Trash,
disconnected sources without a copy, stale revisions) apply before any ranking.
"""
from __future__ import annotations

from array import array
import hashlib
import json
import math
import re
import sqlite3
import threading
import time
import unicodedata
from typing import Iterable, Iterator, Protocol

from .library_sources import check
from .library_store import Library, Priority, Spool, unpack_text

MODES = ("exact", "meaning", "hybrid")
RRF_K = 60
PER_CHAT = 3
SEGMENT = 1200
OVERLAP = 150
MAX_RESULTS = 200
TOKEN = re.compile(r"\w+", re.UNICODE)
# Scripts usually written without spaces: word tokens cannot represent them, trigrams can.
NO_SPACES = re.compile(r"[฀-໿က-႟ក-៿぀-ヿ㐀-䶿一-鿿"
                       r"가-힯豈-﫿]")
CODEISH = re.compile(r"[./\\:_#@$-]|\w\(|[a-z][A-Z]")


def norm(text: str) -> str:
    return unicodedata.normalize("NFKC", text or "").casefold()


def _quote(term: str) -> str:
    return '"' + term.replace('"', '""') + '"'


# -- availability of full-text search ---------------------------------------------------------------------

_ENSURED: dict[str, dict] = {}
_ENSURE_LOCK = threading.Lock()


# The passage of a fragment: its own text, or the range of the stored message (decompressed when packed).
PASSAGE_JOIN = ("LEFT JOIN messages m ON fr.body IS NULL AND m.conversation_id = fr.conversation_id AND "
                "m.seq = fr.seq")
PASSAGE = "coalesce(fr.body, tr_slice(m.text, fr.start, fr.end))"
TABLES = {"fragments_words": "tokenize='unicode61 remove_diacritics 2'",
          "fragments_grams": "tokenize='trigram', detail='none'"}
MAX_GRAMS = 16


def _probe(conn, options: str = "") -> bool:
    try:
        conn.execute(f"CREATE VIRTUAL TABLE temp.tr_probe USING fts5(a{options})")
        conn.execute("DROP TABLE temp.tr_probe")
        return True
    except Exception:
        return False


def _create(conn, name: str, delete: bool) -> None:
    """A contentless table: the index only, no copy of the text. With `contentless_delete` (SQLite 3.43+)
    removed fragments leave the index at once; older builds keep their entries as orphans that never match
    a fragment (identities are never reused) until `compact` rebuilds the table."""
    options = "content='', " + ("contentless_delete=1, " if delete else "") + TABLES[name]
    conn.execute(f"CREATE VIRTUAL TABLE {name} USING fts5(norm, {options})")
    if delete:
        _quiet_deletes(conn, name)
        conn.execute(f"CREATE TRIGGER {name}_ad AFTER DELETE ON fragments BEGIN "
                     f"DELETE FROM {name} WHERE rowid = old.id; END")
    batch = []
    for fid, text in conn.execute(f"SELECT fr.id, {PASSAGE} FROM fragments fr {PASSAGE_JOIN}"):
        batch.append((fid, norm(text)))
        if len(batch) >= 5000:
            conn.executemany(f"INSERT INTO {name}(rowid, norm) VALUES (?, ?)", batch)
            batch = []
    conn.executemany(f"INSERT INTO {name}(rowid, norm) VALUES (?, ?)", batch)


def _quiet_deletes(conn, name: str) -> None:
    """By default FTS5 rewrites a whole segment once a tenth of it is deleted. Replacing the passages of a
    large transcript deletes far more than that, batch after batch, and every batch rewrote the same large
    segments again (seconds growing to a minute per batch). With 0, deleted rows wait as tombstones until
    the ordinary merges that inserts cause, which drop them along the way. Stored in the table itself."""
    conn.execute(f"INSERT INTO {name}({name}, rank) VALUES ('deletemerge', 0)")


def _drop(conn, name: str) -> None:
    conn.execute(f"DROP TRIGGER IF EXISTS {name}_ad")
    try:
        conn.execute(f"DROP TABLE IF EXISTS {name}")
    except sqlite3.DatabaseError:
        # Written by a build with options this one cannot read: remove its shadow tables directly.
        conn.execute("PRAGMA writable_schema = ON")
        conn.executemany("DELETE FROM sqlite_master WHERE name = ?",
                         [(name + suffix,) for suffix in ("", "_data", "_idx", "_docsize", "_config", "_content")])
        conn.execute("PRAGMA writable_schema = OFF")


def ensure(lib: Library) -> dict:
    """Create the full-text tables once per catalogue when FTS5 is available. They are derived data."""
    key = str(lib.path)
    with _ENSURE_LOCK:
        if key in _ENSURED:
            return _ENSURED[key]

    def op(conn):
        state = {"fts5": _probe(conn), "trigram": _probe(conn, ", " + TABLES["fragments_grams"]),
                 "delete": _probe(conn, ", content='', contentless_delete=1")}
        row = conn.execute("SELECT value FROM meta WHERE key = 'search'").fetchone()
        before = json.loads(row[0]) if row else {}
        for name, usable in (("fragments_words", state["fts5"]), ("fragments_grams", state["fts5"] and state["trigram"])):
            present = conn.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (name,)).fetchone()
            if present and (not usable or before.get("delete") != state["delete"]):
                _drop(conn, name)  # this build cannot keep it in step: rebuild it in a form it can
                present = None
            if usable and not present:
                _create(conn, name, state["delete"])
            elif present and state["delete"]:
                _quiet_deletes(conn, name)  # a table made before the setting; idempotent
        conn.execute("INSERT INTO meta(key, value) VALUES ('search', ?) ON CONFLICT(key) DO UPDATE SET "
                     "value = excluded.value", (json.dumps(state),))
        return state
    state = lib.write(op, priority=Priority.HIGH)
    with _ENSURE_LOCK:
        _ENSURED[key] = state
    return state


def compact(lib: Library) -> bool:
    """On a build without contentless deletes: rebuild the full-text tables once orphans outnumber half of
    the live fragments, so the index does not keep growing with every reindex."""
    state = ensure(lib)
    if not state["fts5"] or state["delete"]:
        return False

    def op(conn):
        live = conn.execute("SELECT count(*) FROM fragments").fetchone()[0]
        total = conn.execute("SELECT count(*) FROM fragments_words_docsize").fetchone()[0]
        if total - live <= max(20000, live // 2):
            return False
        for name in TABLES:
            if conn.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (name,)).fetchone():
                _drop(conn, name)
                _create(conn, name, False)
        return True
    return lib.write(op, priority=Priority.BACKGROUND)


# -- segmentation and indexing ------------------------------------------------------------------------------

def segments(text: str, limit: int = SEGMENT, overlap: int = OVERLAP) -> list[tuple[int, int]]:
    """Character ranges along paragraphs and code fences, each at most `limit`, long blocks with overlap."""
    blocks, start, fenced = [], 0, False
    for match in re.finditer(r"\n\s*\n|```", text):
        if match.group().startswith("```"):
            if not fenced and match.start() > start:
                blocks.append((start, match.start()))
                start = match.start()
            elif fenced:
                blocks.append((start, match.end()))
                start = match.end()
            fenced = not fenced
        elif not fenced:
            blocks.append((start, match.end()))
            start = match.end()
    if start < len(text):
        blocks.append((start, len(text)))
    ranges: list[tuple[int, int]] = []
    current = None
    for a, b in blocks:
        if not text[a:b].strip():
            continue
        if b - a > limit:
            if current:
                ranges.append(current)
                current = None
            step = max(1, limit - overlap)
            for s in range(a, b, step):
                ranges.append((s, min(b, s + limit)))
                if s + limit >= b:
                    break
        elif current and b - current[0] <= limit:
            current = (current[0], b)
        else:
            if current:
                ranges.append(current)
            current = (a, b)
    if current:
        ranges.append(current)
    return ranges


def _fragments(title: str, messages: Iterable[dict]) -> Iterator[tuple]:
    """Passages of a conversation in order, one at a time."""
    if title.strip():
        yield (None, None, 0, "title", None, None, None, 0, len(title), title)
    for m in messages:
        if m.get("superseded") or not (m.get("text") or "").strip():
            continue  # replaced alternatives are shown on demand, not searched
        kind = "tool" if str(m.get("kind", "")).startswith("tool") else "message"
        for part, (a, b) in enumerate(segments(m["text"])):
            yield (m.get("id"), m.get("seq"), part, kind, m.get("role"), m.get("author"), m.get("t"), a, b,
                   m["text"][a:b])


class _Stored:
    """The stored text of a copy's messages, read along with passages that arrive in sequence order: one
    cursor over the copy, one message decompressed at a time."""

    def __init__(self, conn, conversation_id: str, start: int = -1):
        self.conn, self.conversation_id = conn, conversation_id
        self.rows = conn.execute("SELECT seq, text FROM messages WHERE conversation_id = ? AND seq >= ? ORDER BY seq",
                                 (conversation_id, start))
        self.seq, self.text = -1, None

    def get(self, seq: int) -> str | None:
        if seq == self.seq:
            return self.text
        if seq < self.seq:  # out of order: look it up directly
            row = self.conn.execute("SELECT text FROM messages WHERE conversation_id = ? AND seq = ?",
                                    (self.conversation_id, seq)).fetchone()
            return unpack_text(row[0]) if row else None
        for found, text in self.rows:
            if found >= seq:
                self.seq, self.text = found, unpack_text(text)
                return self.text if found == seq else None
        self.seq, self.text = seq, None
        return None


FTS_BATCH = 2000
DELETE_BATCH = 500  # about a tenth of a second per transaction
INDEX_SLICE = 0.25  # seconds of writing per transaction while a large transcript is replaced


def index_conversation(lib: Library, conversation_id: str, messages: Iterable[dict], revision: str | None,
                       cancel: threading.Event | None = None) -> bool:
    """Replace the conversation's fragments when its content changed. Identical input is a no-op.

    Passages are cut, normalized and digested before the write, into a spool (bounded memory, spilled to
    disk for a large transcript); the write then replaces the conversation's fragments in one transaction."""
    with lib.read() as conn:
        row = conn.execute("SELECT title, retention FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        if not row:
            raise KeyError("unknown conversation")
    spool = lib.spool() if not lib.read_only else None
    try:
        return _index(lib, conversation_id, row, messages, revision, spool, cancel)
    finally:
        if spool is not None:
            spool.close()


def _index(lib, conversation_id, row, messages, revision, spool, cancel=None) -> bool:
    spool = spool if spool is not None else Spool()
    h = hashlib.sha256()
    for r in _fragments(row[0], messages):
        key = norm(r[9])
        h.update(json.dumps(r[:9] + (hashlib.sha256(r[9].encode()).hexdigest(),), default=str).encode())
        spool.add((*r, key, hashlib.sha256(key.encode()).digest()[:16]), 2 * len(r[9]) + 160)
    digest = h.hexdigest()
    count = spool.count

    tables: list[str] = []

    def unchanged(conn) -> bool:
        state = conn.execute("SELECT revision, digest FROM index_state WHERE conversation_id = ?",
                             (conversation_id,)).fetchone()
        if state and state[1] == digest:
            if state[0] != revision:
                conn.execute("UPDATE index_state SET revision = ?, updated = ? WHERE conversation_id = ?",
                             (revision, time.time(), conversation_id))
            return True
        tables[:] = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE name IN (?, ?)",
                                                tuple(TABLES))]
        return False

    def insert(conn, rows, stored) -> None:
        keys = []
        for r in rows:
            # Only a range that really is the stored message's text points into it; anything else keeps its own.
            body = r[9]
            if stored is not None and r[3] != "title" and r[1] is not None:
                text = stored.get(r[1])
                if text is not None and text[r[7]:r[8]] == r[9]:
                    body = None
            fid = conn.execute(
                "INSERT INTO fragments(conversation_id, message, seq, part, kind, role, author, t, start, end, body, "
                "digest) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (conversation_id, *r[:9], body, r[11])).lastrowid
            keys.append((fid, r[10]))
        for name in tables:
            conn.executemany(f"INSERT INTO {name}(rowid, norm) VALUES (?, ?)", keys)

    def publish(conn) -> None:
        conn.execute("INSERT INTO index_state(conversation_id, revision, digest, fragments, updated) VALUES "
                     "(?, ?, ?, ?, ?) ON CONFLICT(conversation_id) DO UPDATE SET revision = excluded.revision, "
                     "digest = excluded.digest, fragments = excluded.fragments, updated = excluded.updated",
                     (conversation_id, revision, digest, count, time.time()))

    ensure(lib)
    key = f"index:{conversation_id}"
    if count <= FTS_BATCH:
        def op(conn):
            if unchanged(conn):
                return False
            conn.execute("DELETE FROM fragments WHERE conversation_id = ?", (conversation_id,))
            # A retained copy holds every message: its passages are ranges of the stored text, not copies of it.
            insert(conn, spool, _Stored(conn, conversation_id) if row[1] != "index" else None)
            publish(conn)
            return True
        return lib.write(op, priority=Priority.BACKGROUND, key=key)
    # A large transcript is replaced in batches, each its own short transaction, so the owner's own changes
    # are never queued behind it. Search leaves the conversation out meanwhile: its index state is removed
    # first and written last, and only a current index state makes passages searchable (`_filters`). An
    # interrupted pass leaves no state, so the next pass starts over and clears what was written.

    def begin(conn):
        if unchanged(conn):
            return False
        conn.execute("DELETE FROM index_state WHERE conversation_id = ?", (conversation_id,))
        return True
    if not lib.write(begin, priority=Priority.BACKGROUND, key=key):
        return False
    while lib.write(lambda conn: conn.execute(
            "DELETE FROM fragments WHERE id IN (SELECT id FROM fragments WHERE conversation_id = ? LIMIT ?)",
            (conversation_id, DELETE_BATCH)).rowcount, priority=Priority.BACKGROUND, key=key):
        pass
    rows = iter(spool)

    def step(conn) -> bool:
        """Write passages for about INDEX_SLICE seconds; True once all are written and published."""
        deadline = time.monotonic() + INDEX_SLICE
        taken, stored = [], None
        for r in rows:
            if stored is None and row[1] != "index":
                stored = _Stored(conn, conversation_id, r[1] if r[1] is not None else -1)
            taken.append(r)
            if len(taken) >= 50:
                insert(conn, taken, stored)
                taken = []
                if time.monotonic() > deadline:
                    return False
        insert(conn, taken, stored)
        publish(conn)
        return True
    while not lib.write(step, priority=Priority.BACKGROUND, key=key):
        check(cancel)
    return True


# The content revision a text index must match: the source revision for a chat indexed in place, the copy
# itself for a retained copy. Row revisions (bumped by every organization change) are not content.
CONTENT_REVISION = ("(CASE WHEN c.retention = 'index' THEN (SELECT so.source_revision FROM source_objects so "
                    "WHERE so.local_kind = 'conversation' AND so.local_id = c.id AND so.kind = 'chat') "
                    "ELSE 'copy:' || coalesce((SELECT max(r.revision) FROM copy_revisions r WHERE "
                    "r.conversation_id = c.id), 0) END)")


def _current_revision(conn, conversation_id: str) -> str | None:
    row = conn.execute(f"SELECT {CONTENT_REVISION} FROM conversations c WHERE c.id = ?", (conversation_id,)).fetchone()
    return row[0] if row else None


def set_text_index(lib: Library, connection_id: str, enabled: bool) -> None:
    """Reversible choice to keep a local full-text index of a source that is indexed in place. Turning it
    off clears that text; independent copies stay searchable."""
    def op(conn):
        row = conn.execute("SELECT options FROM connections WHERE id = ?", (connection_id,)).fetchone()
        if not row:
            raise KeyError("unknown connection")
        options = json.loads(row[0])
        options["text_index"] = bool(enabled)
        conn.execute("UPDATE connections SET options = ?, revision = revision + 1 WHERE id = ?",
                     (json.dumps(options), connection_id))
        if not enabled:
            _clear(conn, connection_id, copies=False)
    lib.write(op, priority=Priority.HIGH, key=f"connection:{connection_id}")


def _clear(conn, connection_id: str | None, *, copies: bool) -> int:
    where = "1" if connection_id is None else ("id IN (SELECT local_id FROM source_objects WHERE local_kind = "
                                                "'conversation' AND connection_id = ?)")
    args = () if connection_id is None else (connection_id,)
    if not copies:
        where += " AND retention = 'index'"
    chats = [r[0] for r in conn.execute(f"SELECT id FROM conversations WHERE {where}", args)]
    for chat in chats:
        conn.execute("DELETE FROM fragments WHERE conversation_id = ?", (chat,))
        conn.execute("DELETE FROM index_state WHERE conversation_id = ?", (chat,))
    return len(chats)


def clear(lib: Library, connection_id: str | None = None, *, vectors_only: bool = False) -> int:
    """Clear derived search data (all of it, or one connection's); originals and copies stay."""
    def op(conn):
        if vectors_only:
            if connection_id is None:
                return conn.execute("DELETE FROM vectors").rowcount
            return conn.execute("DELETE FROM vectors WHERE fragment_id IN (SELECT f.id FROM fragments f JOIN "
                                "source_objects so ON so.local_id = f.conversation_id AND so.local_kind = "
                                "'conversation' WHERE so.connection_id = ?)", (connection_id,)).rowcount
        return _clear(conn, connection_id, copies=True)
    return lib.write(op, priority=Priority.HIGH)


def pending(lib: Library, limit: int = 100) -> list[dict]:
    """Conversations whose text index is missing or older than their content, in an indexable scope."""
    with lib.read() as conn:
        rows = conn.execute(
            f"SELECT c.id, c.retention, so.connection_id, {CONTENT_REVISION}, c.revision, s.revision, cn.state, "
            "cn.options FROM conversations c LEFT JOIN source_objects so ON so.local_kind = 'conversation' AND "
            "so.local_id = c.id AND so.kind = 'chat' LEFT JOIN connections cn ON cn.id = so.connection_id "
            "LEFT JOIN index_state s ON s.conversation_id = c.id WHERE c.trashed IS NULL AND "
            "c.availability != 'excluded' ORDER BY c.last_activity DESC").fetchall()
    out = []
    for cid, retention, connection, current, _, indexed, state, options in rows:
        if retention == "index" and (state != "connected" or not json.loads(options or "{}").get("text_index")):
            continue
        if indexed != current:
            out.append({"id": cid, "connection": connection, "revision": current})
            if len(out) >= limit:
                break
    return out


def index_pending(lib: Library, read, cancel: threading.Event | None = None, limit: int = 100) -> int:
    """Index pending conversations. `read(conversation_id)` returns its messages (copy or source stream)."""
    done = 0
    for item in pending(lib, limit):
        check(cancel)
        try:
            # `read` may stream: a source that turns unreadable midway surfaces here, not before.
            index_conversation(lib, item["id"], read(item["id"]), item["revision"], cancel)
        except (LookupError, PermissionError, OSError, ValueError):
            continue  # unreadable now; coverage shows it as pending
        done += 1
    return done


# -- meaning ------------------------------------------------------------------------------------------------

class Embedder(Protocol):
    """Supplied by the optional semantic package. `config` names the space: model, version, tokenizer,
    segmentation, dimension and normalization."""
    config: dict

    def encode(self, texts: list[str], kind: str) -> list[list[float]]: ...


def space_id(config: dict) -> str:
    return hashlib.sha256(json.dumps({**config, "segmentation": [SEGMENT, OVERLAP]}, sort_keys=True).encode()
                          ).hexdigest()[:24]


def _pack(vector: list[float]) -> bytes:
    length = math.sqrt(sum(v * v for v in vector)) or 1.0
    return array("f", (v / length for v in vector)).tobytes()


def embed_pending(lib: Library, embedder: Embedder, cancel: threading.Event | None = None, batch: int = 32,
                  limit: int = 4096) -> dict:
    """Encode fragments that have no vector in this space yet; publish the space once everything indexed
    has a vector. Vectors are cached by content digest within a space."""
    space = space_id(embedder.config)
    lib.write(lambda conn: conn.execute(
        "INSERT INTO vector_spaces(space, config, created, updated) VALUES (?, ?, ?, ?) ON CONFLICT DO NOTHING",
        (space, json.dumps(embedder.config, sort_keys=True), time.time(), time.time())), priority=Priority.BACKGROUND)
    done = 0
    while done < limit:
        check(cancel)
        with lib.read() as conn:
            todo = conn.execute(f"SELECT fr.id, coalesce({PASSAGE}, ''), fr.digest, (SELECT v.vector FROM vectors v "
                                "JOIN fragments g ON g.id = v.fragment_id WHERE v.space = ? AND v.digest = fr.digest "
                                f"LIMIT 1) FROM fragments fr {PASSAGE_JOIN} WHERE NOT EXISTS (SELECT 1 FROM vectors v "
                                "WHERE v.fragment_id = fr.id AND v.space = ?) LIMIT ?", (space, space, batch)).fetchall()
        if not todo:
            break
        fresh = [r for r in todo if r[3] is None]
        encoded = embedder.encode([r[1] for r in fresh], "passage") if fresh else []
        if len(encoded) != len(fresh) or any(len(v) != embedder.config["dimension"] for v in encoded):
            raise ValueError("the embedder returned vectors of the wrong shape")
        packed = {r[0]: _pack(v) for r, v in zip(fresh, encoded)}
        lib.write(lambda conn, t=todo, p=packed: conn.executemany(
            "INSERT OR REPLACE INTO vectors(fragment_id, space, digest, vector) VALUES (?, ?, ?, ?)",
            [(r[0], space, r[2], p.get(r[0], r[3])) for r in t]), priority=Priority.BACKGROUND)
        done += len(todo)
    with lib.read() as conn:
        missing = conn.execute("SELECT count(*) FROM fragments f WHERE NOT EXISTS (SELECT 1 FROM vectors v WHERE "
                               "v.fragment_id = f.id AND v.space = ?)", (space,)).fetchone()[0]
    if not missing:
        lib.write(lambda conn: conn.execute("UPDATE vector_spaces SET state = CASE WHEN space = ? THEN 'published' "
                                            "WHEN state = 'published' THEN 'retired' ELSE state END, updated = ?",
                                            (space, time.time())), priority=Priority.BACKGROUND)
    return {"space": space, "encoded": done, "missing": missing}


# -- querying -----------------------------------------------------------------------------------------------

def parse(query: str) -> dict:
    """Quoted phrases must match exactly; other words are terms. Code-like terms prefer literal matching."""
    phrases = [p for p in re.findall(r'"([^"]+)"', query) if p.strip()]
    rest = re.sub(r'"[^"]*"', " ", query)
    terms = [t for t in rest.split() if t.strip()]
    return {"phrases": [norm(p) for p in phrases], "terms": [norm(t) for t in terms],
            "code": [norm(t) for t in terms + phrases if CODEISH.search(t)]}


def _filters(f: dict, indexed: bool = True) -> tuple[str, list]:
    """Access first (Trash, disconnected sources without a copy, stale revisions), then the owner's filters.
    `indexed=False` selects the chats without a current text index instead, for matching by title."""
    where = ["c.trashed IS NULL", "c.availability != 'excluded'",
             "(c.retention != 'index' OR EXISTS (SELECT 1 FROM source_objects so JOIN connections cn ON "
             "cn.id = so.connection_id WHERE so.local_kind = 'conversation' AND so.local_id = c.id AND "
             "cn.state = 'connected'))",
             ("" if indexed else "NOT ") +
             f"EXISTS (SELECT 1 FROM index_state s WHERE s.conversation_id = c.id AND s.revision IS {CONTENT_REVISION})"]
    args: list = []
    if f.get("project"):
        where.append("c.project_id = ?")
        args.append(f["project"])
    connections = [f["connection"]] if f.get("connection") else list(f.get("connections") or [])
    if connections:
        where.append("EXISTS (SELECT 1 FROM source_objects so WHERE so.local_kind = 'conversation' AND "
                     "so.local_id = c.id AND so.connection_id IN (%s))" % ",".join("?" * len(connections)))
        args += connections
    if f.get("origin"):
        where.append("c.origin = ?")
        args.append(f["origin"])
    if f.get("folder"):
        where.append("c.id IN (SELECT id FROM local_chats WHERE folder IN (WITH RECURSIVE t(id) AS (SELECT ? UNION "
                     "SELECT lf.id FROM local_folders lf JOIN t ON lf.parent = t.id) SELECT id FROM t))")
        args.append(f["folder"])
    if f.get("participant"):
        where.append("(fr.author = ? OR fr.role = ?)")
        args += [f["participant"], f["participant"]]
    if f.get("model"):
        where.append("(json_extract(c.details, '$.model') = ? OR fr.author LIKE ?)")
        args += [f["model"], f"%:{f['model']}"]
    if f.get("since") is not None:
        where.append("coalesce(fr.t, c.last_activity) >= ?")
        args.append(f["since"])
    if f.get("until") is not None:
        where.append("coalesce(fr.t, c.last_activity) <= ?")
        args.append(f["until"])
    archived = f.get("archived", "include")
    if archived == "only":
        where.append("(c.archived = 1 OR c.source_archived = 1)")
    elif archived == "exclude":
        where.append("c.archived = 0 AND c.source_archived = 0")
    if f.get("pinned"):
        where.append("c.pinned = 1")
    if f.get("attachments"):
        where.append("EXISTS (SELECT 1 FROM attachments a WHERE a.conversation_id = c.id)")
    if f.get("tool") is not None:
        where.append("fr.kind = 'tool'" if f["tool"] else "fr.kind != 'tool'")
    return " AND ".join(where), args


COMMON = "Very common words: ranked among the most recent matches. Add a word or a filter to narrow the search."
WINDOW = 20000


def _word_hits(conn, words: list[str], where: str, args: list, limit: int,
               any_term: bool) -> tuple[list[int] | None, bool]:
    """Fast path for a query of whole words. FTS5 returns matches newest first and stops early, so only a
    window of them is scored with bm25, joined and filtered; the window grows while filters reject too many.
    Words found in most of the library would otherwise cost a bm25 score for every passage (seconds for a
    million). Returns the ranked IDs and whether the window was cut short (the search says so), or None
    when every whole-word match was considered and too few qualified (the full query decides then)."""
    match = (" OR " if any_term else " AND ").join(_quote(w) for w in words)
    window = WINDOW
    while True:
        top = conn.execute("SELECT rowid, bm25(fragments_words) FROM fragments_words WHERE fragments_words MATCH ? "
                           "ORDER BY rowid DESC LIMIT ?", (match, window)).fetchall()
        cut = len(top) >= window
        rows = conn.execute(
            "WITH top(rid, score) AS MATERIALIZED (SELECT json_extract(value, '$[0]'), json_extract(value, '$[1]') "
            "FROM json_each(?)) SELECT fr.id FROM top JOIN fragments fr ON fr.id = top.rid JOIN conversations c ON "
            f"c.id = fr.conversation_id WHERE {where} ORDER BY top.score, c.last_activity DESC, fr.id LIMIT ?",
            (json.dumps(top), *args, limit)).fetchall()
        if len(rows) >= limit:
            return [r[0] for r in rows], cut
        if not cut:
            return None, False  # every whole-word match was considered; substring matches may still add more
        window *= 4


def _text_hits(conn, q: dict, where: str, args: list, fts: dict, limit: int,
               any_term: bool = False) -> tuple[list[int], list[str]]:
    """Fragment IDs ranked by the text methods, and the methods used. Every term must match (or any, for
    context retrieval from a task description); a word term matches a whole word or a substring."""
    conditions, values, methods = [], [], set()
    words_table, grams_table = fts.get("fts5"), fts.get("fts5") and fts.get("trigram")

    def literal(term):
        check_text = f"instr(tr_norm({PASSAGE}), ?) > 0"
        if grams_table and len(term) >= 3:
            methods.add("substring")
            # Trigrams without positions find candidates; the passage itself confirms the substring.
            grams = sorted({term[i:i + 3] for i in range(len(term) - 2)})
            if len(grams) > MAX_GRAMS:
                grams = [grams[round(i * (len(grams) - 1) / (MAX_GRAMS - 1))] for i in range(MAX_GRAMS)]
            return (f"(fr.id IN (SELECT rowid FROM fragments_grams WHERE fragments_grams MATCH ?) AND {check_text})",
                    [" AND ".join(_quote(g) for g in grams), term])
        methods.add("literal")
        return check_text, [term]

    words = [t for t in q["terms"] if TOKEN.fullmatch(t) and not NO_SPACES.search(t)]
    if words_table and words and len(words) == len(q["terms"]) and not q["phrases"]:
        # Enough whole-word matches rank ahead of any substring-only match anyway (those have no score).
        fast, cut = _word_hits(conn, words, where, args, limit, any_term)
        if fast is not None:
            return fast, ["words", "window"] if cut else ["words"]
    for term in q["terms"] + q["phrases"]:
        options = []
        if term in words and words_table:
            methods.add("words")
            options.append(("fr.id IN (SELECT rowid FROM fragments_words WHERE fragments_words MATCH ?)",
                            [_quote(term)]))
        options.append(literal(term))
        conditions.append("(" + " OR ".join(o[0] for o in options) + ")")
        values += [v for o in options for v in o[1]]
    ranked, rank, rank_args = "", "NULL", []
    if words_table and words:
        # One full-text pass ranks every match. A per-row subquery would repeat the whole MATCH for each
        # fragment found, which is quadratic for common words (seconds on a few thousand messages).
        ranked = ("WITH ranked(rid, score) AS MATERIALIZED (SELECT rowid, bm25(fragments_words) FROM "
                  "fragments_words WHERE fragments_words MATCH ?) ")
        rank = "ranked.score"
        rank_args = [" OR ".join(_quote(w) for w in words)]
    rows = conn.execute(
        f"{ranked}SELECT fr.id, {rank} AS score FROM fragments fr JOIN conversations c ON c.id = fr.conversation_id "
        f"{'LEFT JOIN ranked ON ranked.rid = fr.id ' if ranked else ''}{PASSAGE_JOIN} "
        f"WHERE {where} AND ({(' OR ' if any_term else ' AND ').join(conditions)}) "
        f"ORDER BY score IS NULL, score, c.last_activity DESC, fr.id "
        f"LIMIT ?", (*rank_args, *args, *values, limit)).fetchall()
    return [r[0] for r in rows], sorted(methods)


def _title_hits(conn, q: dict, filters: dict, limit: int) -> list[tuple]:
    """Chats without a current text index, matched by the title already in the catalogue: no message text
    is read or stored for this. Message filters cannot hold for them, so a participant or tool filter
    excludes them."""
    if filters.get("participant") or filters.get("tool") is not None:
        return []
    where, args = _filters(filters, indexed=False)
    needles = [norm(t) for t in q["terms"] + q["phrases"]]
    out = []
    # `fr` stands for the absent fragment, so the shared filters read its columns as unknown.
    for r in conn.execute(
            f"SELECT c.id, coalesce(c.local_title, c.title), c.origin, c.project_id, c.last_activity, (SELECT "
            f"so.source_revision FROM source_objects so WHERE so.local_kind = 'conversation' AND so.local_id = "
            f"c.id AND so.kind = 'chat') FROM conversations c LEFT JOIN (SELECT NULL AS author, NULL AS role, "
            f"NULL AS t, NULL AS kind) fr WHERE {where} ORDER BY c.last_activity DESC", args):
        if r[1] and all(n in norm(r[1]) for n in needles):
            out.append(r)
            if len(out) >= limit:
                break
    return out


def _meaning_hits(conn, query: str, embedder: Embedder | None, where: str, args: list,
                  limit: int) -> tuple[list[int], str | None]:
    if embedder is None:
        return [], "no semantic package"
    space = space_id(embedder.config)
    row = conn.execute("SELECT state FROM vector_spaces WHERE space = ?", (space,)).fetchone()
    if not row or row[0] != "published":
        return [], "semantic index is still being built"
    query_blob = _pack(embedder.encode([query], "query")[0])
    # Exact baseline: every eligible vector of the published space, filtered before scoring.
    rows = conn.execute(f"SELECT fr.id, v.vector FROM fragments fr JOIN conversations c ON "
                        f"c.id = fr.conversation_id JOIN vectors v ON v.fragment_id = fr.id AND v.space = ? "
                        f"WHERE {where}", (space, *args)).fetchall()
    if not rows:
        return [], None
    try:
        import numpy as np  # present whenever the semantic component is; scoring in bulk
    except ImportError:
        np = None
    if np is not None:
        matrix = np.frombuffer(b"".join(r[1] for r in rows), dtype=np.float32).reshape(len(rows), -1)
        scores = matrix @ np.frombuffer(query_blob, dtype=np.float32)
        order = np.argsort(-scores, kind="stable")[:limit]
        return [rows[i][0] for i in order], None
    target = array("f")
    target.frombytes(query_blob)
    scored = []
    for fid, blob in rows:
        vector = array("f")
        vector.frombytes(blob)
        scored.append((sum(a * b for a, b in zip(target, vector)), fid))
    scored.sort(reverse=True)
    return [fid for _, fid in scored[:limit]], None


def _excerpt(text: str, needles: list[str], width: int = 160) -> tuple[str, list[tuple[int, int]]]:
    folded, where = [], []
    for i, ch in enumerate(text):
        piece = norm(ch)
        folded.append(piece)
        where.extend([i] * len(piece))
    joined = "".join(folded)
    spans = []
    for needle in needles:
        at = joined.find(needle)
        if at >= 0 and needle:
            spans.append((where[at], where[min(at + len(needle), len(where)) - 1] + 1))
    first = min((s[0] for s in spans), default=0)
    start = max(0, first - width // 3)
    end = min(len(text), start + width)
    # Whole words at both ends, whitespace (line breaks, indentation) collapsed to single spaces, and an
    # ellipsis where the passage continues; highlight offsets follow every change.
    while 0 < start < first and not text[start - 1].isspace() and first - start < width // 3 + 20:
        start -= 1
    while start < first and start > 0 and not text[start - 1].isspace():
        start += 1
    while end < len(text) and not text[end].isspace() and end - start < width + 20:
        end += 1
    out, mapping, space, size = [], {}, False, 0
    if start > 0:
        out.append("… ")
        size = 2
    for i in range(start, end):
        mapping[i] = size  # running length: recounting the output for every character was quadratic
        # Markdown emphasis, code ticks, table bars and rules are noise in a one-line preview.
        if text[i] in "*`":
            continue
        rule = text[i] == "-" and "---" in (text[max(0, i - 2):i + 1], text[max(0, i - 1):i + 2], text[i:i + 3])
        if text[i] == "|" or rule or text[i].isspace():
            if not space and out and not out[-1].endswith(" "):
                out.append(" ")
                size += 1
            space = True
            continue
        space = False
        out.append(text[i])
        size += 1
    mapping[end] = size
    excerpt = "".join(out).rstrip()
    if end < len(text):
        excerpt += " …"
    return excerpt, [(mapping[a], mapping[b]) for a, b in spans if a >= start and b <= end]


def search(lib: Library, query: str, *, mode: str = "hybrid", filters: dict | None = None,
           embedder: Embedder | None = None, limit: int = 50, any_term: bool = False) -> dict:
    """Ranked passages with the source, place and reason for each result, plus what was searched."""
    if mode not in MODES:
        raise ValueError("unknown search mode")
    limit = max(1, min(int(limit), MAX_RESULTS))
    fts = ensure(lib) if lib.writer is not None else _read_state(lib)
    q = parse(query)
    if not (q["terms"] or q["phrases"]):
        return {"results": [], "methods": [], "notes": [], "coverage": coverage(lib)}
    with lib.read() as conn:
        where, args = _filters(filters or {})
        text, methods, notes = [], [], []
        if mode in ("exact", "hybrid"):
            text, methods = _text_hits(conn, q, where, args, fts, MAX_RESULTS * 2, any_term)
            if "window" in methods:
                methods.remove("window")
                notes.append(COMMON)
        meaning = []
        if mode in ("meaning", "hybrid"):
            meaning, note = _meaning_hits(conn, query, embedder, where, args, MAX_RESULTS * 2)
            if note:
                notes.append(note if mode == "meaning" else f"Hybrid used text only: {note}")
            else:
                methods.append("meaning")
        if not fts.get("fts5"):
            notes.append("Full-text search (FTS5) is not available in this SQLite build; using a plain scan")
        if q["phrases"] and mode == "meaning":
            notes.append("Quoted phrases need Exact or Hybrid")
        scores: dict[int, float] = {}
        reasons: dict[int, dict] = {}
        for name, ranked in (("text", text), ("meaning", meaning)):
            for position, fid in enumerate(ranked, 1):
                scores[fid] = scores.get(fid, 0.0) + 1.0 / (RRF_K + position)
                reasons.setdefault(fid, {})[f"{name}_rank"] = position
        ids = list(scores)
        rows = {}
        if ids:
            for r in conn.execute(
                    "SELECT fr.id, fr.conversation_id, fr.message, fr.seq, fr.kind, fr.role, fr.author, fr.t, "
                    f"fr.start, fr.end, {PASSAGE}, NULL, fr.digest, coalesce(c.local_title, c.title), c.origin, "
                    "c.project_id, (SELECT so.source_revision FROM source_objects so WHERE so.local_kind = "
                    "'conversation' AND so.local_id = c.id AND so.kind = 'chat') FROM fragments fr JOIN "
                    f"conversations c ON c.id = fr.conversation_id {PASSAGE_JOIN} WHERE fr.id IN (%s)"
                    % ",".join("?" * len(ids)), ids):
                if r[10] is not None:  # a passage whose stored message is gone is stale and hidden anyway
                    rows[r[0]] = r[:11] + (norm(r[10]),) + r[12:]
        # Exact code and filename matches come first; then fused rank.
        for fid in ids:
            if q["code"] and rows.get(fid) and all(code in rows[fid][11] for code in q["code"]):
                reasons[fid]["exact"] = True
                scores[fid] += 1.0
        results, per_chat, seen_digest = [], {}, set()
        for fid in sorted(ids, key=lambda i: (-scores[i], i)):
            r = rows.get(fid)
            if r is None or r[12] in seen_digest:
                continue  # an identical passage elsewhere is shown once
            if per_chat.get(r[1], 0) >= PER_CHAT:
                continue
            seen_digest.add(r[12])
            per_chat[r[1]] = per_chat.get(r[1], 0) + 1
            excerpt, spans = _excerpt(r[10], q["phrases"] + q["terms"])
            results.append({"conversation": r[1], "title": r[13], "origin": r[14], "project": r[15],
                            "revision": r[16], "message": r[2], "seq": r[3], "kind": r[4], "role": r[5],
                            "author": r[6], "t": r[7], "range": [r[8], r[9]], "excerpt": excerpt,
                            "highlights": spans, "score": round(scores[fid], 6), "why": reasons[fid]})
            if len(results) >= limit:
                break
        if mode != "meaning" and len(results) < limit:
            titled = _title_hits(conn, q, filters or {}, limit - len(results))
            for r in titled:
                excerpt, spans = _excerpt(r[1], q["phrases"] + q["terms"])
                results.append({"conversation": r[0], "title": r[1], "origin": r[2], "project": r[3],
                                "revision": r[5], "message": None, "seq": None, "kind": "title", "role": None,
                                "author": None, "t": r[4], "range": [0, len(r[1])], "excerpt": excerpt,
                                "highlights": spans, "score": 0.0, "why": {"title_only": True}})
            if titled:
                methods.append("title")
                notes.append("Some chats matched by title only: their messages are not indexed")
    return {"results": results, "methods": methods, "notes": notes, "coverage": coverage(lib)}


def _read_state(lib: Library) -> dict:
    with lib.read() as conn:
        row = conn.execute("SELECT value FROM meta WHERE key = 'search'").fetchone()
    return json.loads(row[0]) if row else {"fts5": False, "trigram": False}


def status(lib: Library) -> dict:
    """What search can do now: FTS5 and trigram availability, and the semantic spaces."""
    state = _read_state(lib)
    with lib.read() as conn:
        spaces = [{"space": r[0], "config": json.loads(r[1]), "state": r[2],
                   "vectors": conn.execute("SELECT count(*) FROM vectors WHERE space = ?", (r[0],)).fetchone()[0]}
                  for r in conn.execute("SELECT space, config, state FROM vector_spaces").fetchall()]
    return {**state, "spaces": spaces}


_COVERAGE: dict[tuple, list[dict]] = {}


def coverage(lib: Library) -> list[dict]:
    """Per connection (and independent copies): how much is searchable and what was skipped. Kept until the
    catalogue changes: `data_version` of a reading connection moves with every commit of another one."""
    with lib.read() as conn:
        key = (str(lib.path), id(conn), conn.execute("PRAGMA data_version").fetchone()[0])
        if key in _COVERAGE:
            return [dict(c) for c in _COVERAGE[key]]
        out = []
        for cid, label, state, options in conn.execute("SELECT id, label, state, options FROM connections"):
            total, copies, indexed = conn.execute(
                "SELECT count(*), sum(c.retention != 'index'), sum(s.conversation_id IS NOT NULL) FROM conversations c "
                "JOIN source_objects so ON so.local_kind = 'conversation' AND so.local_id = c.id AND so.kind = 'chat' "
                f"LEFT JOIN index_state s ON s.conversation_id = c.id AND s.revision IS {CONTENT_REVISION} "
                "WHERE so.connection_id = ? AND "
                "c.trashed IS NULL", (cid,)).fetchone()
            enabled = bool(json.loads(options or "{}").get("text_index"))
            out.append({"connection": cid, "label": label, "state": state, "total": total or 0,
                        "copies": copies or 0, "indexed": indexed or 0, "text_index": enabled,
                        "skipped": state != "connected" and (total or 0) > (copies or 0)})
        if len(_COVERAGE) > 32:
            _COVERAGE.clear()
        _COVERAGE[key] = out
        return [dict(c) for c in out]
