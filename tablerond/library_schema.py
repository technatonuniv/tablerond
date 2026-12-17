"""Versioned SQLite schema of the chat library (docs/CHAT_EXCHANGE.md §5, §12, §15).

The catalogue owns placement, mappings, retained snapshots, revisions, receipts, cursors and durable job
state. Native project chats and vendor stores stay authoritative for their own history; indexes built
from them are rebuildable. Every migration is one script; `PRAGMA user_version` records the applied count.
"""
from __future__ import annotations

import sqlite3
from pathlib import Path
import secrets
import time

CONNECTORS = ("tablerond", "codex", "claude", "antigravity", "gemini_cli", "gemini_apps", "archive")
RELATIONS = ("fork_of", "agent_of", "continued_from", "derived_from", "related_to")
NODE_KINDS = ("project", "folder", "conversation", "branch", "message", "model", "seat", "agent", "team", "run", "task",
              "decision", "alternative", "hypothesis", "issue", "document", "file", "commit", "release",
              "verification")
EDGE_TYPES = ("contains", "discusses", "proposes", "approves", "rejects", "depends_on", "implements", "changes",
              "verifies", "included_in", "contradicts", "supersedes") + RELATIONS
JOB_STATES = ("queued", "running", "waiting", "completed", "partial", "cancelled", "failed", "unknown")


def _in(values) -> str:
    return "(" + ", ".join(f"'{v}'" for v in values) + ")"


