"""The local HTTP server: the page, a polling API and the owner's actions.

Security model (see AGENTS.md): listen on 127.0.0.1 only; accept only our own Host header (defeats DNS
rebinding); refuse POST from another Origin; require this run's key (access.py) — other users of the computer
can reach 127.0.0.1 too; the page gets a strict Content-Security-Policy. Routes are plain
tables below: GET handlers take the query, POST handlers take the JSON body; both return JSON-able data.
"""
from __future__ import annotations

import http.client
import json
import os
import re
import secrets
import shutil
import socket
import subprocess
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

from . import access, api_access, catalog, drafts, key_store, providers, safeio, team_inputs
from .attachments import read_attachment
from .chat import clean_agents, clean_members
from .clis import (AGENT_INFO, AGENTS_REV, DETECTED, STATE_LOCK, cancel_login, detect_all, login_input, login_view,
                   refresh_auth, set_path, start_login)
from .cli_updates import Updates
from .config import BUILTIN, CFG, MAX_CHAT, MODES, VERSION, WEB, save_settings
from .i18n import MARKS, system_language
from .languages import LANGUAGES, RTL, guide, pack
from .outputs import chat_tasks, create_issues, export_html, save_plan
from .registry import (GEMINI_PRESET, add_custom_agent, agent_defaults, agent_name, all_agent_ids, custom_spec,
                       remove_custom_agent)
from .repo import git_info, project_files
from .room import Room, project_id
from .team_service import Teams
from . import team_archive, team_management, team_memory, team_scheduler, workspace_merge, workspace_review, workspace_turns
from .workspaces import Workspaces
from .library_service import LibraryService
from . import team_actions, team_continuity, team_probe
from .runners import test_agent
from .usage import QUOTAS, calls_today, limit_of

JS = "text/javascript; charset=utf-8"
STATIC = {"/": ("index.html", "text/html; charset=utf-8"), "/i18n.js": ("i18n.js", JS), "/app.js": ("app.js", JS),
          "/teams.js": ("teams.js", JS), "/library.js": ("library.js", JS), "/updates.js": ("updates.js", JS), "/workspaces.js": ("workspaces.js", JS),
          "/team-controls.js": ("team-controls.js", JS), "/team-records.js": ("team-records.js", JS),
          "/team-insights.js": ("team-insights.js", JS),
          "/team-governance.js": ("team-governance.js", JS),
          "/features.js": ("features.js", JS), "/providers.js": ("providers.js", JS), "/guide.js": ("guide.js", JS), "/session.js": ("session.js", JS),
          "/app.css": ("app.css", "text/css; charset=utf-8"), "/icon.svg": ("icon.svg", "image/svg+xml")}
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}
CSP = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self'; script-src 'self'; connect-src 'self'; "
       "frame-ancestors 'none'; base-uri 'none'; object-src 'none'; form-action 'self'")
MAX_BODY = 48_000_000  # attachments arrive as base64 inside the JSON body

# A native file or folder dialog: tkinter in a child process, so a missing Tk or a crash never touches the server.
PICK_PATH = """import sys, tkinter, tkinter.filedialog as fd
root = tkinter.Tk(); root.withdraw(); root.attributes('-topmost', True)
print((fd.askopenfilename(title=sys.argv[1]) if sys.argv[2] == "file"
       else fd.askdirectory(title=sys.argv[1], mustexist=True)) or '')"""


def pick_folder(title: str, *, file=False) -> str:
    done = subprocess.run([sys.executable, "-I", "-X", "utf8", "-c", PICK_PATH, title,
                           "file" if file else "folder"], capture_output=True, text=True,
                          encoding="utf-8", timeout=900)
    if done.returncode:
        raise RuntimeError("folder dialog is not available (tkinter)")
    return done.stdout.strip()


