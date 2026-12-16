"""Knowledge graph and project memory (docs/CHAT_EXCHANGE.md §14).

Three origins never mix: system-confirmed edges come from the catalogue (containment, lineage, recorded
facts); owner-confirmed edges and nodes are created or corrected by the owner, with every previous version
kept; suggested edges carry supporting passages and the producing model version, wait in a review queue and
never take part in context selection until accepted. A rejected suggestion stays rejected while its evidence
is unchanged. Decision state (proposed, accepted, rejected, disputed, superseded, withdrawn) is kept apart
from link origin, and a recorded approval is history: it authorizes nothing live.

Traversals are iterative with visited sets and explicit depth, node and edge limits; knowledge relations
may contain cycles, folder containment may not.
"""
from __future__ import annotations

from collections import deque
import hashlib
import json
import time

from .library_schema import EDGE_TYPES, NODE_KINDS
from .library_store import Library, Priority, new_id

ORIGINS = ("system", "owner", "suggested")
DECISION_STATES = ("proposed", "accepted", "rejected", "disputed", "superseded", "withdrawn")
VERIFICATION_STATES = ("passed", "failed", "unknown")
REVIEW = ("accept", "edit", "reject", "defer")
KEY = "graph"


def _now() -> float:
    return time.time()


def _node(conn, node_id: str) -> tuple:
    row = conn.execute("SELECT id, kind, ref, scope, title, state, origin, details, revision FROM nodes WHERE id = ?",
                       (node_id,)).fetchone()
    if not row:
        raise KeyError("unknown node")
    return row


def _history(conn, kind: str, object_id: str, actor: str | None, reason: str | None) -> None:
    table = "nodes" if kind == "node" else "edges"
    cursor = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (object_id,))
    row = cursor.fetchone()
    snapshot = dict(zip([d[0] for d in cursor.description], row))
    conn.execute("INSERT INTO graph_history(object, kind, revision, snapshot, actor, reason, created) "
                 "VALUES (?, ?, ?, ?, ?, ?, ?)", (object_id, kind, snapshot["revision"], json.dumps(snapshot),
                                                  actor, reason, _now()))


def _upsert_system_node(conn, kind, ref, scope, title, details=None) -> str:
    row = conn.execute("SELECT id, title, scope FROM nodes WHERE kind = ? AND ref = ?", (kind, ref)).fetchone()
    if row:
        if (row[1], row[2]) != (title, scope):
            conn.execute("UPDATE nodes SET title = ?, scope = ?, updated = ?, revision = revision + 1 WHERE id = ?",
                         (title, scope, _now(), row[0]))
        return row[0]
    node = new_id()
    conn.execute("INSERT INTO nodes(id, kind, ref, scope, title, origin, details, created, updated) "
                 "VALUES (?, ?, ?, ?, ?, 'system', ?, ?, ?)", (node, kind, ref, scope, title,
                                                              json.dumps(details or {}), _now(), _now()))
    return node


def _system_edge(conn, source, target, kind, scope, anchor=None) -> None:
    conn.execute("INSERT INTO edges(id, source, target, type, scope, origin, anchor, author, created, valid_from) "
                 "VALUES (?, ?, ?, ?, ?, 'system', ?, 'catalogue', ?, ?) ON CONFLICT DO NOTHING",
                 (new_id(), source, target, kind, scope, anchor, _now(), _now()))