# Each entry is applied once, in order, inside one transaction. Never edit a released entry: append a new one.
MIGRATIONS: tuple[str, ...] = (
    f"""
    CREATE TABLE meta (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    );

    -- One row per connected installation, profile, folder or file source.
    CREATE TABLE connections (
        id TEXT PRIMARY KEY,
        connector TEXT NOT NULL CHECK (connector IN {_in(CONNECTORS)}),
        profile_ns TEXT NOT NULL,
        label TEXT NOT NULL,
        state TEXT NOT NULL DEFAULT 'disconnected' CHECK (state IN ('connected', 'paused', 'disconnected')),
        storage TEXT NOT NULL DEFAULT 'index' CHECK (storage IN ('index', 'copy', 'mirror')),
        options TEXT NOT NULL DEFAULT '{{}}',
        created REAL NOT NULL,
        updated REAL NOT NULL,
        revision INTEGER NOT NULL DEFAULT 1,
        UNIQUE (connector, profile_ns)
    );

    CREATE TABLE projects (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        local_name TEXT,
        pinned INTEGER NOT NULL DEFAULT 0,
        archived INTEGER NOT NULL DEFAULT 0,
        created REAL NOT NULL,
        updated REAL NOT NULL,
        revision INTEGER NOT NULL DEFAULT 1
    );

    -- A project may own several roots, with or without Git. Display paths are kept as recorded;
    -- volume and file identity confirm a match, a path prefix alone never does.
    CREATE TABLE roots (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        display_path TEXT NOT NULL,
        canonical TEXT,
        volume TEXT,
        file_id TEXT,
        position INTEGER NOT NULL DEFAULT 0,
        online INTEGER NOT NULL DEFAULT 1 CHECK (online IN (0, 1))
    );
    CREATE INDEX roots_project ON roots(project_id, position);

    -- Logical folders: unlimited nesting, kept acyclic by the library service.
    CREATE TABLE folders (
        id TEXT PRIMARY KEY,
        project_id TEXT REFERENCES projects(id) ON DELETE SET NULL,
        parent_id TEXT REFERENCES folders(id) ON DELETE RESTRICT,
        name TEXT NOT NULL,
        position INTEGER NOT NULL DEFAULT 0,
        origin TEXT NOT NULL DEFAULT 'local' CHECK (origin IN ('local', 'source')),
        -- Local organization of a folder; the source layout above stays intact for Reset to source layout.
        local_name TEXT,
        moved INTEGER NOT NULL DEFAULT 0 CHECK (moved IN (0, 1)),
        local_parent_id TEXT REFERENCES folders(id) ON DELETE SET NULL,
        local_project_id TEXT REFERENCES projects(id) ON DELETE SET NULL,
        pinned INTEGER NOT NULL DEFAULT 0,
        archived INTEGER NOT NULL DEFAULT 0,
        trashed REAL,
        revision INTEGER NOT NULL DEFAULT 1
    );
    CREATE INDEX folders_parent ON folders(parent_id, position);

    CREATE TABLE conversations (
        id TEXT PRIMARY KEY,
        origin TEXT NOT NULL CHECK (origin IN {_in(CONNECTORS)}),
        title TEXT NOT NULL DEFAULT '',
        local_title TEXT,
        -- project_id is the logical project (By project); source_project is the source record of the original
        -- project (By source, Reset to source layout).
        project_id TEXT REFERENCES projects(id) ON DELETE SET NULL,
        source_project TEXT REFERENCES source_objects(id) ON DELETE SET NULL,
        created REAL,
        last_activity REAL,
        availability TEXT NOT NULL DEFAULT 'metadata'
            CHECK (availability IN ('readable', 'partial', 'metadata', 'unavailable', 'excluded')),
        retention TEXT NOT NULL DEFAULT 'index' CHECK (retention IN ('index', 'snapshot', 'mirror')),
        pinned INTEGER NOT NULL DEFAULT 0,
        archived INTEGER NOT NULL DEFAULT 0,
        source_archived INTEGER NOT NULL DEFAULT 0,
        trashed REAL,
        details TEXT NOT NULL DEFAULT '{{}}',
        revision INTEGER NOT NULL DEFAULT 1
    );
    CREATE INDEX conversations_project ON conversations(project_id, last_activity);

    -- Placement is independent of lineage. 'source' mirrors the original layout, 'local' is the owner's
    -- override; Reset to source layout deletes the local row.
    CREATE TABLE placements (
        conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
        view TEXT NOT NULL CHECK (view IN ('source', 'local')),
        folder_id TEXT REFERENCES folders(id) ON DELETE SET NULL,
        position INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (conversation_id, view)
    );
    CREATE INDEX placements_folder ON placements(folder_id, view, position);

    -- Source key = connector + persistent profile namespace + kind + native ID (+ parent scope for agent IDs).
    -- Kept apart from executable session references; a title, offset or path is never an identity.
    CREATE TABLE source_objects (
        id TEXT PRIMARY KEY,
        connection_id TEXT NOT NULL REFERENCES connections(id) ON DELETE CASCADE,
        connector TEXT NOT NULL,
        profile_ns TEXT NOT NULL,
        kind TEXT NOT NULL,
        scope TEXT NOT NULL DEFAULT '',
        native_id TEXT NOT NULL,
        local_kind TEXT NOT NULL,
        local_id TEXT NOT NULL,
        state TEXT NOT NULL DEFAULT 'present' CHECK (state IN ('present', 'missing', 'partial', 'metadata')),
        source_revision TEXT,
        location TEXT,
        seen REAL NOT NULL,
        UNIQUE (connector, profile_ns, kind, scope, native_id)
    );
    CREATE INDEX source_objects_local ON source_objects(local_kind, local_id);

    -- Hiding an item records a suppression so the next refresh will not resurrect it.
    CREATE TABLE suppressions (
        connector TEXT NOT NULL,
        profile_ns TEXT NOT NULL,
        kind TEXT NOT NULL,
        scope TEXT NOT NULL DEFAULT '',
        native_id TEXT NOT NULL,
        created REAL NOT NULL,
        PRIMARY KEY (connector, profile_ns, kind, scope, native_id)
    );

    CREATE TABLE relations (
        id TEXT PRIMARY KEY,
        source_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
        target_id TEXT REFERENCES conversations(id) ON DELETE SET NULL,
        kind TEXT NOT NULL CHECK (kind IN {_in(RELATIONS)}),
        origin TEXT NOT NULL CHECK (origin IN ('source', 'owner', 'suggested')),
        status TEXT NOT NULL DEFAULT 'resolved' CHECK (status IN ('resolved', 'unresolved', 'rejected')),
        anchor_message TEXT,
        evidence TEXT NOT NULL DEFAULT '{{}}',
        created REAL NOT NULL,
        UNIQUE (source_id, target_id, kind, origin)
    );
    CREATE INDEX relations_target ON relations(target_id, kind);

    CREATE TABLE messages (
        id TEXT PRIMARY KEY,
        conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
        seq INTEGER NOT NULL,
        native_id TEXT,
        parent_id TEXT,
        author TEXT,
        role TEXT,
        kind TEXT NOT NULL DEFAULT 'message',
        t REAL,
        t_precision TEXT,
        text TEXT NOT NULL DEFAULT '',
        state TEXT NOT NULL DEFAULT 'final' CHECK (state IN ('final', 'draft', 'interrupted', 'unknown')),
        superseded_by TEXT,
        digest TEXT NOT NULL,
        usage TEXT,
        revision INTEGER NOT NULL DEFAULT 1,
        UNIQUE (conversation_id, seq)
    );

    -- Bytes live in content-addressed files; a row is published only after the file is complete and verified.
    CREATE TABLE blobs (
        digest TEXT PRIMARY KEY,
        size INTEGER NOT NULL,
        refs INTEGER NOT NULL DEFAULT 0,
        state TEXT NOT NULL DEFAULT 'staged' CHECK (state IN ('staged', 'published'))
    );

    CREATE TABLE attachments (
        id TEXT PRIMARY KEY,
        conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
        message_id TEXT REFERENCES messages(id) ON DELETE SET NULL,
        name TEXT NOT NULL,
        media TEXT,
        size INTEGER,
        source TEXT,
        digest TEXT,
        status TEXT NOT NULL CHECK (status IN ('embedded', 'local', 'missing', 'remote', 'excluded')),
        blob TEXT REFERENCES blobs(digest)
    );

    CREATE TABLE cursors (
        connection_id TEXT NOT NULL REFERENCES connections(id) ON DELETE CASCADE,
        unit TEXT NOT NULL,
        state TEXT NOT NULL,
        updated REAL NOT NULL,
        PRIMARY KEY (connection_id, unit)
    );

    CREATE TABLE jobs (
        id TEXT PRIMARY KEY,
        kind TEXT NOT NULL,
        state TEXT NOT NULL CHECK (state IN {_in(JOB_STATES)}),
        resumable INTEGER NOT NULL DEFAULT 0 CHECK (resumable IN (0, 1)),
        payload TEXT NOT NULL DEFAULT '{{}}',
        progress TEXT NOT NULL DEFAULT '{{}}',
        error TEXT,
        created REAL NOT NULL,
        updated REAL NOT NULL
    );
    CREATE INDEX jobs_state ON jobs(state, updated);

    -- Idempotency and delivery receipts. The writer stores the result of a keyed write here in the same
    -- transaction, so a retried request returns the first answer instead of writing twice.
    CREATE TABLE receipts (
        key TEXT PRIMARY KEY,
        purpose TEXT NOT NULL,
        result TEXT NOT NULL,
        created REAL NOT NULL
    );

    -- Retained copies keep every earlier version (§3 mirror, §6 conflict policy, §10 merge): the messages of
    -- a replaced revision move here, so the current copy stays in `messages`.
    CREATE TABLE copy_revisions (
        conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
        revision INTEGER NOT NULL,
        digest TEXT NOT NULL,
        origin TEXT NOT NULL,
        created REAL NOT NULL,
        PRIMARY KEY (conversation_id, revision)
    );
    CREATE TABLE message_history (
        conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
        revision INTEGER NOT NULL,
        seq INTEGER NOT NULL,
        native_id TEXT,
        parent_id TEXT,
        author TEXT,
        role TEXT,
        kind TEXT NOT NULL,
        t REAL,
        t_precision TEXT,
        text TEXT NOT NULL,
        state TEXT NOT NULL,
        superseded_by TEXT,
        digest TEXT NOT NULL,
        usage TEXT,
        PRIMARY KEY (conversation_id, revision, seq)
    );

    -- Restores (§10): what each restore created, so a repeat adds nothing and rollback touches only
    -- objects nobody changed since.
    CREATE TABLE restores (
        id TEXT PRIMARY KEY,
        archive TEXT NOT NULL,
        digest TEXT NOT NULL,
        connection_id TEXT REFERENCES connections(id) ON DELETE SET NULL,
        created TEXT NOT NULL,
        state TEXT NOT NULL DEFAULT 'restored' CHECK (state IN ('restored', 'rolled_back')),
        at REAL NOT NULL,
        UNIQUE (archive, digest)
    );

    -- Open in another client (§8.3): one row per attempt; `steps` keeps every state change with its time.
    CREATE TABLE launches (
        id TEXT PRIMARY KEY,
        destination TEXT NOT NULL,
        result TEXT NOT NULL CHECK (result IN ('original', 'branch', 'context')),
        conversations TEXT NOT NULL,
        packet TEXT,
        packet_file TEXT,
        native_id TEXT,
        state TEXT NOT NULL CHECK (state IN ('prepared', 'approved', 'sent', 'conversation_verified',
                                             'open_requested', 'open_verified', 'cancelled', 'failed', 'unknown')),
        steps TEXT NOT NULL DEFAULT '[]',
        created REAL NOT NULL,
        updated REAL NOT NULL
    );
    CREATE INDEX launches_packet ON launches(packet, destination);

    -- Search fragments (§13): original text and its character range, plus a normalized search key. Full-text
    -- tables over `norm` are created by library_search when the SQLite build has FTS5; without it the same
    -- rows serve the plain Unicode scan.
    CREATE TABLE fragments (
        id INTEGER PRIMARY KEY,
        conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
        message TEXT,
        seq INTEGER,
        part INTEGER NOT NULL DEFAULT 0,
        kind TEXT NOT NULL,
        role TEXT,
        author TEXT,
        t REAL,
        start INTEGER NOT NULL,
        end INTEGER NOT NULL,
        text TEXT NOT NULL,
        norm TEXT NOT NULL,
        digest TEXT NOT NULL
    );
    CREATE INDEX fragments_conversation ON fragments(conversation_id, seq, part);
    CREATE INDEX fragments_digest ON fragments(digest);

    -- What is indexed for each conversation, at which source revision; a mismatch hides stale hits at once.
    CREATE TABLE index_state (
        conversation_id TEXT PRIMARY KEY REFERENCES conversations(id) ON DELETE CASCADE,
        revision TEXT,
        digest TEXT NOT NULL,
        fragments INTEGER NOT NULL,
        updated REAL NOT NULL
    );

    -- Semantic representations. A space is one model, tokenizer, segmentation, dimension and normalization;
    -- vectors of different spaces are never compared, and only a published space answers queries.
    CREATE TABLE vector_spaces (
        space TEXT PRIMARY KEY,
        config TEXT NOT NULL,
        state TEXT NOT NULL DEFAULT 'building' CHECK (state IN ('building', 'published', 'retired')),
        created REAL NOT NULL,
        updated REAL NOT NULL
    );
    CREATE TABLE vectors (
        fragment_id INTEGER NOT NULL REFERENCES fragments(id) ON DELETE CASCADE,
        space TEXT NOT NULL REFERENCES vector_spaces(space) ON DELETE CASCADE,
        digest TEXT NOT NULL,
        vector BLOB NOT NULL,
        PRIMARY KEY (fragment_id, space)
    );

    -- Knowledge graph (§14). A node may stand for a catalogue object (`ref` is its local ID) or for a verified
    -- external identifier inside the owner-approved scope (a commit hash, a file path in a project root).
    CREATE TABLE nodes (
        id TEXT PRIMARY KEY,
        kind TEXT NOT NULL CHECK (kind IN {_in(NODE_KINDS)}),
        ref TEXT,
        scope TEXT,
        title TEXT NOT NULL,
        state TEXT,
        origin TEXT NOT NULL DEFAULT 'system' CHECK (origin IN ('system', 'owner', 'suggested')),
        details TEXT NOT NULL DEFAULT '{{}}',
        revision INTEGER NOT NULL DEFAULT 1,
        created REAL NOT NULL,
        updated REAL NOT NULL,
        UNIQUE (kind, ref)
    );
    CREATE INDEX nodes_scope ON nodes(scope, kind);

    CREATE TABLE edges (
        id TEXT PRIMARY KEY,
        source TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
        target TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE,
        type TEXT NOT NULL CHECK (type IN {_in(EDGE_TYPES)}),
        scope TEXT,
        origin TEXT NOT NULL CHECK (origin IN ('system', 'owner', 'suggested')),
        status TEXT NOT NULL DEFAULT 'active'
            CHECK (status IN ('active', 'pending', 'rejected', 'deferred', 'withdrawn')),
        anchor TEXT,
        author TEXT,
        rationale TEXT,
        basis TEXT,
        revision INTEGER NOT NULL DEFAULT 1,
        created REAL NOT NULL,
        valid_from REAL,
        valid_to REAL
    );
    CREATE INDEX edges_source ON edges(source, type, status);
    CREATE INDEX edges_target ON edges(target, type, status);
    CREATE UNIQUE INDEX edges_system ON edges(source, target, type) WHERE origin = 'system';

    -- A passage that supports, dissents from or gives context to an edge or a node.
    CREATE TABLE evidence (
        id TEXT PRIMARY KEY,
        edge_id TEXT REFERENCES edges(id) ON DELETE CASCADE,
        node_id TEXT REFERENCES nodes(id) ON DELETE CASCADE,
        conversation_id TEXT REFERENCES conversations(id) ON DELETE SET NULL,
        message TEXT,
        start INTEGER,
        end INTEGER,
        quote TEXT,
        stance TEXT NOT NULL DEFAULT 'supports' CHECK (stance IN ('supports', 'dissents', 'context')),
        source_revision TEXT,
        created REAL NOT NULL
    );
    CREATE INDEX evidence_edge ON evidence(edge_id);
    CREATE INDEX evidence_node ON evidence(node_id);

    -- Previous versions of owner-changed nodes and edges, with actor and reason (decision history, edits).
    CREATE TABLE graph_history (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        object TEXT NOT NULL,
        kind TEXT NOT NULL CHECK (kind IN ('node', 'edge')),
        revision INTEGER NOT NULL,
        snapshot TEXT NOT NULL,
        actor TEXT,
        reason TEXT,
        created REAL NOT NULL
    );
    CREATE INDEX graph_history_object ON graph_history(object, revision);

    -- Context selections (§14.1): unsent until approved; the approval binds the exact content.
    CREATE TABLE selections (
        id TEXT PRIMARY KEY,
        project_id TEXT REFERENCES projects(id) ON DELETE SET NULL,
        task TEXT NOT NULL,
        recipients TEXT NOT NULL DEFAULT '[]',
        sources TEXT NOT NULL DEFAULT '[]',
        budget TEXT NOT NULL DEFAULT '{{}}',
        items TEXT NOT NULL DEFAULT '[]',
        state TEXT NOT NULL DEFAULT 'draft' CHECK (state IN ('draft', 'approved', 'blocked', 'disclosed')),
        approval TEXT,
        created REAL NOT NULL,
        updated REAL NOT NULL,
        revision INTEGER NOT NULL DEFAULT 1
    );
    CREATE TABLE disclosures (
        id TEXT PRIMARY KEY,
        selection_id TEXT REFERENCES selections(id) ON DELETE SET NULL,
        recipients TEXT NOT NULL,
        digest TEXT NOT NULL,
        items TEXT NOT NULL,
        created REAL NOT NULL
    );

    -- Owner choices of project identity: they win over every automatic rule (§5).
    CREATE TABLE project_mappings (
        connector TEXT NOT NULL,
        profile_ns TEXT NOT NULL,
        native_id TEXT NOT NULL,
        project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        created REAL NOT NULL,
        PRIMARY KEY (connector, profile_ns, native_id)
    );

    -- Weak or unconfirmed matches (same folder without verified identity, same repository, worktrees).
    CREATE TABLE project_suggestions (
        id TEXT PRIMARY KEY,
        project_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        candidate_id TEXT NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
        reason TEXT NOT NULL,
        evidence TEXT NOT NULL DEFAULT '{{}}',
        status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'accepted', 'rejected')),
        created REAL NOT NULL,
        UNIQUE (project_id, candidate_id, reason)
    );

    CREATE INDEX folders_local_parent ON folders(local_parent_id);
    CREATE INDEX conversations_source_project ON conversations(source_project);
    CREATE INDEX project_mappings_project ON project_mappings(project_id);

    -- The By project layout: a folder's local place, and each conversation's folder in it. A conversation
    -- the owner did not move stays in its source folder while that folder belongs to the same project.
    CREATE VIEW local_folders AS
        SELECT id, origin, position, pinned, archived, trashed,
               CASE WHEN moved THEN local_project_id ELSE project_id END AS project,
               CASE WHEN moved THEN local_parent_id ELSE parent_id END AS parent,
               coalesce(local_name, name) AS name, name AS source_name
        FROM folders;

    CREATE VIEW local_chats AS
        SELECT c.id, c.project_id AS project,
               CASE WHEN l.conversation_id IS NOT NULL THEN l.folder_id
                    WHEN lf.project IS c.project_id THEN s.folder_id END AS folder,
               coalesce(l.position, s.position, 0) AS position,
               l.conversation_id IS NOT NULL AS placed
        FROM conversations c
        LEFT JOIN placements l ON l.conversation_id = c.id AND l.view = 'local'
        LEFT JOIN placements s ON s.conversation_id = c.id AND s.view = 'source'
        LEFT JOIN local_folders lf ON lf.id = s.folder_id;

    -- One structural parent per conversation for display; other relations stay navigable references.
    -- By project prefers a confirmed owner link; By source uses recorded source evidence only.
    CREATE VIEW structural_local AS
        SELECT r.source_id AS chat, r.target_id AS parent, r.kind, r.origin FROM relations r
        WHERE r.id = (SELECT r2.id FROM relations r2 WHERE r2.source_id = r.source_id AND r2.status = 'resolved'
                      AND r2.target_id IS NOT NULL AND r2.origin IN ('owner', 'source')
                      AND r2.kind IN ('agent_of', 'fork_of', 'continued_from', 'derived_from')
                      ORDER BY r2.origin = 'owner' DESC,
                               CASE r2.kind WHEN 'agent_of' THEN 0 WHEN 'fork_of' THEN 1
                                            WHEN 'continued_from' THEN 2 ELSE 3 END, r2.created, r2.id
                      LIMIT 1);

    CREATE VIEW structural_source AS
        SELECT r.source_id AS chat, r.target_id AS parent, r.kind, r.origin FROM relations r
        WHERE r.id = (SELECT r2.id FROM relations r2 WHERE r2.source_id = r.source_id AND r2.status = 'resolved'
                      AND r2.target_id IS NOT NULL AND r2.origin = 'source'
                      AND r2.kind IN ('agent_of', 'fork_of', 'continued_from', 'derived_from')
                      ORDER BY CASE r2.kind WHEN 'agent_of' THEN 0 WHEN 'fork_of' THEN 1
                                            WHEN 'continued_from' THEN 2 ELSE 3 END, r2.created, r2.id
                      LIMIT 1);

    -- Undo of local organization: the rows an action changed, as they were before it.
    CREATE TABLE undo_log (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        label TEXT NOT NULL,
        rows TEXT NOT NULL,
        created REAL NOT NULL,
        state TEXT NOT NULL DEFAULT 'done' CHECK (state IN ('done', 'undone'))
    );
    """,
    # 2: compact search data. A passage is a range of its stored message; only a passage without a stored
    # message (a source indexed in place, a title) keeps its own text. The full-text tables become
    # contentless and are rebuilt by library_search; fragments and vectors are derived and are rebuilt too.
    """
    DROP TRIGGER IF EXISTS fragments_words_ai;
    DROP TRIGGER IF EXISTS fragments_words_ad;
    DROP TRIGGER IF EXISTS fragments_grams_ai;
    DROP TRIGGER IF EXISTS fragments_grams_ad;
    DROP TABLE IF EXISTS fragments_words;
    DROP TABLE IF EXISTS fragments_grams;
    DELETE FROM vectors;
    UPDATE vector_spaces SET state = 'building' WHERE state = 'published';
    DROP TABLE fragments;
    CREATE TABLE fragments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        conversation_id TEXT NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
        message TEXT,
        seq INTEGER,
        part INTEGER NOT NULL DEFAULT 0,
        kind TEXT NOT NULL,
        role TEXT,
        author TEXT,
        t REAL,
        start INTEGER NOT NULL,
        end INTEGER NOT NULL,
        body TEXT,
        digest BLOB NOT NULL
    );
    CREATE INDEX fragments_conversation ON fragments(conversation_id, seq, part);
    CREATE INDEX fragments_digest ON fragments(digest);
    DELETE FROM index_state;
    DELETE FROM meta WHERE key IN ('search', 'search_orphans');
    """,
)