def meta() -> dict:
    with STATE_LOCK:
        agents = json.loads(json.dumps({k: v for k, v in AGENT_INFO.items() if k in all_agent_ids()}))
    for who in agents:
        agents[who].update(name=agent_name(who), limit=limit_of(who), calls_today=calls_today(who))
    agents.update({k: providers.public_info(p) for k, p in providers.profiles().items()})
    policies = {}
    if providers.profiles():
        for path in CFG.get("projects", []):
            try:
                scope = api_access.scope(Path(path))
            except (OSError, ValueError):
                continue
            policies[project_id(path)] = {ident: api_access.lookup(p, scope) for ident, p in providers.profiles().items()
                                          if scope in p.get("access", {})}
    return {"languages": {k: LANGUAGES[k][0] for k in MARKS}, "rtl": sorted(RTL),
            "decisions": sorted({m["decision"] for m in MARKS.values()}),
            "api_access": policies, "key_store": key_store.backend(), "providers": catalog.choices(),
            "version": VERSION, "lang": system_language(),
            "platform": sys.platform, "demo": bool(CFG.get("demo")),
            "agents": agents, "order": all_agent_ids(), "scanning": not DETECTED.is_set(), "gemini": GEMINI_PRESET,
            "gh": bool(shutil.which("gh")),
            "defaults": {"first": CFG.get("first", "claude"), "max_run": CFG.get("max_run", 10),
                         "chat_dir": CFG.get("chat_dir", ".tablerond"), "mode": CFG.get("mode", "discuss"),
                         "members": clean_members(CFG.get("members")), "web": bool(CFG.get("web")),
                         "brief": bool(CFG.get("brief")), "work_mode": bool(CFG.get("work_mode")),
                         "agents": {a: agent_defaults(a) for a in all_agent_ids()}}}


def set_defaults(data: dict) -> None:
    if "agents" in data:
        agents = clean_agents(data["agents"], {a: agent_defaults(a) for a in all_agent_ids()})
        for who, values in agents.items():
            if who in BUILTIN:
                CFG[who].update(values)
            elif who in all_agent_ids() and not providers.profile(who):
                CFG.setdefault("custom_defaults", {})[who] = values
    if data.get("first") in all_agent_ids():
        CFG["first"] = data["first"]
    if data.get("max_run"):
        CFG["max_run"] = max(1, min(100, int(data["max_run"])))
    if data.get("mode") in MODES:
        CFG["mode"] = data["mode"]
    if "members" in data:
        CFG["members"] = clean_members(data["members"])
    for flag in ("web", "brief", "work_mode"):
        if flag in data:
            CFG[flag] = bool(data[flag])
    save_settings()


def set_limit(data: dict) -> None:
    who = str(data.get("agent", ""))
    if who not in all_agent_ids() or providers.profile(who):
        raise ValueError("unknown agent")
    CFG.setdefault("daily_limits", {})[who] = max(0, min(10000, int(data.get("limit") or 0)))
    save_settings()


def builtin(data: dict) -> str:
    who = str(data.get("agent", ""))
    if who not in BUILTIN:
        raise ValueError("unknown agent")
    return who


def export_chat(room: Room, q: dict) -> tuple[bytes, str, str]:
    """One chat as a downloadable file: (bytes, MIME type, file name). Shared by both clients."""
    chat = room.peek(q.get("chat", ""))
    fmt = q.get("fmt", "md")
    if fmt == "html":
        body, kind, name = export_html(chat).encode("utf-8"), "text/html; charset=utf-8", "chat.html"
    elif fmt == "work":
        body = chat.reviewed_patch(q.get("review", ""))
        kind, name = "application/octet-stream", "work.diff"
    elif fmt == "json":
        with chat.lock:
            exported = dict(chat.state, sessions={}, seen={}, web=False, queue=[])
            body = json.dumps(exported, ensure_ascii=False, indent=1, allow_nan=False).encode("utf-8")
        kind, name = "application/json", "chat.json"
    else:
        files = {"md": (chat.md_path, "text/markdown; charset=utf-8"),
                 "summary": (chat.dir / "summary.md", "text/markdown; charset=utf-8"),
                 "verdict": (chat.dir / "verdict.md", "text/markdown; charset=utf-8")}
        path, kind = files.get(fmt, files["md"])
        body, name = safeio.read_bytes(path, MAX_CHAT, root=chat.project), path.name
    return body, kind, f"{chat.dir.name}-{name}"


def chat_attachment(room: Room, q: dict) -> tuple[bytes, str]:
    """The original bytes of a file attached to a message, only if a message of that chat lists it."""
    chat = room.peek(q.get("chat", ""))
    rel = q.get("f", "")
    record = next((a for m in chat.state["messages"] for a in m.get("attachments") or []
                   if a.get("file") == rel), None)
    if not record:
        raise KeyError("bad file")
    path, data = read_attachment(chat.dir, chat.project, record)
    mime = IMAGE_TYPES[path.suffix.lower()] if record.get("kind") == "image" else "text/plain; charset=utf-8"
    return data, mime