def sync_catalogue(lib: Library) -> dict:
    """Mirror catalogue facts as system-confirmed nodes and edges: projects, folders, conversations, models,
    containment and resolved lineage. Facts that no longer hold are closed (valid_to), never rewritten."""
    def op(conn):
        seen_edges = set()
        projects = {r[0]: _upsert_system_node(conn, "project", r[0], r[0], r[1]) for r in conn.execute(
            "SELECT id, coalesce(local_name, name) FROM projects").fetchall()}
        folders = {}
        for fid, project, name in conn.execute("SELECT id, project, name FROM local_folders WHERE trashed IS NULL"
                                               ).fetchall():
            folders[fid] = _upsert_system_node(conn, "folder", fid, project, name)
        for fid, project, parent in conn.execute("SELECT id, project, parent FROM local_folders WHERE trashed IS NULL"
                                                 ).fetchall():
            container = folders.get(parent) if parent else projects.get(project)
            if container:
                _system_edge(conn, container, folders[fid], "contains", project)
                seen_edges.add((container, folders[fid], "contains"))
        chats = {}
        for cid, project, title, details, folder in conn.execute(
                "SELECT c.id, c.project_id, coalesce(c.local_title, c.title), c.details, lc.folder FROM conversations c "
                "JOIN local_chats lc ON lc.id = c.id WHERE c.trashed IS NULL").fetchall():
            node = _upsert_system_node(conn, "conversation", cid, project, title)
            chats[cid] = node
            container = folders.get(folder) if folder else projects.get(project)
            if container:
                _system_edge(conn, container, node, "contains", project)
                seen_edges.add((container, node, "contains"))
            model = json.loads(details or "{}").get("model")
            if model:
                model_node = _upsert_system_node(conn, "model", f"model:{model}", None, model)
                _system_edge(conn, node, model_node, "related_to", project)
                seen_edges.add((node, model_node, "related_to"))
        for source, target, kind, anchor in conn.execute(
                "SELECT source_id, target_id, kind, anchor_message FROM relations WHERE status = 'resolved' AND "
                "target_id IS NOT NULL AND origin IN ('source', 'owner')").fetchall():
            if source in chats and target in chats:
                scope = conn.execute("SELECT project_id FROM conversations WHERE id = ?", (source,)).fetchone()[0]
                _system_edge(conn, chats[source], chats[target], kind, scope, anchor)
                seen_edges.add((chats[source], chats[target], kind))
        closed = 0
        for eid, source, target, kind in conn.execute("SELECT id, source, target, type FROM edges WHERE origin = "
                                                      "'system' AND valid_to IS NULL").fetchall():
            if (source, target, kind) not in seen_edges:
                conn.execute("UPDATE edges SET valid_to = ?, status = 'withdrawn' WHERE id = ?", (_now(), eid))
                closed += 1
        # A fact that holds again is reopened rather than duplicated.
        for source, target, kind in seen_edges:
            conn.execute("UPDATE edges SET valid_to = NULL, status = 'active' WHERE origin = 'system' AND source = ? "
                         "AND target = ? AND type = ? AND valid_to IS NOT NULL", (source, target, kind))
        return {"nodes": len(projects) + len(folders) + len(chats), "closed": closed}
    return lib.write(op, priority=Priority.BACKGROUND, key=KEY)


def node_for(lib: Library, kind: str, ref: str) -> str | None:
    with lib.read() as conn:
        row = conn.execute("SELECT id FROM nodes WHERE kind = ? AND ref = ?", (kind, ref)).fetchone()
    return row[0] if row else None


# -- owner changes ------------------------------------------------------------------------------------

def _evidence(conn, evidence: list[dict], *, edge=None, node=None) -> None:
    for item in evidence or []:
        conversation = item.get("conversation")
        revision = None
        if conversation:
            row = conn.execute("SELECT so.source_revision FROM source_objects so WHERE so.local_kind = 'conversation' "
                               "AND so.local_id = ? AND so.kind = 'chat'", (conversation,)).fetchone()
            revision = row[0] if row else "copy"
        stance = item.get("stance", "supports")
        if stance not in ("supports", "dissents", "context"):
            raise ValueError("unknown stance")
        rng = item.get("range") or [None, None]
        conn.execute("INSERT INTO evidence(id, edge_id, node_id, conversation_id, message, start, end, quote, stance, "
                     "source_revision, created) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                     (new_id(), edge, node, conversation, item.get("message"), rng[0], rng[1],
                      (item.get("quote") or "")[:4000], stance, revision, _now()))


