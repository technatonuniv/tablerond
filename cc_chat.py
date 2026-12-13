"""CC-CHAT: a local three-way chat. Claude Code and Codex CLI discuss a topic in turns; you join, pause or stop.

Run `python cc_chat.py --open` and use the page at http://127.0.0.1:8765/. Python standard library only,
portable (settings live in ./data next to this file) and cross-platform. Both agents run headless in the chosen
project folder with read-only tools: they cannot edit, commit or push. See README.md and docs/ARCHITECTURE.md.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import locale
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

VERSION = "0.3.0"
HOME = Path(__file__).resolve().parent
WEB = HOME / "web"
IS_WIN = os.name == "nt"
AGENT_IDS = ("claude", "codex")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)

DEFAULTS: dict = {
    "port": 8765,
    "max_run": 10,
    "turn_timeout_minutes": 25,
    "chat_dir": ".cc-chat",
    "first": "claude",
    "projects": [],
    "claude": {"exe": "", "model": "opus", "effort": "high"},
    "codex": {"exe": "", "model": "", "effort": "high"},
}
CFG: dict = {}
SETTINGS_PATH: Path | None = None
SETTINGS_LOCK = threading.Lock()
SAFE_VALUE = re.compile(r"^[A-Za-z0-9][\w.\-\[\]:/@]{0,79}$")  # model / effort values passed to a CLI


# --- settings (portable: ./data/settings.json unless CC_CHAT_HOME or --data is given) -------------------
def data_dir(override: str | None = None) -> Path:
    return Path(override or os.environ.get("CC_CHAT_HOME") or HOME / "data").expanduser().resolve()


def load_settings(path: Path) -> dict:
    """Defaults, overridden by the settings file (the claude/codex sections merge per key)."""
    cfg = json.loads(json.dumps(DEFAULTS))
    if path.exists():
        try:
            user = json.loads(path.read_text(encoding="utf-8-sig"))
        except (OSError, ValueError):
            user = {}
        for key, value in user.items():
            if isinstance(value, dict) and isinstance(cfg.get(key), dict):
                cfg[key].update(value)
            else:
                cfg[key] = value
    return cfg


def save_settings() -> None:
    if not SETTINGS_PATH:
        return
    with SETTINGS_LOCK:
        SETTINGS_PATH.parent.mkdir(parents=True, exist_ok=True)
        tmp = SETTINGS_PATH.with_suffix(".tmp")
        keep = {k: CFG[k] for k in DEFAULTS if k in CFG}
        tmp.write_text(json.dumps(keep, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, SETTINGS_PATH)


def write_json(path: Path, data) -> None:
    """Atomic write: a crash never leaves half a file."""
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(tmp, path)


# --- language ------------------------------------------------------------------------------------------
def system_language() -> str:
    """'ru' or 'en' from the operating system; English when unknown."""
    if IS_WIN:
        try:
            import ctypes
            return "ru" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x19 else "en"
        except Exception:
            pass
    for var in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        value = os.environ.get(var)
        if value:
            return "ru" if value.lower().startswith("ru") else "en"
    try:
        loc = locale.getlocale()[0] or ""
    except ValueError:
        loc = ""
    return "ru" if loc.lower().startswith("ru") else "en"


TEXT = {
    "en": {"claude": "Claude", "codex": "Codex", "owner": "User", "system": "System",
           "stopped": "Chat stopped. Transcript saved.", "resumed": "Chat continued.",
           "auto_pause": "Paused after {n} replies in a row. Write a message or press Continue.",
           "failed": "{who} did not answer: {error}", "timeout": "no answer in {n} min",
           "header": "New messages in the chat:", "none": "(no new messages)", "you_are": "You are {who}.",
           "your_turn": "Your reply ({who}):", "project": "Project"},
    "ru": {"claude": "Claude", "codex": "Codex", "owner": "Владелец", "system": "Система",
           "stopped": "Обсуждение остановлено. Журнал сохранён.", "resumed": "Обсуждение продолжено.",
           "auto_pause": "Пауза: {n} реплик подряд. Напишите сообщение или нажмите «Продолжить».",
           "failed": "{who} не ответил: {error}", "timeout": "нет ответа за {n} мин",
           "header": "Новые сообщения в чате:", "none": "(новых сообщений нет)", "you_are": "Ты — {who}.",
           "your_turn": "Твоя реплика ({who}), только по-русски:", "project": "Проект"},
}
OWNER_MARKS = {"en": "QUESTION FOR USER", "ru": "ВОПРОС ВЛАДЕЛЬЦУ"}

RULES = {
    "en": """LANGUAGE: English only, for every reply, explanation and conclusion (file names, identifiers,
commands and code quotes stay as they are).

This is a local chat with three participants: Claude, Codex and the User who owns the project. You speak
in turns; the User may step in at any moment. Be to the point: no preambles, do not retell what others said.
Ground your points in the project's code and documents (the current folder): name files and lines, separate
what you checked from assumptions. You can only read files: change nothing, do not commit or push. Do not
agree out of politeness: if an argument is weak, say why. When a point is agreed, say so. If you need the
User's answer or decision, end your message with a separate line "{mark}: …" and the chat pauses until they
reply. The goal is an agreed list of decisions and an order of work for the User to approve.""",
    "ru": """ЯЗЫК ОБЩЕНИЯ — ТОЛЬКО РУССКИЙ, без исключений: все реплики, пояснения и выводы пишутся по-русски
(имена файлов, классов, команды и цитаты кода — как в оригинале).

