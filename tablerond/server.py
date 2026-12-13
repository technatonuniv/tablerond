"""The local HTTP server: the page, a polling API and the owner's actions.

Security model (see AGENTS.md): listen on 127.0.0.1 only; accept only our own Host header (defeats DNS
rebinding); refuse POST from another Origin; require this run's key (access.py) — other users of the computer
can reach 127.0.0.1 too; the page gets a strict Content-Security-Policy. Routes are plain
tables below: GET handlers take the query, POST handlers take the JSON body; both return JSON-able data.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, quote, urlparse

from . import access
from .chat import clean_agents, clean_members
from .clis import (AGENT_INFO, AGENTS_REV, DETECTED, STATE_LOCK, cancel_login, detect_all, login_input, login_view,
                   refresh_auth, start_login)
from .config import BUILTIN, CFG, MODES, VERSION, WEB, save_settings
from .i18n import system_language
from .outputs import chat_tasks, create_issues, export_html, save_plan
from .registry import (GEMINI_PRESET, add_custom_agent, agent_defaults, agent_name, all_agent_ids,
                       remove_custom_agent)
from .repo import git_info, project_files
from .room import Room
from .runners import test_agent
from .usage import QUOTAS, calls_today, limit_of

JS = "text/javascript; charset=utf-8"
STATIC = {"/": ("index.html", "text/html; charset=utf-8"), "/i18n.js": ("i18n.js", JS), "/app.js": ("app.js", JS),
          "/features.js": ("features.js", JS),
          "/app.css": ("app.css", "text/css; charset=utf-8"), "/icon.svg": ("icon.svg", "image/svg+xml")}
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}
CSP = ("default-src 'self'; img-src 'self' data: blob:; style-src 'self'; script-src 'self'; connect-src 'self'; "
       "frame-ancestors 'none'")
MAX_BODY = 48_000_000  # attachments arrive as base64 inside the JSON body

# A native folder dialog: tkinter in a child process, so a missing Tk or a crash never touches the server.
PICK_FOLDER = """import sys, tkinter, tkinter.filedialog as fd
root = tkinter.Tk(); root.withdraw(); root.attributes('-topmost', True)
print(fd.askdirectory(title=sys.argv[1], mustexist=True) or '')"""


def pick_folder(title: str) -> str:
    done = subprocess.run([sys.executable, "-c", PICK_FOLDER, title], capture_output=True, text=True,
                          encoding="utf-8", timeout=900)
    if done.returncode:
        raise RuntimeError("folder dialog is not available (tkinter)")
    return done.stdout.strip()


def meta() -> dict:
    with STATE_LOCK:
        agents = json.loads(json.dumps({k: v for k, v in AGENT_INFO.items() if k in all_agent_ids()}))
    for who in agents:
        agents[who].update(name=agent_name(who), limit=limit_of(who), calls_today=calls_today(who))
    return {"version": VERSION, "lang": system_language(), "platform": sys.platform,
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
            elif who in all_agent_ids():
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
    if who not in all_agent_ids():
        raise ValueError("unknown agent")
    CFG.setdefault("daily_limits", {})[who] = max(0, min(10000, int(data.get("limit") or 0)))
    save_settings()


def builtin(data: dict) -> str:
    who = str(data.get("agent", ""))
    if who not in BUILTIN:
        raise ValueError("unknown agent")
    return who


def routes(room: Room) -> tuple[dict, dict]:
    """GET and POST handlers. A handler raising KeyError/ValueError answers 4xx with the message."""
    def background(fn, *args):
        threading.Thread(target=fn, args=args, daemon=True).start()

    def poll(q: dict) -> dict:
        with STATE_LOCK:
            ids = all_agent_ids()
            out = {"rev": room.rev, "agents_rev": AGENTS_REV[0], "quotas": {a: QUOTAS.get(a) for a in ids},
                   "scanning": not DETECTED.is_set(), "auth": {a: (AGENT_INFO.get(a) or {}).get("auth") for a in ids},
                   "logins": {a: login_view(a) for a in BUILTIN}}
        if q.get("chat"):
            out["chat"] = room.peek(q["chat"]).view(int(q.get("since") or 0))
        return out

    def custom(data: dict) -> dict:
        if data.get("op") == "remove":
            remove_custom_agent(str(data.get("id", "")))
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
                             roles=data.get("roles"), budget=data.get("budget"), changes=changes)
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
        "/api/meta": lambda q: meta(),
        "/api/tree": lambda q: room.tree(),
        "/api/poll": poll,
        "/api/search": lambda q: {"hits": room.search(q.get("q", ""), q.get("project") or None)},
        "/api/git": lambda q: git_info(room.project(q.get("project", ""))),
        "/api/files": lambda q: {"files": project_files(room.project(q.get("project", "")), q.get("q", ""))},
        "/api/tasks": lambda q: (lambda c: {"tasks": chat_tasks(c), "plan_exists": (c.project / "PLAN.md").exists(),
                                            "gh": meta()["gh"]})(room.peek(q.get("chat", ""))),
    }
    post = {
        "/api/projects/add": lambda d: {"project": room.add_project(str(d.get("path", "")))},
        "/api/projects/remove": lambda d: room.remove_project(str(d.get("id", ""))),
        "/api/pick-folder": lambda d: {"path": pick_folder(str(d.get("title") or "Tablerond"))},
        "/api/rescan": lambda d: background(detect_all, room.touch),
        "/api/auth/login": lambda d: {"login": start_login(builtin(d), room.touch)},
        "/api/auth/input": lambda d: login_input(builtin(d), str(d.get("text", ""))[:2000]),
        "/api/auth/cancel": lambda d: cancel_login(builtin(d)),
        "/api/auth/check": lambda d: refresh_auth(builtin(d), room.touch),
        "/api/agents/test": lambda d: test_agent(str(d.get("agent", ""))),
        "/api/agents/custom": custom,
        "/api/agents/limit": set_limit,
        "/api/defaults": set_defaults,
        "/api/chats/new": new_chat,
        "/api/chat/say": say,
        "/api/chat/pause": pause,
        "/api/chat/resume": lambda d: room.active(key(d)).set_paused(False),
        "/api/chat/stop": lambda d: room.stop(key(d)),
        "/api/chat/ask": lambda d: room.active(key(d)).ask(str(d.get("agent", ""))),
        "/api/chat/redo": lambda d: room.active(key(d)).redo(int(d.get("id", -1))),
        "/api/chat/summary": lambda d: room.active(key(d)).summarize(str(d.get("agent") or "") or None),
        "/api/chat/verdict": lambda d: room.active(key(d)).judge(str(d.get("agent", ""))),
        "/api/chat/pin": lambda d: room.peek(key(d)).toggle_pin(int(d.get("id", -1))),
        "/api/chat/fork": lambda d: {"chat": room.fork(key(d), int(d.get("id", -1)))},
        "/api/chat/rename": lambda d: room.rename(key(d), str(d.get("title", ""))),
        "/api/chat/delete": lambda d: room.delete(key(d)),
        "/api/chat/work": lambda d: room.active(key(d)).start_work(str(d.get("agent", "")), str(d.get("note") or "")),
        "/api/chat/work/resolve": lambda d: room.peek(key(d)).resolve_work(str(d.get("action", ""))),
        "/api/chat/plan": lambda d: {"path": save_plan(room.peek(key(d)), d.get("tasks"), bool(d.get("overwrite")))},
        "/api/chat/issues": lambda d: {"issues": create_issues(room.peek(key(d)), d.get("tasks"))},
        # a live chat applies it from the next reply; a saved one keeps it in its file
        "/api/chat/settings": lambda d: room.peek(key(d)).update(
            d.get("agents"), d.get("max_run"), d.get("mode"), d.get("web"), d.get("brief"),
            d.get("budget"), d.get("roles")),
    }
    return get, post


def serve(room: Room, port: int, host: str = "127.0.0.1", key: str | None = None) -> ThreadingHTTPServer:
    """Start the server in a thread. `server.key` is the key the page must present (see access.py)."""
    get_routes, post_routes = routes(room)
    key = key or access.new_key()

    class Handler(BaseHTTPRequestHandler):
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

        def allowed(self) -> bool:
            return access.has_key(self.headers.get("Cookie"), self.server.server_address[1], key)

        def own_origins(self) -> tuple[str, ...]:
            port_now = self.server.server_address[1]
            return f"127.0.0.1:{port_now}", f"localhost:{port_now}"

        def download(self, q: dict) -> None:
            chat = room.peek(q.get("chat", ""))
            fmt = q.get("fmt", "md")
            if fmt == "html":
                body, kind, name = export_html(chat).encode("utf-8"), "text/html; charset=utf-8", "chat.html"
            else:
                files = {"md": (chat.md_path, "text/markdown; charset=utf-8"), "json": (chat.json_path, "application/json"),
                         "summary": (chat.dir / "summary.md", "text/markdown; charset=utf-8"),
                         "verdict": (chat.dir / "verdict.md", "text/markdown; charset=utf-8")}
                path, kind = files.get(fmt, files["md"])
                body, name = path.read_bytes(), path.name
            name = f"{chat.dir.name}-{name}"
            # attachment + nosniff: an exported HTML file is downloaded, never rendered under our origin
            self.reply(200, body, kind, {"Content-Disposition": f"attachment; filename=\"{name}\"; "
                                                                f"filename*=UTF-8''{quote(name)}"})

        def attachment(self, q: dict) -> None:
            chat = room.peek(q.get("chat", ""))
            rel = q.get("f", "")
            target = (chat.dir / rel).resolve()
            if not rel.startswith("attachments/") or chat.dir.resolve() not in target.parents:
                raise KeyError("bad file")
            self.reply(200, target.read_bytes(), IMAGE_TYPES.get(target.suffix.lower(), "text/plain; charset=utf-8"))

        def do_GET(self):
            if self.headers.get("Host", "") not in self.own_origins():  # DNS rebinding
                return self.reply(403, b"", "text/plain")
            url = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            port_now = self.server.server_address[1]
            if url.path == "/api/hello":  # lets a second launcher see that Tablerond runs here; tells nothing else
                return self.send_json({"app": "tablerond"})
            if url.path == "/icon.svg":
                return self.reply(200, (WEB / "icon.svg").read_bytes(), "image/svg+xml")
            if url.path == "/" and "k" in q:  # the launcher's link: key → cookie, then a clean address
                if not access.matches(q["k"], key):
                    return self.reply(403, access.LOCKED_PAGE, "text/html; charset=utf-8")
                return self.reply(303, b"", "text/plain", {"Location": "/", "Set-Cookie": access.set_cookie(port_now, key)})
            if not self.allowed():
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
                if url.path in get_routes:
                    return self.send_json(get_routes[url.path](q))
            except (KeyError, ValueError, OSError) as error:
                return self.send_json({"error": str(error)}, 404)
            self.reply(404, b"", "text/plain")

        def do_POST(self):
            origin = self.headers.get("Origin", "")
            if self.headers.get("Host", "") not in self.own_origins() or (
                    origin and origin not in tuple("http://" + o for o in self.own_origins())):
                return self.reply(403, b"", "text/plain")
            if not self.allowed():
                return self.send_json({"error": "locked"}, 403)
            handler = post_routes.get(urlparse(self.path).path)
            if not handler:
                return self.send_json({"error": "unknown action"}, 404)
            try:
                size = int(self.headers.get("Content-Length") or 0)
                if size > MAX_BODY:
                    raise ValueError("request too large")
                data = json.loads(self.rfile.read(size) or b"{}")
                if not isinstance(data, dict):
                    raise ValueError("bad body")
                return self.send_json(handler(data) or {})
            except (KeyError, ValueError, TypeError) as error:
                return self.send_json({"error": str(error)}, 400)
            except Exception as error:  # never drop the connection without an answer
                return self.send_json({"error": str(error)}, 500)

    server = ThreadingHTTPServer((host, port), Handler)
    server.key = key
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def already_running(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/hello", timeout=2) as r:
            return json.loads(r.read()).get("app") == "tablerond"
    except Exception:
        return False