def add_node(lib: Library, kind: str, title: str, *, scope: str | None = None, ref: str | None = None,
             state: str | None = None, details: dict | None = None, evidence: list[dict] = (),
             actor: str = "owner") -> str:
    """An owner-confirmed object such as a decision, task, file, commit, release or verification result.
    A verification result records its reported outcome; linking a test proves nothing by itself."""
    if kind not in NODE_KINDS:
        raise ValueError("unknown node kind")
    if kind == "decision" and (state or "proposed") not in DECISION_STATES:
        raise ValueError("unknown decision state")
    if kind == "verification" and (state or "unknown") not in VERIFICATION_STATES:
        raise ValueError("unknown verification result")
    default = {"decision": "proposed", "verification": "unknown"}.get(kind)

    def op(conn):
        node = new_id()
        conn.execute("INSERT INTO nodes(id, kind, ref, scope, title, state, origin, details, created, updated) "
                     "VALUES (?, ?, ?, ?, ?, ?, 'owner', ?, ?, ?)",
                     (node, kind, ref, scope, title.strip()[:500], state or default,
                      json.dumps({**(details or {}), "author": actor}), _now(), _now()))
        _evidence(conn, list(evidence), node=node)
        return node
    return lib.write(op, priority=Priority.HIGH, key=KEY)


def _contains_cycle(conn, source: str, target: str) -> bool:
    """Folder containment stays acyclic: refuse when `source` is already inside `target`."""
    seen, queue = set(), deque([target])
    while queue:
        current = queue.popleft()
        if current == source:
            return True
        if current in seen:
            continue
        seen.add(current)
        queue.extend(r[0] for r in conn.execute("SELECT target FROM edges WHERE source = ? AND type = 'contains' AND "
                                                "status = 'active'", (current,)))
    return False


def add_edge(lib: Library, source: str, target: str, kind: str, *, evidence: list[dict] = (), anchor: str | None = None,
             rationale: str | None = None, actor: str = "owner", scope: str | None = None) -> str:
    if kind not in EDGE_TYPES:
        raise ValueError("unknown relation type")

    def op(conn):
        _node(conn, source), _node(conn, target)
        if source == target:
            raise ValueError("an object cannot relate to itself")
        if kind == "contains" and _contains_cycle(conn, source, target):
            raise ValueError("containment cannot form a cycle")
        edge = new_id()
        conn.execute("INSERT INTO edges(id, source, target, type, scope, origin, status, anchor, author, rationale, "
                     "created, valid_from) VALUES (?, ?, ?, ?, ?, 'owner', 'active', ?, ?, ?, ?, ?)",
                     (edge, source, target, kind, scope, anchor, actor, rationale, _now(), _now()))
        _evidence(conn, list(evidence), edge=edge)
        return edge
    return lib.write(op, priority=Priority.HIGH, key=KEY)


def withdraw(lib: Library, edge_id: str, *, actor: str = "owner", reason: str | None = None) -> None:
    def op(conn):
        row = conn.execute("SELECT origin FROM edges WHERE id = ?", (edge_id,)).fetchone()
        if not row:
            raise KeyError("unknown edge")
        if row[0] == "system":
            raise PermissionError("a system-confirmed fact changes only with its source")
        _history(conn, "edge", edge_id, actor, reason)
        conn.execute("UPDATE edges SET status = 'withdrawn', valid_to = ?, revision = revision + 1 WHERE id = ?",
                     (_now(), edge_id))
    lib.write(op, priority=Priority.HIGH, key=KEY)


def set_state(lib: Library, node_id: str, state: str, *, reason: str | None = None, actor: str = "owner",
              superseded_by: str | None = None) -> None:
    """Decision or verification state with history. Superseding links the new decision to the old one."""
    def op(conn):
        node = _node(conn, node_id)
        allowed = DECISION_STATES if node[1] == "decision" else VERIFICATION_STATES if node[1] == "verification" \
            else None
        if allowed is None or state not in allowed:
            raise ValueError("this object has no such state")
        if state == "superseded" and not superseded_by:
            raise ValueError("name the decision that supersedes it")
        _history(conn, "node", node_id, actor, reason)
        conn.execute("UPDATE nodes SET state = ?, updated = ?, revision = revision + 1 WHERE id = ?",
                     (state, _now(), node_id))
        if superseded_by:
            _node(conn, superseded_by)
            conn.execute("INSERT INTO edges(id, source, target, type, scope, origin, author, rationale, created, "
                         "valid_from) VALUES (?, ?, ?, 'supersedes', ?, 'owner', ?, ?, ?, ?)",
                         (new_id(), superseded_by, node_id, node[3], actor, reason, _now(), _now()))
    lib.write(op, priority=Priority.HIGH, key=KEY)


# -- suggestions ---------------------------------------------------------------------------------------