def routes(room: Room, *, picker=None, updates=None, teams=None, copies=None, library=None) -> tuple[dict, dict]:
    """GET and POST handlers. A handler raising KeyError/ValueError answers 4xx with the message."""
    updates = updates or Updates(demo=bool(CFG.get("demo")))
    teams = teams or Teams(room, updates)
    copies = copies or Workspaces(teams)
    library = library or LibraryService(room)
    teams.library = library

    def defaults(data):
        if "work_mode" in data:
            copies.revoke()
        set_defaults(data)

    def background(fn, *args):
        threading.Thread(target=fn, args=args, daemon=True).start()

    def metadata(query):
        result = meta()
        try:
            for row in updates.status()["rows"]:
                if row["selected"] and row["agent"] in result["agents"]:
                    result["agents"][row["agent"]]["release"] = row
        except (ValueError, OSError, TypeError, RecursionError):
            pass  # An advisory cache must never prevent access to the page.
        return result

    def poll(q: dict) -> dict:
        with STATE_LOCK:
            ids = all_agent_ids()
            out = {"rev": room.rev, "agents_rev": AGENTS_REV[0], "quotas": {a: QUOTAS.get(a) for a in ids},
                   "scanning": not DETECTED.is_set(), "auth": {a: (AGENT_INFO.get(a) or {}).get("auth") for a in ids},
                   "logins": {a: login_view(a) for a in BUILTIN}}
        out["api_usage"] = providers.usage_view()
        out["cli_alerts"] = updates.take_alerts()
        if q.get("chat"):
            out["chat"] = room.peek(q["chat"]).view(int(q.get("since") or 0))
        return out

    def provider(data: dict) -> dict:
        warnings = []
        ident = providers.configure(data, warnings=warnings)
        with STATE_LOCK:
            AGENTS_REV[0] += 1
        room.touch()
        return {"id": ident, "warnings": warnings}

    def sharing(data: dict):
        providers.set_access(room.project(str(data.get("project", ""))), data)
        with STATE_LOCK:
            AGENTS_REV[0] += 1
        room.touch()

    def decision(data: dict):
        chat = room.peek(key(data))
        return chat.api_reviews.respond(chat, str(data.get("token", "")), data.get("action"))

    def rescan():
        providers.reload_profiles()
        background(detect_all, room.touch)

    def custom(data: dict) -> dict:
        if data.get("op") == "remove":
            remove_custom_agent(str(data.get("id", "")))
        elif data.get("op") == "stdin":
            spec = custom_spec(str(data.get("id", "")))
            if not spec:
                raise ValueError("unknown agent")
            spec.update(prompt="stdin", verified=False)
            save_settings()
        else:
            add_custom_agent(data)
        background(detect_all, room.touch)
        return {}

    def new_chat(data: dict) -> dict:
        topic = str(data.get("topic", "")).strip()
        if not topic:
            raise ValueError("empty topic")
        changes = data.get("changes") if isinstance(data.get("changes"), dict) else None
        chat = room.new_chat(str(data.get("project", "")), topic, lang=str(data.get("lang") or "en"),
                             first=str(data.get("first") or CFG.get("first", "claude")),
                             max_run=data.get("max_run"), agents=data.get("agents"), members=data.get("members"),
                             mode=str(data.get("mode") or "discuss"), web=bool(data.get("web")),
                             brief=bool(data.get("brief")), attachments=data.get("attachments"),
                             roles=data.get("roles"), budget=data.get("budget"), changes=changes,
                             api_consent=data.get("api_consent") or {})
        return {"chat": f"{data['project']}/{chat.dir.name}"}

    def say(data: dict) -> None:
        text = str(data.get("text", "")).strip()
        if not text and not data.get("attachments"):
            raise ValueError("empty message")
        room.say(key(data), text, data.get("attachments"))

    def pause(data: dict) -> None:
        chat = room.chats.get(key(data))
        if chat and not chat.stopped:
            chat.set_paused(True)

    def key(data: dict) -> str:
        return str(data.get("chat", ""))

    get = {
        "/api/meta": metadata,
        "/api/guide": lambda q: {"text": guide(q.get("lang", "en"))},
        "/api/locale": lambda q: pack(q.get("lang", "en")),
        "/api/drafts": lambda q: drafts.load(),
        "/api/tree": lambda q: room.tree(),
        "/api/poll": poll,
        "/api/search": lambda q: {"hits": room.search(q.get("q", ""), q.get("project") or None)},
        "/api/git": lambda q: git_info(room.project(q.get("project", ""))),
        "/api/files": lambda q: {"files": project_files(room.project(q.get("project", "")), q.get("q", ""))},
        "/api/tasks": lambda q: (lambda c: {"tasks": chat_tasks(c), "plan_exists": (c.project / "PLAN.md").exists(),
                                            "gh": meta()["gh"]})(room.peek(q.get("chat", ""))),
    }
    post = {
        "/api/drafts": drafts.save,
        "/api/projects/add": lambda d: {"project": room.add_project(str(d.get("path", "")))},
        "/api/projects/remove": lambda d: room.remove_project(str(d.get("id", ""))),
        "/api/agents/path": lambda d: set_path(d.get("agent"), d.get("path")),
        "/api/pick-cli": lambda d: {"path": (picker or pick_folder)(str(d.get("title") or "CLI"), file=True)},
        "/api/pick-folder": lambda d: {"path": (picker or pick_folder)(str(d.get("title") or "Tablerond"))},
        "/api/rescan": lambda d: rescan(),
        "/api/agents/api": provider,
        "/api/agents/access": sharing,
        "/api/chat/review-api": decision,
        "/api/chat/allow-api": lambda d: room.active(key(d)).allow_api(d.get("ids"), d.get("consent") or {}),
        "/api/auth/login": lambda d: {"login": start_login(builtin(d), room.touch)},
        "/api/auth/input": lambda d: login_input(builtin(d), str(d.get("text", ""))[:2000]),
        "/api/auth/cancel": lambda d: cancel_login(builtin(d)),
        "/api/auth/check": lambda d: refresh_auth(builtin(d), room.touch),
        "/api/agents/test": lambda d: test_agent(str(d.get("agent", "")), str(d.get("lang", "en"))),
        "/api/agents/custom": custom,
        "/api/agents/limit": set_limit,
        "/api/defaults": defaults,
        "/api/chats/new": new_chat,
        "/api/chat/say": say,
        "/api/chat/pause": pause,
        "/api/chat/resume": lambda d: room.active(key(d)).set_paused(False),
        "/api/chat/stop": lambda d: room.stop(key(d)),
        "/api/chat/ask": lambda d: room.active(key(d)).ask(str(d.get("agent", ""))),
        "/api/chat/redo": lambda d: room.active(key(d)).redo(int(d.get("id", -1))),
        "/api/chat/summary": lambda d: room.active(key(d)).summarize(str(d.get("agent") or "") or None),
        "/api/chat/verdict": lambda d: room.active(key(d)).judge(str(d.get("agent", "")), d.get("consent") or ""),
        "/api/chat/pin": lambda d: room.edit(key(d), lambda c: c.toggle_pin(int(d.get("id", -1)))),
        "/api/chat/fork": lambda d: {"chat": room.fork(key(d), int(d.get("id", -1)))},
        "/api/chat/rename": lambda d: room.rename(key(d), str(d.get("title", ""))),
        "/api/chat/delete": lambda d: room.delete(key(d), str(d.get("review") or "")),
        "/api/chat/work": lambda d: room.active(key(d)).start_work(str(d.get("agent", "")), str(d.get("note") or "")),
        "/api/chat/work/resolve": lambda d: room.resolve_work(key(d), str(d.get("action", "")), str(d.get("review") or "")),
        "/api/chat/plan": lambda d: {"path": save_plan(room.peek(key(d)), d.get("tasks"), bool(d.get("overwrite")))},
        "/api/chat/issues": lambda d: {"issues": create_issues(room.peek(key(d)), d.get("tasks"))},
        # a live chat applies it from the next reply; a saved one keeps it in its file
        "/api/chat/settings": lambda d: room.edit(key(d), lambda c: c.update(
            d.get("agents"), d.get("max_run"), d.get("mode"), d.get("web"), d.get("brief"),
            d.get("budget"), d.get("roles"))),
    }
    get["/api/cli/updates"] = lambda q: updates.status()
    post["/api/cli/check"] = updates.refresh
    post["/api/cli/preferences"] = updates.preferences
    get["/api/team/catalog"] = teams.catalog
    get["/api/team/inputs"] = lambda q: team_inputs.choices(room, q)
    get["/api/team/view"] = teams.view
    post["/api/team/batch-preview"] = lambda d: team_scheduler.preview(teams, d)
    post["/api/team/batch"] = lambda d: team_scheduler.start(teams, d)
    post["/api/team/heartbeat"] = lambda d: team_scheduler.heartbeat(teams, d)
    post["/api/team/amend-preview"] = lambda d: team_management.preview(teams, d)
    post["/api/team/amend"] = lambda d: team_management.apply(teams, d)
    post["/api/team/intent-preview"] = lambda d: team_actions.preview(teams, d)
    post["/api/team/intent"] = lambda d: team_actions.apply(teams, d)
    post["/api/team/probe-preview"] = lambda d: team_probe.preview(teams, d)
    post["/api/team/probe"] = lambda d: team_probe.dispatch(teams, d)
    post["/api/team/memory-preview"] = lambda d: team_memory.preview(teams, d)
    post["/api/team/memory"] = lambda d: team_memory.apply(teams, d)
    get["/api/team/archives"] = lambda q: team_archive.index(copies, q)
    post["/api/team/capture"] = lambda d: team_archive.capture(copies, d)
    post["/api/team/checkpoint"] = lambda d: team_archive.checkpoint(copies, d)
    post["/api/team/inspect"] = lambda d: team_archive.inspect(copies, d)
    post["/api/team/restore"] = lambda d: team_archive.restore(copies, d)
    post["/api/team/migrate"] = lambda d: team_continuity.migrate(copies, d)
    post["/api/team/archive-template"] = lambda d: team_continuity.template(copies, d)
    post["/api/team/purge-preview"] = lambda d: team_continuity.purge_preview(copies, d)
    post["/api/team/purge"] = lambda d: team_continuity.purge(copies, d)
    post["/api/team/rebind-preview"] = lambda d: team_archive.rebind_preview(copies, d)
    post["/api/team/rebind"] = lambda d: team_archive.rebind_create(copies, d)
    get["/api/workspace/view"] = copies.view
    post.update({"/api/workspace/index": copies.index, "/api/workspace/preflight": copies.preflight,
                 "/api/workspace/create": copies.create, "/api/workspace/execute": copies.execute,
                 "/api/workspace/inspect": copies.inspect_artifact, "/api/workspace/artifact-decision": copies.decide_artifact,
                 "/api/workspace/preview": lambda d: workspace_turns.preview(copies, d),
                 "/api/workspace/repeat-preview": lambda d: workspace_turns.repeat_preview(copies, d),
                 "/api/workspace/repeat": lambda d: workspace_turns.repeat(copies, d),
                 "/api/workspace/merge-preview": lambda d: workspace_merge.preview(copies, d),
                 "/api/workspace/merge": lambda d: workspace_merge.create(copies, d),
                 "/api/workspace/dispatch": lambda d: workspace_turns.dispatch(copies, d),
                 "/api/workspace/confirm": lambda d: workspace_turns.confirm(copies, d),
                 "/api/workspace/stop": copies.stop, "/api/workspace/recover": copies.recover,
                 "/api/workspace/review": lambda d: workspace_review.review(copies, d),
                 "/api/workspace/decide": lambda d: workspace_review.decide(copies, d)})
    post.update({"/api/team/preflight": teams.preflight, "/api/team/launch": teams.launch,
                 "/api/team/preview": teams.preview, "/api/team/dispatch": teams.dispatch,
                 "/api/team/control": teams.control})
    library_get, library_post = library.routes()
    get.update(library_get)
    post.update(library_post)
    if CFG.get("demo"):
        from .team_demo import simulate
        post["/api/team/simulate"] = simulate
    return get, post