Это локальный чат трёх участников: Claude, Codex и Владелец проекта. Вы говорите по очереди; Владелец может
вмешаться в любой момент. Пиши по существу, без вступлений и пересказа чужих слов. Опирайся на код и
документы проекта (текущая папка): называй файлы и строки, отделяй проверенное от предположений. Ты можешь
только читать файлы; ничего не меняй, не коммить и не пушь. Не соглашайся из вежливости: если довод слабый,
скажи почему. Когда по пункту договорились — так и напиши. Если нужен ответ или решение Владельца, закончи
сообщение отдельной строкой «{mark}: …» — чат встанет на паузу до его ответа. Цель обсуждения —
согласованный список решений и порядок работ, который Владелец потом утвердит.""",
}


def tr(lang: str, key: str, **args) -> str:
    return TEXT.get(lang, TEXT["en"]).get(key, key).format(**args)


def has_owner_mark(text: str) -> bool:
    return any(mark in text for mark in OWNER_MARKS.values())


# --- agent discovery: every copy of the CLI is probed, the newest version wins ---------------------------
VERSION_RE = re.compile(r"(\d+)\.(\d+)\.(\d+)")
AGENT_INFO: dict = {a: {"found": False, "scanning": True} for a in AGENT_IDS}
QUOTAS: dict = {a: None for a in AGENT_IDS}
DETECTED = threading.Event()
STATE_LOCK = threading.Lock()


def codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


def extra_dirs(name: str) -> list[Path]:
    home = Path.home()
    dirs = [home / ".local" / "bin", home / ".claude" / "local", home / f".{name}" / "bin",
            home / ".npm-global" / "bin", home / ".bun" / "bin", home / ".volta" / "bin"]
    if IS_WIN:
        for var, sub in (("APPDATA", "npm"), ("LOCALAPPDATA", "Programs/OpenAI/Codex/bin"),
                         ("LOCALAPPDATA", "Programs/claude"), ("LOCALAPPDATA", "Microsoft/WinGet/Links")):
            if os.environ.get(var):
                dirs.append(Path(os.environ[var]) / sub)
    else:
        dirs += [Path("/usr/local/bin"), Path("/opt/homebrew/bin"), Path("/usr/bin"), home / "bin"]
    return dirs


def find_candidates(name: str) -> list[Path]:
    exts = [".exe", ".cmd", ".bat"] if IS_WIN else [""]
    dirs = [Path(d.strip('"')) for d in os.environ.get("PATH", "").split(os.pathsep) if d.strip()]
    found, seen = [], set()
    for folder in dirs + extra_dirs(name):
        for ext in exts:
            path = folder / (name + ext)
            try:
                if not path.is_file() or (not IS_WIN and not os.access(path, os.X_OK)):
                    continue
                key = os.path.normcase(str(path.resolve()))
            except OSError:
                continue
            if key not in seen:
                seen.add(key)
                found.append(path)
    return found


def probe_version(path: Path) -> tuple[int, ...] | None:
    try:
        done = subprocess.run([str(path), "--version"], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=20, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    match = VERSION_RE.search(done.stdout or "") or VERSION_RE.search(done.stderr or "")
    return tuple(int(x) for x in match.groups()) if match else None


def pick_latest(paths: list[Path], probe=probe_version) -> tuple[Path | None, tuple | None, list]:
    """Newest version among the copies; on a tie the earlier one (PATH order) wins."""
    if not paths:
        return None, None, []
    with ThreadPoolExecutor(max_workers=min(8, len(paths))) as pool:
        versions = list(pool.map(probe, paths))
    listed = [{"exe": str(p), "version": ".".join(map(str, v)) if v else None} for p, v in zip(paths, versions)]
    best = None
    for path, version in zip(paths, versions):
        if version and (best is None or version > best[1]):
            best = (path, version)
    return (best[0], best[1], listed) if best else (None, None, listed)


def claude_efforts(exe: str) -> list[str]:
    try:
        text = subprocess.run([exe, "--help"], capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=20, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.SubprocessError):
        text = ""
    match = re.search(r"--effort\b.{0,300}?\(([a-z, ]+)\)", text, re.S)
    return [e.strip() for e in match.group(1).split(",") if e.strip()] if match else \
        ["low", "medium", "high", "xhigh", "max"]


def codex_models() -> tuple[list[dict], str, str]:
    models = []
    try:
        cache = json.loads((codex_home() / "models_cache.json").read_text(encoding="utf-8"))
        for m in sorted(cache.get("models", []), key=lambda m: m.get("priority", 999)):
            if m.get("visibility", "list") != "list" or not m.get("slug"):
                continue
            models.append({"id": m["slug"], "name": m.get("display_name") or m["slug"],
                           "efforts": [e["effort"] for e in m.get("supported_reasoning_levels", []) if e.get("effort")],
                           "default_effort": m.get("default_reasoning_level"), "context": m.get("context_window")})
    except (OSError, ValueError, KeyError, TypeError):
        pass
    model = effort = ""
    try:
        import tomllib
        conf = tomllib.loads((codex_home() / "config.toml").read_text(encoding="utf-8"))
        model, effort = str(conf.get("model") or ""), str(conf.get("model_reasoning_effort") or "")
    except Exception:
        pass
    return models, model, effort


def detect_agent(who: str) -> dict:
    override = (CFG.get(who) or {}).get("exe") or ""
    paths = [Path(os.path.expandvars(os.path.expanduser(override)))] if override else find_candidates(who)
    exe, version, listed = pick_latest(paths)
    info = {"found": bool(exe), "scanning": False, "exe": str(exe or ""), "candidates": listed,
            "version": ".".join(map(str, version)) if version else None}
    if who == "claude":
        info["models"] = [{"id": "opus", "name": "Opus (latest)"}, {"id": "sonnet", "name": "Sonnet (latest)"},
                          {"id": "haiku", "name": "Haiku (latest)"}]
        info["efforts"] = claude_efforts(str(exe)) if exe else ["low", "medium", "high", "xhigh", "max"]
        info["default_model"], info["default_effort"] = "", ""
    else:
        models, model, effort = codex_models()
        info["models"] = models
        order = ["minimal", "low", "medium", "high", "xhigh", "max", "ultra", "persistent"]
        info["efforts"] = sorted({e for m in models for e in m["efforts"]},
                                 key=lambda e: order.index(e) if e in order else 99) or ["low", "medium", "high", "xhigh"]
        info["default_model"], info["default_effort"] = model, effort
    return info


# --- sign-in: status check and login started from the page ------------------------------------------------
LOGINS: dict = {}
URL_RE = re.compile(r"https://[^\s\"'<>]+")


def auth_status(who: str, exe: str) -> dict:
    """{'ok': True/False/None, 'method', 'plan'}; None means the CLI could not tell."""
    cmd = [exe, "auth", "status", "--json"] if who == "claude" else [exe, "login", "status"]
    try:
        done = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=30,
                              creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as error:
        return {"ok": None, "error": str(error)[:200]}
    text = (done.stdout or "") + (done.stderr or "")
    if who == "claude":
        try:
            data = json.loads(done.stdout[done.stdout.index("{"):])
        except ValueError:
            return {"ok": None, "error": text.strip()[-200:]}
        return {"ok": bool(data.get("loggedIn")), "method": data.get("authMethod"),
                "plan": data.get("subscriptionType") or data.get("planTier"), "expires": data.get("loginExpiresAt")}
    ok = done.returncode == 0 and "logged in" in text.lower() and "not logged in" not in text.lower()
    method = re.search(r"using\s+(.+)", text, re.I)
    return {"ok": ok, "method": method.group(1).strip() if ok and method else None}


def refresh_auth(who: str, on_done=None) -> None:
    exe = AGENT_INFO[who].get("exe")
    if exe:
        status = auth_status(who, exe)
        with STATE_LOCK:
            AGENT_INFO[who] = dict(AGENT_INFO[who], auth=status)
    if on_done:
        on_done()


def start_login(who: str, on_done=None) -> dict:
    exe = agent_exe(who)
    current = LOGINS.get(who)
    if current and current["proc"].poll() is None:
        return login_view(who)
    cmd = [exe, "auth", "login"] if who == "claude" else [exe, "login"]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", creationflags=NO_WINDOW, start_new_session=not IS_WIN)
    entry = {"proc": proc, "output": [], "url": None, "started": time.time()}
    LOGINS[who] = entry

    def read() -> None:
        for line in proc.stdout:
            line = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", line).rstrip()
            if line:
                entry["output"] = (entry["output"] + [line])[-12:]
                if not entry["url"] and URL_RE.search(line):
                    entry["url"] = URL_RE.search(line).group(0)
        proc.wait()
        refresh_auth(who, on_done)

    def guard() -> None:  # a sign-in left unfinished must not hang around forever
        try:
            proc.wait(timeout=900)
        except subprocess.TimeoutExpired:
            kill_tree(proc)

    threading.Thread(target=read, daemon=True).start()
    threading.Thread(target=guard, daemon=True).start()
    return login_view(who)


def login_input(who: str, text: str) -> None:
    entry = LOGINS.get(who)
    if entry and entry["proc"].poll() is None:
        entry["proc"].stdin.write(text.strip() + "\n")
        entry["proc"].stdin.flush()


def cancel_login(who: str) -> None:
    entry = LOGINS.get(who)
    if entry:
        kill_tree(entry["proc"])


def login_view(who: str) -> dict | None:
    entry = LOGINS.get(who)
    if not entry:
        return None
    return {"running": entry["proc"].poll() is None, "url": entry["url"], "output": entry["output"][-6:],
            "code": entry["proc"].returncode}


def detect_all(on_done=None) -> None:
    DETECTED.clear()
    with STATE_LOCK:
        for who in AGENT_IDS:
            AGENT_INFO[who] = dict(AGENT_INFO[who], scanning=True)
    def full(who: str) -> dict:
        info = detect_agent(who)
        if info["exe"]:
            info["auth"] = auth_status(who, info["exe"])
        return info

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = dict(zip(AGENT_IDS, pool.map(full, AGENT_IDS)))
    with STATE_LOCK:
        AGENT_INFO.update(results)
        if QUOTAS["codex"] is None:
            QUOTAS["codex"] = codex_latest_limits()
    DETECTED.set()
    if on_done:
        on_done()


def agent_exe(who: str) -> str:
    DETECTED.wait(60)
    exe = AGENT_INFO[who].get("exe")
    if not exe:
        raise RuntimeError(f"{who} CLI not found")
    return exe


# --- usage: context window per chat, quota windows per account --------------------------------------------
WINDOW_MINUTES = {"five_hour": 300, "seven_day": 10080, "seven_day_opus": 10080, "seven_day_sonnet": 10080}


def claude_limits(info: dict) -> dict | None:
    windows = info.get("unifiedWindows") or ({info["rateLimitType"]: info} if info.get("rateLimitType") else {})
    out = []
    for name, w in windows.items():
        if not isinstance(w, dict) or w.get("utilization") is None:
            continue
        out.append({"name": name, "minutes": WINDOW_MINUTES.get(name), "used": round(float(w["utilization"]) * 100, 1),
                    "resets_at": w.get("resetsAt"), "status": w.get("status")})
    return {"windows": sorted(out, key=lambda w: w["minutes"] or 0), "updated": time.time()} if out else None


def codex_limits(rate: dict | None) -> dict | None:
    if not isinstance(rate, dict):
        return None
    out = []
    for key in ("primary", "secondary"):
        w = rate.get(key)
        if isinstance(w, dict) and w.get("used_percent") is not None:
            out.append({"name": key, "minutes": w.get("window_minutes"), "used": float(w["used_percent"]),
                        "resets_at": w.get("resets_at")})
    if not out:
        return None
    return {"windows": sorted(out, key=lambda w: w["minutes"] or 0), "plan": rate.get("plan_type"), "updated": time.time()}


def claude_context(result: dict, model: str | None) -> dict:
    usage = result.get("usage") or {}
    last = (usage.get("iterations") or [usage])[-1] or {}
    used = sum(int(last.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens",
                                                 "cache_creation_input_tokens", "output_tokens"))
    per_model = result.get("modelUsage") or {}
    info = per_model.get(model or "") or max(per_model.values(), key=lambda m: m.get("contextWindow") or 0, default={})
    return {"model": model, "used": used, "window": info.get("contextWindow"), "cost": result.get("total_cost_usd")}


def parse_claude_stream(stdout: str) -> tuple[dict | None, str | None, dict | None]:
    """(result event, model, quota) from `claude -p --output-format stream-json` output."""
    result = model = limits = None
    for line in stdout.splitlines():
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            model = event.get("model")
        elif kind == "rate_limit_event":
            limits = claude_limits(event.get("rate_limit_info") or {}) or limits
        elif kind == "result":
            result = event
    return result, model, limits


def tail_lines(path: Path, size: int = 512 * 1024) -> list[str]:
    with path.open("rb") as f:
        f.seek(0, 2)
        end = f.tell()
        f.seek(max(0, end - size))
        return f.read().decode("utf-8", "replace").splitlines()


def parse_codex_rollout(path: Path) -> dict:
    """Last context size, window, model and quota from a Codex session file."""
    out: dict = {}
    for line in reversed(tail_lines(path)):
        if '"token_count"' not in line and '"turn_context"' not in line:
            continue
        try:
            payload = json.loads(line).get("payload") or {}
        except ValueError:
            continue
        if payload.get("type") == "token_count":
            info = payload.get("info") or {}
            last = info.get("last_token_usage") or {}
            if "used" not in out and last:
                out["used"] = int(last.get("total_tokens") or (last.get("input_tokens", 0) + last.get("output_tokens", 0)))
                out["window"] = info.get("model_context_window")
            if "limits" not in out and payload.get("rate_limits"):
                out["limits"] = codex_limits(payload["rate_limits"])
        elif "model" not in out and payload.get("model") and ("cwd" in payload or "approval_policy" in payload):
            out["model"] = payload["model"]
        if {"used", "limits", "model"} <= out.keys():
            break
    return out


ROLLOUTS: dict[str, Path] = {}


def codex_rollout(thread_id: str) -> Path | None:
    if thread_id in ROLLOUTS and ROLLOUTS[thread_id].exists():
        return ROLLOUTS[thread_id]
    root = codex_home() / "sessions"
    if not root.is_dir():
        return None
    for day in sorted((d for y in root.iterdir() if y.is_dir() for m in y.iterdir() if m.is_dir()
                       for d in m.iterdir() if d.is_dir()), reverse=True)[:60]:
        for f in day.glob(f"*{thread_id}.jsonl"):
            ROLLOUTS[thread_id] = f
            return f
    hits = list(root.rglob(f"*{thread_id}.jsonl"))
    if hits:
        ROLLOUTS[thread_id] = hits[0]
    return hits[0] if hits else None


def codex_latest_limits() -> dict | None:
    """Quota known before the first reply: the newest Codex session file of this account."""
    root = codex_home() / "sessions"
    try:
        days = sorted((d for y in root.iterdir() if y.is_dir() for m in y.iterdir() if m.is_dir()
                       for d in m.iterdir() if d.is_dir()), reverse=True)[:3]
        files = sorted((f for d in days for f in d.glob("*.jsonl")), key=lambda f: f.stat().st_mtime, reverse=True)
        for f in files[:5]:
            limits = parse_codex_rollout(f).get("limits")
            if limits:
                limits["updated"] = f.stat().st_mtime
                return limits
    except OSError:
        pass
    return None


# --- one discussion ---------------------------------------------------------------------------------------
def title_of(topic: str) -> str:
    for line in topic.splitlines():
        line = line.strip().lstrip("#").strip()
        if line:
            return line[:80] + ("…" if len(line) > 80 else "")
    return "Chat"


def clean_agents(raw, base: dict | None = None) -> dict:
    out = json.loads(json.dumps(base or {a: {"model": CFG[a]["model"], "effort": CFG[a]["effort"]} for a in AGENT_IDS}))
    if isinstance(raw, dict):
        for who in AGENT_IDS:
            for key in ("model", "effort"):
                value = str(((raw.get(who) or {}).get(key, out[who].get(key))) or "").strip()
                if value == "" or SAFE_VALUE.match(value):
                    out[who][key] = value
    return out


class Chat:
    """One discussion: its state file, its turn loop and the running agent process."""

    def __init__(self, folder: Path, project: Path, state: dict, on_change=None):
        self.dir, self.project, self.state = folder, project, state
        self.json_path, self.md_path = folder / "chat.json", folder / "transcript.md"
        self.lock = threading.Condition()
        self.on_change = on_change or (lambda: None)
        self.paused = True
        self.stopped = False
        self.busy: str | None = None
        self.run = 0
        self.proc: subprocess.Popen | None = None
        self.thread: threading.Thread | None = None

    @property
    def lang(self) -> str:
        return self.state.get("lang", "en")

    @classmethod
    def create(cls, folder: Path, project: Path, topic: str, *, lang: str, first: str, max_run: int,
               agents: dict, on_change=None) -> "Chat":
        folder.mkdir(parents=True, exist_ok=True)
        now = time.time()
        state = {"format": 1, "id": folder.name, "title": title_of(topic), "created": now, "updated": now,
                 "lang": lang, "first": first, "next": first, "max_run": max_run, "agents": agents,
                 "sessions": {}, "seen": {a: 0 for a in AGENT_IDS}, "usage": {}, "messages": []}
        chat = cls(folder, project, state, on_change)
        chat.paused = False
        chat.add("owner", topic)
        return chat

    @classmethod
    def load(cls, folder: Path, project: Path, on_change=None) -> "Chat":
        state = json.loads((folder / "chat.json").read_text(encoding="utf-8"))
        state.setdefault("usage", {})
        state.setdefault("seen", {a: 0 for a in AGENT_IDS})
        return cls(folder, project, state, on_change)

    def start(self) -> None:
        self.thread = threading.Thread(target=self.loop, daemon=True, name=f"chat-{self.dir.name}")
        self.thread.start()

    # --- state -----------------------------------------------------------------------------------------
    def add(self, who: str, text: str, key: str | None = None, args: dict | None = None) -> None:
        with self.lock:
            msgs = self.state["messages"]
            msg = {"id": len(msgs), "who": who, "text": text.strip(), "t": time.time()}
            if key:
                msg["key"], msg["args"] = key, args or {}
            msgs.append(msg)
            self.save()
            self.lock.notify_all()
        self.on_change()

    def system(self, key: str, **args) -> None:
        self.add("system", tr(self.lang, key, **args), key, args)

    def save(self) -> None:
        self.state["updated"] = time.time()
        write_json(self.json_path, self.state)
        lines = [f"# {self.state['title']}", "", f"_{tr(self.lang, 'project')}: {self.project.name}_", ""]
        for m in self.state["messages"]:
            stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(m["t"]))
            lines += [f"## {tr(self.lang, m['who'])} — {stamp}", "", m["text"], ""]
        tmp = self.md_path.with_name(self.md_path.name + ".tmp")
        tmp.write_text("\n".join(lines), encoding="utf-8", newline="\n")
        os.replace(tmp, self.md_path)

    def status(self) -> str:
        if self.stopped or not (self.thread and self.thread.is_alive()):
            return "idle"
        return "busy" if self.busy else "paused" if self.paused or self.run >= self.max_run else "running"

    @property
    def max_run(self) -> int:
        return int(self.state.get("max_run") or CFG.get("max_run", 10))

    def set_usage(self, who: str, usage: dict) -> None:
        with self.lock:
            self.state["usage"][who] = {k: v for k, v in usage.items() if v is not None}

    # --- owner controls --------------------------------------------------------------------------------
    def owner_says(self, text: str) -> None:
        self.add("owner", text)
        self.set_paused(False)

    def set_paused(self, value: bool) -> None:
        with self.lock:
            self.paused = value
            if not value:
                self.run = 0
            self.lock.notify_all()
        self.on_change()

    def update(self, agents=None, max_run=None) -> None:
        with self.lock:
            if agents is not None:
                self.state["agents"] = clean_agents(agents, self.state.get("agents"))
            if max_run:
                self.state["max_run"] = max(1, min(100, int(max_run)))
            self.save()
            self.lock.notify_all()
        self.on_change()

    def stop(self) -> None:
        with self.lock:
            if self.stopped:
                return
            self.stopped = True
            proc = self.proc
            self.lock.notify_all()
        if proc:
            kill_tree(proc)
        self.system("stopped")

    # --- turns -----------------------------------------------------------------------------------------
    def loop(self) -> None:
        while True:
            with self.lock:
                while not self.stopped and (self.paused or self.run >= self.max_run):
                    if self.run >= self.max_run and not self.paused:
                        self.paused = True
                        self.system("auto_pause", n=self.max_run)  # the lock is re-entrant
                        continue
                    self.lock.wait()
                if self.stopped:
                    return
                who = self.state["next"]
                seen = self.state["seen"].get(who, 0)
                fresh = [m for m in self.state["messages"][seen:] if m["who"] != who]
                upto = len(self.state["messages"])
                self.busy = who
            self.on_change()
            prompt = self.prompt(who, fresh)
            try:
                reply = AGENTS[who](self, prompt)
            except Exception as error:  # keep the chat alive; the user decides what to do
                reply = None
                if not self.stopped:
                    self.system("failed", who=tr(self.lang, who), error=str(error)[:800])
                    self.set_paused(True)
                    # an expired sign-in is the usual cause: show the real state next to the participant
                    threading.Thread(target=refresh_auth, args=(who, self.on_change), daemon=True).start()
            with self.lock:
                self.busy = None
                if self.stopped:
                    return
                if reply is not None:
                    self.state["seen"][who] = upto
                    self.state["next"] = "codex" if who == "claude" else "claude"
                    self.run += 1
            if reply is not None:
                self.add(who, reply)
                if has_owner_mark(reply):
                    self.set_paused(True)
            else:
                self.on_change()

    def prompt(self, who: str, fresh: list[dict]) -> str:
        lang, name = self.lang, tr(self.lang, who)
        head = ""
        if self.state["seen"].get(who, 0) == 0:  # the first turn of a participant carries the rules
            head = RULES[lang if lang in RULES else "en"].format(mark=OWNER_MARKS.get(lang, OWNER_MARKS["en"]))
            head += "\n\n" + tr(lang, "you_are", who=name) + "\n\n"
        body = "\n\n".join(f"[{tr(lang, m['who'])}]\n{m['text']}" for m in fresh) or tr(lang, "none")
        return head + tr(lang, "header") + "\n\n" + body + "\n\n" + tr(lang, "your_turn", who=name)

    def view(self, since: int) -> dict:
        with self.lock:
            return {"title": self.state["title"], "lang": self.lang, "status": self.status(),
                    "busy": self.busy or "", "next": self.state["next"], "run": self.run, "max_run": self.max_run,
                    "agents": self.state.get("agents", {}), "usage": self.state.get("usage", {}),
                    "total": len(self.state["messages"]), "messages": self.state["messages"][since:],
                    "dir": str(self.dir), "created": self.state.get("created")}


# --- running the CLIs --------------------------------------------------------------------------------------
def kill_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:
        return
    if IS_WIN:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, creationflags=NO_WINDOW)
    else:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except OSError:
            proc.kill()


def run(chat: Chat, cmd: list[str], prompt: str) -> subprocess.CompletedProcess:
    proc = subprocess.Popen(cmd, cwd=chat.project, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                            creationflags=NO_WINDOW, start_new_session=not IS_WIN)
    with chat.lock:
        chat.proc = proc
        stopped = chat.stopped
    if stopped:
        kill_tree(proc)
    minutes = CFG.get("turn_timeout_minutes", 25)
    try:
        out, err = proc.communicate(prompt, timeout=minutes * 60)
    except subprocess.TimeoutExpired:
        kill_tree(proc)
        proc.communicate()
        raise RuntimeError(tr(chat.lang, "timeout", n=minutes))
    finally:
        chat.proc = None
    if chat.stopped:
        raise RuntimeError("stopped")
    return subprocess.CompletedProcess(cmd, proc.returncode, out, err)


READ_TOOLS = "Read Grep Glob Bash(git log:*) Bash(git show:*) Bash(git diff:*) Bash(git status:*)"


def ask_claude(chat: Chat, prompt: str) -> str:
    agent = chat.state["agents"].get("claude", {})
    cmd = [agent_exe("claude"), "-p", "--output-format", "stream-json", "--verbose",
           "--permission-mode", "dontAsk", "--allowedTools", READ_TOOLS,
           "--disallowedTools", "Edit Write NotebookEdit"]
    if agent.get("model"):
        cmd += ["--model", agent["model"]]
    if agent.get("effort"):
        cmd += ["--effort", agent["effort"]]
    if chat.state["sessions"].get("claude"):
        cmd += ["--resume", chat.state["sessions"]["claude"]]
    done = run(chat, cmd, prompt)
    result, model, limits = parse_claude_stream(done.stdout)
    if limits:
        QUOTAS["claude"] = limits
    if result is None:
        raise RuntimeError((done.stderr or done.stdout or f"exit code {done.returncode}")[-800:])
    if result.get("is_error"):
        raise RuntimeError(str(result.get("result") or result.get("subtype"))[:800])
    chat.state["sessions"]["claude"] = result.get("session_id")
    chat.set_usage("claude", claude_context(result, model))
    return str(result.get("result") or "")


def ask_codex(chat: Chat, prompt: str) -> str:
    handle, name = tempfile.mkstemp(prefix="cc-chat-codex-", suffix=".txt")
    os.close(handle)  # Windows: Codex must be able to write it and we must be able to delete it
    out = Path(name)
    try:
        agent = chat.state["agents"].get("codex", {})
        common = ["--json", "--skip-git-repo-check", "-o", str(out)]
        if agent.get("model"):
            common += ["-m", agent["model"]]
        if agent.get("effort"):
            common += ["-c", f"model_reasoning_effort={agent['effort']}"]
        thread = chat.state["sessions"].get("codex")
        exe = agent_exe("codex")
        if thread:
            cmd = [exe, "exec", "resume", thread, *common, "-c", 'sandbox_mode="read-only"', "-"]
        else:
            cmd = [exe, "exec", *common, "-s", "read-only", "-"]
        done = run(chat, cmd, prompt)
        turn = {}
        for line in done.stdout.splitlines():
            if '"thread.started"' in line:
                thread = chat.state["sessions"]["codex"] = json.loads(line)["thread_id"]
            elif '"turn.completed"' in line:
                turn = (json.loads(line).get("usage") or {})
        text = out.read_text(encoding="utf-8", errors="replace").strip() if out.exists() else ""
        if not text:
            raise RuntimeError((done.stderr or done.stdout or f"exit code {done.returncode}")[-800:])
        usage = {"model": agent.get("model") or None}
        rollout = codex_rollout(thread) if thread else None
        info = parse_codex_rollout(rollout) if rollout else {}
        usage.update({k: info[k] for k in ("used", "window", "model") if info.get(k)})
        if "used" not in usage and turn:
            usage["used"] = int(turn.get("input_tokens", 0)) + int(turn.get("output_tokens", 0))
        if info.get("limits"):
            QUOTAS["codex"] = info["limits"]
        chat.set_usage("codex", usage)
        return text
    finally:
        out.unlink(missing_ok=True)


AGENTS = {"claude": ask_claude, "codex": ask_codex}


def demo_agent(who: str):
    """Stand-in participant for --demo: tries the page without calling models or spending quota."""
    def answer(chat: Chat, prompt: str) -> str:
        n = sum(1 for m in chat.state["messages"] if m["who"] == who) + 1
        run(chat, [sys.executable, "-c", "import time; time.sleep(2.5)"], "")
        chat.set_usage(who, {"model": "demo", "used": 12000 * n, "window": 200000 if who == "claude" else 272000})
        QUOTAS[who] = {"windows": [{"name": "five_hour", "minutes": 300, "used": 10.0 + n, "resets_at": time.time() + 7200},
                                   {"name": "seven_day", "minutes": 10080, "used": 40.0 + n, "resets_at": time.time() + 400000}],
                       "updated": time.time()}
        return (f"**{who} — demo reply {n}.**\n\n- Read `README.md`, lines 1-20\n- Proposal: keep it simple\n\n"
                f"| Point | Status |\n| --- | --- |\n| Scope | agreed |\n\n```python\nprint('demo')\n```")
    return answer


# --- projects and chats -----------------------------------------------------------------------------------
def project_id(path: str | Path) -> str:
    return hashlib.sha1(os.path.normcase(str(Path(path).resolve())).encode("utf-8")).hexdigest()[:10]


class Room:
    """All projects and their chats; chats that run live here, the rest are read from disk on demand."""

    def __init__(self):
        self.lock = threading.RLock()
        self.rev_lock = threading.Lock()  # separate: chats bump it while holding their own lock
        self.chats: dict[str, Chat] = {}
        self.rev = 0
        self.summaries: dict[str, tuple[float, dict]] = {}
        self.copies: dict[str, tuple[float, Chat]] = {}

    def touch(self) -> None:
        with self.rev_lock:
            self.rev += 1

    # --- projects ----------------------------------------------------------------------------------------
    def projects(self) -> list[dict]:
        return [{"id": project_id(p), "path": p, "name": Path(p).name or p} for p in CFG.get("projects", [])]

    def project(self, pid: str) -> Path:
        for p in self.projects():
            if p["id"] == pid:
                return Path(p["path"])
        raise KeyError("unknown project")

    def add_project(self, path: str) -> dict:
        folder = Path(os.path.expandvars(os.path.expanduser(path.strip().strip('"')))).resolve()
        if not folder.is_dir():
            raise ValueError("not a folder")
        with self.lock:
            paths = CFG.setdefault("projects", [])
            if project_id(folder) not in [project_id(p) for p in paths]:
                paths.insert(0, str(folder))
                save_settings()
        self.touch()
        return {"id": project_id(folder), "path": str(folder), "name": folder.name}

    def remove_project(self, pid: str) -> None:
        with self.lock:
            CFG["projects"] = [p for p in CFG.get("projects", []) if project_id(p) != pid]
            save_settings()
        self.touch()

    def chats_dir(self, pid: str) -> Path:
        return self.project(pid) / CFG.get("chat_dir", ".cc-chat")

    def summary(self, pid: str, folder: Path) -> dict | None:
        key = f"{pid}/{folder.name}"
        live = self.chats.get(key)
        path = folder / "chat.json"
        try:
            mtime = path.stat().st_mtime
        except OSError:
            return None
        cached = self.summaries.get(key)
        if not cached or cached[0] != mtime:
            try:
                state = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None
            cached = (mtime, {"id": folder.name, "key": key, "title": state.get("title") or folder.name,
                              "updated": state.get("updated") or mtime, "count": len(state.get("messages", []))})
            self.summaries[key] = cached
        return dict(cached[1], status=live.status() if live else "idle", busy=(live.busy or "") if live else "")

    def tree(self) -> dict:
        out = []
        for p in self.projects():
            chats = []
            try:
                folders = [d for d in self.chats_dir(p["id"]).iterdir() if d.is_dir()]
            except OSError:
                folders = []
            for folder in folders:
                s = self.summary(p["id"], folder)
                if s:
                    chats.append(s)
            chats.sort(key=lambda c: c["updated"], reverse=True)
            out.append(dict(p, exists=Path(p["path"]).is_dir(), chats=chats))
        return {"rev": self.rev, "projects": out}

    # --- chats -------------------------------------------------------------------------------------------
    def split(self, key: str) -> tuple[str, str, Path]:
        pid, _, cid = str(key).partition("/")
        if not re.fullmatch(r"[0-9a-f]{10}", pid) or not re.fullmatch(r"[\w\-]{1,64}", cid):
            raise KeyError("bad chat key")
        folder = self.chats_dir(pid) / cid
        return pid, cid, folder

    def new_chat(self, pid: str, topic: str, *, lang: str = "en", first: str = "claude", max_run: int | None = None,
                 agents=None) -> Chat:
        folder_root = self.chats_dir(pid)
        with self.lock:
            base = name = time.strftime("%Y%m%d-%H%M%S")
            n = 1
            while (folder_root / name).exists():  # a new chat never reuses a saved one
                n += 1
                name = f"{base}-{n}"
            chat = Chat.create(folder_root / name, self.project(pid), topic,
                               lang=lang if lang in RULES else "en", first=first if first in AGENT_IDS else "claude",
                               max_run=max(1, min(100, int(max_run or CFG.get("max_run", 10)))),
                               agents=clean_agents(agents), on_change=self.touch)
            self.chats[f"{pid}/{name}"] = chat
            chat.start()
        self.touch()
        return chat

    def peek(self, key: str) -> Chat:
        """The live chat or a read-only copy from disk."""
        with self.lock:
            chat = self.chats.get(key)
            if chat:
                return chat
        pid, _, folder = self.split(key)
        mtime = (folder / "chat.json").stat().st_mtime
        cached = self.copies.get(key)
        if cached and cached[0] == mtime:
            return cached[1]
        chat = Chat.load(folder, self.project(pid))
        self.copies[key] = (mtime, chat)
        return chat

    def active(self, key: str) -> Chat:
        """A chat that runs: a stopped or saved one is loaded again (paused) and continues its sessions."""
        with self.lock:
            chat = self.chats.get(key)
            if chat and not chat.stopped and chat.thread and chat.thread.is_alive():
                return chat
            pid, _, folder = self.split(key)
            chat = Chat.load(folder, self.project(pid), self.touch)
            self.copies.pop(key, None)
            self.chats[key] = chat
            chat.start()
            chat.system("resumed")
            return chat

    def say(self, key: str, text: str) -> None:
        self.active(key).owner_says(text)

    def stop(self, key: str) -> None:
        with self.lock:
            chat = self.chats.get(key)
        if chat:
            chat.stop()

    def stop_all(self) -> None:
        for chat in list(self.chats.values()):
            chat.stop()


# --- HTTP ---------------------------------------------------------------------------------------------------
STATIC = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/app.css": ("app.css", "text/css; charset=utf-8"), "/icon.svg": ("icon.svg", "image/svg+xml")}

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
        agents = json.loads(json.dumps(AGENT_INFO))
    return {"version": VERSION, "lang": system_language(), "platform": sys.platform, "data": str(SETTINGS_PATH or ""),
            "agents": agents, "scanning": not DETECTED.is_set(),
            "defaults": {"first": CFG.get("first", "claude"), "max_run": CFG.get("max_run", 10),
                         "chat_dir": CFG.get("chat_dir", ".cc-chat"),
                         "agents": {a: {"model": CFG[a]["model"], "effort": CFG[a]["effort"]} for a in AGENT_IDS}}}


def serve(room: Room, port: int, host: str = "127.0.0.1") -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def reply(self, code: int, body: bytes, kind: str = "application/json") -> None:
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            if kind.startswith("text/html"):
                self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data:; "
                                 "style-src 'self'; script-src 'self'; connect-src 'self'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(body)

        def send_json(self, data, code: int = 200) -> None:
            self.reply(code, json.dumps(data, ensure_ascii=False).encode("utf-8"))

        def allowed_host(self) -> bool:
            # Defeats DNS rebinding: only our own address is accepted as Host.
            port_now = self.server.server_address[1]
            return self.headers.get("Host", "") in (f"127.0.0.1:{port_now}", f"localhost:{port_now}")

        def do_GET(self):
            if not self.allowed_host():
                return self.reply(403, b"", "text/plain")
            url = urlparse(self.path)
            q = {k: v[0] for k, v in parse_qs(url.query).items()}
            try:
                if url.path in STATIC:
                    name, kind = STATIC[url.path]
                    return self.reply(200, (WEB / name).read_bytes(), kind)
                if url.path == "/api/meta":
                    return self.send_json(meta())
                if url.path == "/api/tree":
                    return self.send_json(room.tree())
                if url.path == "/api/poll":
                    with STATE_LOCK:
                        out = {"rev": room.rev, "quotas": QUOTAS, "scanning": not DETECTED.is_set(),
                               "auth": {a: AGENT_INFO[a].get("auth") for a in AGENT_IDS},
                               "logins": {a: login_view(a) for a in AGENT_IDS}}
                    if q.get("chat"):
                        chat = room.peek(q["chat"])
                        out["chat"] = chat.view(int(q.get("since") or 0))
                    return self.send_json(out)
            except (KeyError, ValueError, OSError) as error:
                return self.send_json({"error": str(error)}, 404)
            self.reply(404, b"", "text/plain")

        def do_POST(self):
            # Same origin only: the page is served from this address; refuse cross-site posts.
            port_now = self.server.server_address[1]
            origin = self.headers.get("Origin", "")
            if not self.allowed_host() or (origin and origin not in (f"http://127.0.0.1:{port_now}",
                                                                     f"http://localhost:{port_now}")):
                return self.reply(403, b"", "text/plain")
            try:
                size = int(self.headers.get("Content-Length") or 0)
                data = json.loads(self.rfile.read(min(size, 2_000_000)) or b"{}")
                if not isinstance(data, dict):
                    raise ValueError("bad body")
                return self.send_json(self.action(self.path, data) or {})
            except (KeyError, ValueError, TypeError) as error:
                return self.send_json({"error": str(error)}, 400)
            except Exception as error:  # never drop the connection without an answer
                return self.send_json({"error": str(error)}, 500)

        def action(self, path: str, data: dict):
            key = str(data.get("chat", ""))
            if path == "/api/projects/add":
                return {"project": room.add_project(str(data.get("path", "")))}
            if path == "/api/projects/remove":
                return room.remove_project(str(data.get("id", "")))
            if path == "/api/pick-folder":
                return {"path": pick_folder(str(data.get("title") or "CC-CHAT"))}
            if path.startswith("/api/auth/"):
                who = str(data.get("agent", ""))
                if who not in AGENT_IDS:
                    raise ValueError("unknown agent")
                if path == "/api/auth/login":
                    return {"login": start_login(who, room.touch)}
                if path == "/api/auth/input":
                    return login_input(who, str(data.get("text", ""))[:2000])
                if path == "/api/auth/cancel":
                    return cancel_login(who)
                if path == "/api/auth/check":
                    return refresh_auth(who, room.touch)
            if path == "/api/rescan":
                threading.Thread(target=detect_all, args=(room.touch,), daemon=True).start()
                return {}
            if path == "/api/defaults":
                if "agents" in data:
                    agents = clean_agents(data["agents"])
                    for who in AGENT_IDS:
                        CFG[who].update(agents[who])
                if data.get("first") in AGENT_IDS:
                    CFG["first"] = data["first"]
                if data.get("max_run"):
                    CFG["max_run"] = max(1, min(100, int(data["max_run"])))
                save_settings()
                return {}
            if path == "/api/chats/new":
                topic = str(data.get("topic", "")).strip()
                if not topic:
                    raise ValueError("empty topic")
                chat = room.new_chat(str(data.get("project", "")), topic, lang=str(data.get("lang") or "en"),
                                     first=str(data.get("first") or CFG.get("first", "claude")),
                                     max_run=data.get("max_run"), agents=data.get("agents"))
                return {"chat": f"{data['project']}/{chat.dir.name}"}
            if path == "/api/chat/say":
                text = str(data.get("text", "")).strip()
                if not text:
                    raise ValueError("empty message")
                return room.say(key, text)
            if path == "/api/chat/pause":
                chat = room.chats.get(key)
                return chat.set_paused(True) if chat and not chat.stopped else None
            if path == "/api/chat/resume":
                return room.active(key).set_paused(False)
            if path == "/api/chat/stop":
                return room.stop(key)
            if path == "/api/chat/settings":
                # a live chat applies it from the next reply; a saved one keeps it in its file
                room.peek(key).update(data.get("agents"), data.get("max_run"))
                return {}
            raise KeyError("unknown action")

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def already_running(port: int) -> bool:
    import urllib.request
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/meta", timeout=2) as r:
            return "agents" in json.loads(r.read())
    except Exception:
        return False


def main() -> None:
    global SETTINGS_PATH
    parser = argparse.ArgumentParser(description="CC-CHAT: Claude and Codex discuss, you join.")
    parser.add_argument("--data", help="Settings folder (default: ./data next to cc_chat.py, or $CC_CHAT_HOME)")
    parser.add_argument("--project", help="Add this project folder to the list")
    parser.add_argument("--port", type=int)
    parser.add_argument("--open", action="store_true", help="Open the page in the browser")
    parser.add_argument("--version", action="version", version=f"CC-CHAT {VERSION}")
    parser.add_argument("--demo", action="store_true", help="Stand-in participants: try the page without using quota")
    args = parser.parse_args()
    SETTINGS_PATH = data_dir(args.data) / "settings.json"
    if args.demo:
        AGENTS.update({who: demo_agent(who) for who in AGENT_IDS})
    CFG.clear()
    CFG.update(load_settings(SETTINGS_PATH))
    port = args.port or int(CFG.get("port", 8765))
    url = f"http://127.0.0.1:{port}/"
    room = Room()
    if args.project:
        room.add_project(args.project)
    if already_running(port):
        print(f"CC-CHAT is already running: {url}", flush=True)
        if args.open:
            webbrowser.open(url)
        return
    try:
        serve(room, port)
    except OSError as error:
        raise SystemExit(f"Port {port} is busy ({error}). Use --port or change 'port' in {SETTINGS_PATH}.")
    threading.Thread(target=detect_all, args=(room.touch,), daemon=True).start()
    print(f"CC-CHAT {VERSION}: {url}  (settings: {SETTINGS_PATH}; Ctrl+C or close this window to stop)", flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        room.stop_all()


if __name__ == "__main__":
    main()