def _basis(evidence: list[dict]) -> str:
    return hashlib.sha256(json.dumps(sorted((e.get("conversation"), e.get("message"), e.get("quote"))
                                            for e in evidence), default=str).encode()).hexdigest()


def suggest(lib: Library, source: str, target: str, kind: str, evidence: list[dict], *, model: str,
            rationale: str | None = None) -> str | None:
    """Queue an AI suggestion. Without supporting passages there is no suggestion; a suggestion rejected
    on the same evidence is not proposed again."""
    if kind not in EDGE_TYPES:
        raise ValueError("unknown relation type")
    if not evidence:
        raise ValueError("a suggestion needs supporting passages")
    basis = _basis(list(evidence))

    def op(conn):
        _node(conn, source), _node(conn, target)
        repeated = conn.execute("SELECT id FROM edges WHERE origin = 'suggested' AND source = ? AND target = ? AND "
                                "type = ? AND basis = ?", (source, target, kind, basis)).fetchone()
        if repeated:
            return None
        edge = new_id()
        conn.execute("INSERT INTO edges(id, source, target, type, origin, status, author, rationale, basis, created) "
                     "VALUES (?, ?, ?, ?, 'suggested', 'pending', ?, ?, ?, ?)",
                     (edge, source, target, kind, model, rationale, basis, _now()))
        _evidence(conn, list(evidence), edge=edge)
        return edge
    return lib.write(op, priority=Priority.NORMAL, key=KEY)


def review_queue(lib: Library, include_deferred: bool = False) -> list[dict]:
    states = ("pending", "deferred") if include_deferred else ("pending",)
    with lib.read() as conn:
        return [_edge_dict(conn, r) for r in conn.execute(
            "SELECT * FROM edges WHERE origin = 'suggested' AND status IN (%s) ORDER BY created" %
            ",".join("?" * len(states)), states).fetchall()]


def review(lib: Library, edge_id: str, action: str, *, changes: dict | None = None, actor: str = "owner",
           reason: str | None = None) -> str | None:
    """Accept (it becomes owner-confirmed), edit then accept, reject (kept, so it is not proposed again)
    or defer."""
    if action not in REVIEW:
        raise ValueError("unknown review action")

    def op(conn):
        row = conn.execute("SELECT origin, status, source, target, type FROM edges WHERE id = ?", (edge_id,)).fetchone()
        if not row or row[0] != "suggested" or row[1] not in ("pending", "deferred"):
            raise KeyError("no open suggestion")
        _history(conn, "edge", edge_id, actor, reason)
        if action == "reject":
            conn.execute("UPDATE edges SET status = 'rejected', revision = revision + 1 WHERE id = ?", (edge_id,))
            return None
        if action == "defer":
            conn.execute("UPDATE edges SET status = 'deferred', revision = revision + 1 WHERE id = ?", (edge_id,))
            return edge_id
        values = {"source": row[2], "target": row[3], "type": row[4], **(changes or {})}
        if values["type"] not in EDGE_TYPES:
            raise ValueError("unknown relation type")
        _node(conn, values["source"]), _node(conn, values["target"])
        # The accepted relation is a new owner edge with copied evidence; the suggestion stays as history.
        accepted = new_id()
        conn.execute("INSERT INTO edges(id, source, target, type, origin, status, author, rationale, created, valid_from) "
                     "VALUES (?, ?, ?, ?, 'owner', 'active', ?, ?, ?, ?)",
                     (accepted, values["source"], values["target"], values["type"], actor, reason, _now(), _now()))
        conn.execute("INSERT INTO evidence(id, edge_id, node_id, conversation_id, message, start, end, quote, stance, "
                     "source_revision, created) SELECT lower(hex(randomblob(16))), ?, NULL, conversation_id, message, "
                     "start, end, quote, stance, source_revision, ? FROM evidence WHERE edge_id = ?",
                     (accepted, _now(), edge_id))
        conn.execute("UPDATE edges SET status = 'withdrawn', valid_to = ?, revision = revision + 1 WHERE id = ?",
                     (_now(), edge_id))
        return accepted
    return lib.write(op, priority=Priority.HIGH, key=KEY)


# -- reading -------------------------------------------------------------------------------------------