SCHEMA_VERSION = len(MIGRATIONS)


class Incompatible(RuntimeError):
    """The catalogue was written by a newer schema; refuse rather than guess."""


def version(conn: sqlite3.Connection) -> int:
    return conn.execute("PRAGMA user_version").fetchone()[0]


def _populated(conn: sqlite3.Connection) -> bool:
    return bool(conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' LIMIT 1").fetchone())


def recovery_copy(conn: sqlite3.Connection, folder: Path, current: int) -> Path:
    """Consistent copy of a populated catalogue before it is changed. The name is new, never reused."""
    stamp = time.strftime("%Y%m%d-%H%M%S", time.gmtime())
    target = folder / f"catalog-v{current}-{stamp}-{secrets.token_hex(4)}.sqlite"
    if target.exists():  # random suffix makes this practically impossible; never overwrite a recovery copy
        raise FileExistsError(target)
    copy = sqlite3.connect(target)
    try:
        conn.backup(copy)
        if copy.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
            raise RuntimeError("recovery copy failed its integrity check")
    finally:
        copy.close()
    return target


def migrate(conn: sqlite3.Connection, recovery: Path) -> Path | None:
    """Bring the catalogue to SCHEMA_VERSION. A populated database is copied to `recovery` first.

    Each migration runs in one transaction, so a failure leaves the previous version readable.
    """
    current = version(conn)
    if current > SCHEMA_VERSION:
        raise Incompatible(f"library schema {current} is newer than supported {SCHEMA_VERSION}")
    if current == SCHEMA_VERSION:
        return None
    copy = recovery_copy(conn, recovery, current) if _populated(conn) else None
    for number in range(current, SCHEMA_VERSION):
        conn.execute("BEGIN IMMEDIATE")
        try:
            # executescript would commit implicitly; run the statements one by one inside our transaction.
            for statement in _statements(MIGRATIONS[number]):
                conn.execute(statement)
            conn.execute(f"PRAGMA user_version = {number + 1}")
            conn.execute("COMMIT")
        except BaseException:
            conn.execute("ROLLBACK")
            raise
    return copy


def _statements(script: str):
    """Split at semicolons that end a complete statement (not inside quotes); whole-line comments are dropped."""
    text = "".join(line for line in script.splitlines(keepends=True) if not line.strip().startswith("--"))
    buffer = ""
    for piece in text.split(";"):
        buffer += piece + ";"
        if sqlite3.complete_statement(buffer):
            if buffer.strip(" \t\r\n;"):
                yield buffer.strip()
            buffer = ""
    if buffer.strip(" \t\r\n;"):
        raise ValueError("incomplete statement in migration")


def reconcile(conn: sqlite3.Connection) -> dict:
    """After an unclean stop: running jobs resume if they declared it safe, otherwise their outcome is unknown.

    Nothing is replayed from here; a paid or irreversible step is never repeated from a queued entry.
    """
    now = time.time()
    conn.execute("BEGIN IMMEDIATE")
    try:
        resumed = conn.execute("UPDATE jobs SET state = 'queued', updated = ? WHERE state = 'running' AND resumable = 1",
                               (now,)).rowcount
        unknown = conn.execute("UPDATE jobs SET state = 'unknown', updated = ? WHERE state = 'running'",
                               (now,)).rowcount
        staged = conn.execute("DELETE FROM blobs WHERE state = 'staged' AND refs = 0").rowcount
        # A first request that was being sent when the process stopped may or may not have reached the model:
        # it is reconciled by the owner, never sent again.
        uncertain = conn.execute("UPDATE launches SET state = 'unknown', updated = ? WHERE state IN ('approved', "
                                 "'sent')", (now,)).rowcount
        conn.execute("COMMIT")
    except BaseException:
        conn.execute("ROLLBACK")
        raise
    return {"resumed": resumed, "unknown": unknown, "staged_removed": staged, "launches_uncertain": uncertain}