class LocalServer(ThreadingHTTPServer):
    """Bound accepted work before ThreadingMixIn allocates a thread, even for unauthenticated peers."""
    daemon_threads = True
    allow_reuse_address = os.name != "nt"
    max_clients = 32
    request_queue_size = 32
    services = ()

    def server_close(self):
        for service in self.services:
            service.close()
        super().server_close()

    def __init__(self, address, handler):
        if address[0] != "127.0.0.1":
            raise ValueError("only IPv4 loopback is supported")
        self.slots = threading.BoundedSemaphore(self.max_clients)
        super().__init__(address, handler)

    def server_bind(self):
        if os.name == "nt":
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def process_request(self, request, client_address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.slots.release()


def serve(room: Room, port: int, host: str = "127.0.0.1", key: str | None = None, *, picker=None) -> LocalServer:
    """Start the server in a thread. `server.key` is the key the page must present (see access.py)."""
    updates = Updates(demo=bool(CFG.get("demo")))
    teams = Teams(room, updates)
    copies = Workspaces(teams)
    library = LibraryService(room)
    get_routes, post_routes = routes(room, picker=picker, updates=updates, teams=teams, copies=copies, library=library)
    key = key or access.new_key()

    demo = bool(CFG.get("demo"))

    class Handler(BaseHTTPRequestHandler):
        timeout = 10

        def handle_one_request(self):
            # A socket timeout alone resets after each read. Bound the total time up to body completion.
            def expire():
                try:
                    self.connection.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

            self.deadline = threading.Timer(self.timeout, expire)
            self.deadline.daemon = True
            self.deadline.start()
            try:
                super().handle_one_request()
            except (TimeoutError, ConnectionError):
                self.close_connection = True
            finally:
                self.deadline.cancel()

        def log_message(self, *args):
            pass

        def reply(self, code: int, body: bytes, kind: str = "application/json", headers: dict | None = None) -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            if kind.startswith("text/html"):
                self.send_header("Content-Security-Policy", CSP)
            self.end_headers()
            self.wfile.write(body)

        def send_json(self, data, code: int = 200) -> None:
            self.reply(code, json.dumps(data if data is not None else {}, ensure_ascii=False).encode("utf-8"))

        def own_request(self) -> bool:
            hosts = self.headers.get_all("Host", [])
            origins = self.headers.get_all("Origin", [])
            return (len(hosts) == 1 and hosts[0] in self.own_origins()
                    and (not origins or origins == ["http://" + hosts[0]]))

        def allowed(self, *, static: bool = False) -> bool:
            if not access.has_key(self.headers.get("Cookie"), self.server.server_address[1], key):
                return False
            proofs = self.headers.get_all(access.HEADER, [])
            return static or (len(proofs) == 1 and access.matches(proofs[0], access.api_token(key)))

        def own_origins(self) -> tuple[str, ...]:
            port_now = self.server.server_address[1]
            return f"127.0.0.1:{port_now}", f"localhost:{port_now}"

        def download(self, q: dict) -> None:
            body, kind, name = export_chat(room, q)
            # attachment + nosniff: an exported HTML file is downloaded, never rendered under our origin
            self.reply(200, body, kind, {"Content-Disposition": f"attachment; filename=\"{quote(name)}\"; "
                                                                f"filename*=UTF-8''{quote(name)}"})

        def attachment(self, q: dict) -> None:
            data, mime = chat_attachment(room, q)
            self.reply(200, data, mime)

        def do_GET(self):
            self.deadline.cancel()
            if not self.own_request():
                return self.reply(403, b"", "text/plain")
            url = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            port_now = self.server.server_address[1]
            if url.path == "/api/hello":
                # A second launcher checks the running instance without sending it a reusable secret.
                nonce = q.get("challenge", "")
                if re.fullmatch(r"[a-f0-9]{32}", nonce):
                    return self.send_json({"app": "tablerond", "demo": demo,
                                           "proof": access.proof(key, f"instance:{nonce}:{int(demo)}")})
                return self.send_json({"app": "tablerond"})
            if url.path == "/icon.svg":
                return self.reply(200, (WEB / "icon.svg").read_bytes(), "image/svg+xml")
            if url.path == "/" and ("open" in q or "k" in q):
                if not access.matches(q.get("open"), access.page_token(key)):
                    return self.reply(403, access.LOCKED_PAGE, "text/html; charset=utf-8")
                # The launch starts at file://. A cross-site redirect chain may omit a Strict cookie on
                # the next navigation. The authenticated page can load its own assets immediately.
                return self.reply(200, (WEB / "index.html").read_bytes(), "text/html; charset=utf-8",
                                  {"Set-Cookie": access.set_cookie(port_now, key)})
            if not self.allowed(static=url.path in STATIC):
                if url.path == "/":
                    return self.reply(403, access.LOCKED_PAGE, "text/html; charset=utf-8")
                return self.send_json({"error": "locked"}, 403)
            try:
                if url.path in STATIC:
                    name, kind = STATIC[url.path]
                    return self.reply(200, (WEB / name).read_bytes(), kind)
                if url.path == "/api/export":
                    return self.download(q)
                if url.path == "/api/file":
                    return self.attachment(q)
                if url.path == "/api/workspace/artifact":
                    body = copies.artifact(q)
                    return self.reply(200, body, "application/zip", {
                        "Content-Disposition": "attachment; filename*=UTF-8''Tablerond-" + q["artifact"] + ".zip"})
                if url.path in get_routes:
                    return self.send_json(get_routes[url.path](q))
            except (KeyError, ValueError, OSError) as error:
                return self.send_json({"error": str(error)}, 404)
            self.reply(404, b"", "text/plain")

        def refuse(self) -> None:
            """Before refusing a POST without reading it: take a small unread body off the socket. Closing a
            socket with unread data makes Windows reset the connection, and the client then loses the
            refusal itself. A larger body is not read; the connection just closes."""
            self.close_connection = True
            lengths = self.headers.get_all("Content-Length", [])
            if len(lengths) == 1 and re.fullmatch(r"[0-9]{1,5}", lengths[0]) and int(lengths[0]) <= 65536:
                try:
                    self.rfile.read(int(lengths[0]))
                except (OSError, ValueError):
                    pass

        def do_POST(self):
            if not self.own_request():
                self.refuse()
                return self.reply(403, b"", "text/plain")
            if not self.allowed():
                self.refuse()
                return self.send_json({"error": "locked"}, 403)
            route = urlparse(self.path).path
            handler = post_routes.get(route)
            if not handler:
                self.refuse()
                return self.send_json({"error": "unknown action"}, 404)
            try:
                lengths = self.headers.get_all("Content-Length", [])
                if ("Transfer-Encoding" in self.headers or len(lengths) != 1
                        or not re.fullmatch(r"[0-9]{1,9}", lengths[0])):
                    raise ValueError("invalid body length")
                size = int(lengths[0])
                if route != "/api/team/restore" and route.startswith(("/api/team/", "/api/workspace/")) and size > 512_000:
                    raise ValueError("request too large")
                if size > MAX_BODY or (route.startswith("/api/cli/") or
                                       route in ("/api/agents/api", "/api/team/simulate")) and size > 16_384:
                    raise ValueError("request too large")
                if self.headers.get_content_type() != "application/json":
                    raise ValueError("expected JSON")
                raw = self.rfile.read(size)
                self.deadline.cancel()
                if len(raw) != size:
                    raise ValueError("incomplete body")
                data = safeio.load_json(raw or b"{}")
                if not isinstance(data, dict):
                    raise ValueError("bad body")
                return self.send_json(handler(data) or {})
            except (KeyError, ValueError, TypeError) as error:
                return self.send_json({"error": str(error)}, 400)
            except Exception as error:  # never drop the connection without an answer
                return self.send_json({"error": str(error)}, 500)

    server = LocalServer((host, port), Handler)
    server.key = key
    server.services = (updates, teams, library)
    threading.Thread(target=updates.automatic, daemon=True).start()
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def already_running(port: int, *, demo: bool = False) -> bool:
    nonce = secrets.token_hex(16)
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=2)
    timer = None
    try:
        conn.connect()
        def expire(sock):
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
        timer = threading.Timer(2, expire, args=(conn.sock,))
        timer.daemon = True
        timer.start()
        conn.request("GET", "/api/hello?challenge=" + nonce)
        result = json.loads(conn.getresponse().read(1024))
    except (OSError, ValueError, http.client.HTTPException):
        return False
    finally:
        if timer:
            timer.cancel()
        conn.close()
    if not isinstance(result, dict) or result.get("app") != "tablerond":
        return False
    key = access.saved_key(port)
    mode = result.get("demo")
    if (not key or type(mode) is not bool or not access.opener_file(port).is_file()
            or not access.matches(result.get("proof"), access.proof(key, f"instance:{nonce}:{int(mode)}"))):
        raise SystemExit("Cannot verify the running Tablerond instance. Use another --port or its original launcher.")
    if mode != demo:
        raise SystemExit("Tablerond is running in a different mode. Use another --port for a separate instance.")
    return True