def _edge_dict(conn, row) -> dict:
    names = ("id", "source", "target", "type", "scope", "origin", "status", "anchor", "author", "rationale", "basis",
             "revision", "created", "valid_from", "valid_to")
    edge = dict(zip(names, row))
    edge["evidence"] = [{"conversation": e[0], "message": e[1], "range": [e[2], e[3]], "quote": e[4], "stance": e[5],
                         "source_revision": e[6], "stale": _stale(conn, e[0], e[6])} for e in conn.execute(
        "SELECT conversation_id, message, start, end, quote, stance, source_revision FROM evidence WHERE edge_id = ?",
        (edge["id"],))]
    return edge


def _stale(conn, conversation: str | None, revision: str | None) -> bool:
    if not conversation:
        return False
    row = conn.execute("SELECT so.source_revision FROM source_objects so WHERE so.local_kind = 'conversation' AND "
                       "so.local_id = ? AND so.kind = 'chat'", (conversation,)).fetchone()
    return (row[0] if row else "copy") != revision


def _node_dict(row) -> dict:
    return {"id": row[0], "kind": row[1], "ref": row[2], "scope": row[3], "title": row[4], "state": row[5],
            "origin": row[6], "details": json.loads(row[7] or "{}"), "revision": row[8]}


def neighbourhood(lib: Library, node_id: str, *, depth: int = 1, max_nodes: int = 50, max_edges: int = 200,
                  types: list[str] | None = None, origins: list[str] = ("system", "owner"),
                  statuses: list[str] = ("active",), project: str | None = None) -> dict:
    """Expand from one object, breadth first, within limits. `more` tells whether anything was left out."""
    depth = max(0, min(int(depth), 6))
    with lib.read() as conn:
        start = _node(conn, node_id)
        nodes = {start[0]: _node_dict(start)}
        edges: dict[str, dict] = {}
        frontier, more = [start[0]], False
        where = ["e.origin IN (%s)" % ",".join("?" * len(origins)), "e.status IN (%s)" % ",".join("?" * len(statuses))]
        args = [*origins, *statuses]
        if types:
            where.append("e.type IN (%s)" % ",".join("?" * len(types)))
            args += types
        for _ in range(depth):
            following = []
            for current in frontier:
                for row in conn.execute(f"SELECT e.* FROM edges e WHERE (e.source = ? OR e.target = ?) AND "
                                        f"{' AND '.join(where)} ORDER BY e.created", (current, current, *args)):
                    other = row[2] if row[1] == current else row[1]
                    if row[0] in edges:
                        continue
                    other_row = _node(conn, other)
                    if project and other_row[3] not in (project, None):
                        continue
                    if other not in nodes and len(nodes) >= max_nodes or len(edges) >= max_edges:
                        more = True
                        continue
                    edges[row[0]] = _edge_dict(conn, row)
                    if other not in nodes:
                        nodes[other] = _node_dict(other_row)
                        following.append(other)
            frontier = following
            if not frontier:
                break
        else:
            more = more or any(conn.execute(f"SELECT 1 FROM edges e WHERE (e.source = ? OR e.target = ?) AND "
                                            f"{' AND '.join(where)} LIMIT 1", (f, f, *args)).fetchone()
                               for f in frontier)
        return {"nodes": list(nodes.values()), "edges": list(edges.values()), "more": more}


def explain_path(lib: Library, source: str, target: str, *, max_depth: int = 6,
                 origins: tuple = ("system", "owner")) -> list[dict] | None:
    """Shortest chain of active edges between two objects, in either direction, or None."""
    with lib.read() as conn:
        previous = {source: None}
        queue = deque([(source, 0)])
        while queue:
            current, level = queue.popleft()
            if current == target:
                break
            if level >= max_depth:
                continue
            for row in conn.execute("SELECT id, source, target FROM edges WHERE (source = ? OR target = ?) AND "
                                    "status = 'active' AND origin IN (%s)" % ",".join("?" * len(origins)),
                                    (current, current, *origins)):
                other = row[2] if row[1] == current else row[1]
                if other not in previous:
                    previous[other] = (current, row[0])
                    queue.append((other, level + 1))
        if target not in previous:
            return None
        chain, current = [], target
        while previous[current]:
            current, edge = previous[current]
            chain.append(_edge_dict(conn, conn.execute("SELECT * FROM edges WHERE id = ?", (edge,)).fetchone()))
        return list(reversed(chain))


def history(lib: Library, object_id: str) -> list[dict]:
    with lib.read() as conn:
        return [{"revision": r[0], "snapshot": json.loads(r[1]), "actor": r[2], "reason": r[3], "created": r[4]}
                for r in conn.execute("SELECT revision, snapshot, actor, reason, created FROM graph_history WHERE "
                                      "object = ? ORDER BY id", (object_id,))]


def _active(conn, node, kind, direction):
    column, other = ("target", "source") if direction == "in" else ("source", "target")
    return [(r[0], _node_dict(_node(conn, r[0])), r[1]) for r in conn.execute(
        f"SELECT {other}, id FROM edges WHERE {column} = ? AND type = ? AND status = 'active' AND origin IN "
        f"('system', 'owner') ORDER BY created", (node, kind))]


def decision_report(lib: Library, decision_id: str) -> dict:
    """The questions of §14 for one decision, each answer with its evidence and every gap named."""
    with lib.read() as conn:
        decision = _node(conn, decision_id)
        if decision[1] != "decision":
            raise ValueError("not a decision")
        report = {"decision": _node_dict(decision), "gaps": []}
        report["proposed_by"] = [n for _, n, _ in _active(conn, decision_id, "proposes", "in")]
        report["approved_by"] = [n for _, n, _ in _active(conn, decision_id, "approves", "in")]
        report["rejected_alternatives"] = [n for _, n, _ in _active(conn, decision_id, "rejects", "out")] + [
            n for _, n, _ in _active(conn, decision_id, "related_to", "out") if n["kind"] == "alternative"]
        report["discussed_in"] = [n for _, n, _ in _active(conn, decision_id, "discusses", "in")]
        implementations = [n for _, n, _ in _active(conn, decision_id, "implements", "in")]
        report["implemented_by"] = implementations
        artifacts, seen, queue = [], {decision_id}, deque(n["id"] for n in implementations)
        while queue:  # files, commits, releases and verifications reachable from the implementing work
            current = queue.popleft()
            if current in seen:
                continue
            seen.add(current)
            for kind, direction in (("changes", "out"), ("included_in", "out"), ("verifies", "in"),
                                    ("implements", "in")):
                for other, node, _ in _active(conn, current, kind, direction):
                    if node["kind"] in ("file", "commit", "release", "verification", "task", "run"):
                        artifacts.append({**node, "via": kind})
                        queue.append(other)
        report["evidence"] = artifacts
        report["verifications"] = [{"id": a["id"], "title": a["title"], "result": a["state"] or "unknown"}
                                   for a in artifacts if a["kind"] == "verification"]
        report["superseded_by"] = [n for _, n, _ in _active(conn, decision_id, "supersedes", "in")]
        report["depends_on_it"] = [n for _, n, _ in _active(conn, decision_id, "depends_on", "in")]
        report["contradicted_by"] = [n for _, n, _ in _active(conn, decision_id, "contradicts", "in")] + \
            [n for _, n, _ in _active(conn, decision_id, "contradicts", "out")]
        report["sources"] = [{"conversation": e[0], "message": e[1], "range": [e[2], e[3]], "quote": e[4],
                              "stance": e[5]} for e in conn.execute(
            "SELECT conversation_id, message, start, end, quote, stance FROM evidence WHERE node_id = ? OR edge_id IN "
            "(SELECT id FROM edges WHERE (source = ? OR target = ?) AND status = 'active')",
            (decision_id, decision_id, decision_id))]
        report["history"] = [{"revision": r[0], "state": json.loads(r[1]).get("state"), "actor": r[2], "reason": r[3],
                              "created": r[4]} for r in conn.execute(
            "SELECT revision, snapshot, actor, reason, created FROM graph_history WHERE object = ? ORDER BY id",
            (decision_id,))]
        for key, label in (("proposed_by", "who proposed it"), ("approved_by", "who approved it"),
                           ("implemented_by", "what implements it"), ("sources", "original messages"),
                           ("verifications", "verification results")):
            if not report[key]:
                report["gaps"].append(label)
        report["authorizes_live_action"] = False  # a recorded approval is history, never a live permission
        return report
