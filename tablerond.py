"""Tablerond: a local chat where AI coding CLIs (Claude Code, Codex CLI and others) discuss your project; you moderate.

Run `python tablerond.py --open` and use the page at http://127.0.0.1:8765/. Python standard library only,
portable (settings live in ./data next to this file) and cross-platform. Claude and Codex run headless in the
chosen project folder with read-only tools: they cannot edit, commit or push. See README.md and docs/ARCHITECTURE.md.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import html
import html.parser
import ipaddress
import json
import locale
import os
import re
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import webbrowser
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse

VERSION = "0.4.0"
HOME = Path(__file__).resolve().parent
WEB = HOME / "web"
IS_WIN = os.name == "nt"
BUILTIN = ("claude", "codex")
AGENT_IDS = BUILTIN  # kept for compatibility: the built-in participants
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MODES = ("discuss", "blind", "ask")

DEFAULTS: dict = {
    "port": 8765,
    "max_run": 10,
    "turn_timeout_minutes": 25,
    "chat_dir": ".tablerond",
    "first": "claude",
    "mode": "discuss",
    "members": ["claude", "codex"],
    "web": False,
    "brief": False,
    "projects": [],
    "claude": {"exe": "", "model": "opus", "effort": "high"},
    "codex": {"exe": "", "model": "", "effort": "high"},
    "custom_agents": [],
    "custom_defaults": {},
    "daily_limits": {},
}
CFG: dict = {}
SETTINGS_PATH: Path | None = None
SETTINGS_LOCK = threading.Lock()
SAFE_VALUE = re.compile(r"^[A-Za-z0-9][\w.\-\[\]:/@]{0,79}$")  # model / effort values passed to a CLI
SAFE_ID = re.compile(r"^[a-z][a-z0-9-]{1,23}$")
MAX_TEXT_ATTACHMENT = 300_000
MAX_IMAGE = 5_000_000
GENERIC_HISTORY_CHARS = 60_000


# --- settings (portable: ./data/settings.json unless TABLEROND_HOME or --data is given) -------------------
def data_dir(override: str | None = None) -> Path:
    return Path(override or os.environ.get("TABLEROND_HOME") or HOME / "data").expanduser().resolve()


def load_settings(path: Path) -> dict:
    """Defaults, overridden by the settings file (dict sections merge per key)."""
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
           "limit": "{who} skips: the daily limit of {n} calls is used up.",
           "all_limited": "Paused: every participant has used up its daily limit.",
           "no_progress": "Paused: everyone passed, the discussion has nothing new.",
           "agreed": "Everyone marked the discussion as agreed: writing the summary.",
           "header": "New messages in the chat:", "history": "The chat so far:", "none": "(no new messages)",
           "you_are": "You are {who}.", "your_turn": "Your reply ({who}):", "project": "Project",
           "attachment": "Attachment", "image": "Image attached, open it with your file-reading tool: {path}",
           "page": "Web page"},
    "ru": {"claude": "Claude", "codex": "Codex", "owner": "Владелец", "system": "Система",
           "stopped": "Обсуждение остановлено. Журнал сохранён.", "resumed": "Обсуждение продолжено.",
           "auto_pause": "Пауза: {n} реплик подряд. Напишите сообщение или нажмите «Продолжить».",
           "failed": "{who} не ответил: {error}", "timeout": "нет ответа за {n} мин",
           "limit": "{who} пропускает ход: дневной лимит в {n} вызовов исчерпан.",
           "all_limited": "Пауза: у всех участников исчерпан дневной лимит.",
           "no_progress": "Пауза: все сказали «ПАС», нового в обсуждении нет.",
           "agreed": "Все отметили обсуждение как согласованное: пишется итог.",
           "header": "Новые сообщения в чате:", "history": "Обсуждение целиком:", "none": "(новых сообщений нет)",
           "you_are": "Ты — {who}.", "your_turn": "Твоя реплика ({who}), только по-русски:", "project": "Проект",
           "attachment": "Вложение", "image": "Приложено изображение, открой его инструментом чтения файлов: {path}",
           "page": "Веб-страница"},
}
OWNER_MARKS = {"en": "QUESTION FOR USER", "ru": "ВОПРОС ВЛАДЕЛЬЦУ"}
AGREED_RE = re.compile(r"^\W*(AGREED|СОГЛАСОВАНО)\W*$", re.M | re.I)
PASS_RE = re.compile(r"^\W*(PASS|ПАС)\W*$", re.I)
DECISION_RE = re.compile(r"^\s*(?:[-*]\s*)?\**(DECISION|РЕШЕНИЕ)\**\s*:\s*(.+)$", re.M | re.I)

RULES = {
    "en": """LANGUAGE: English only, for every reply, explanation and conclusion (file names, identifiers,
commands and code quotes stay as they are).

This is a local chat of AI participants ({members}) and the User who owns the project. You speak in turns;
the User may step in at any moment. Be to the point: no preambles, do not retell what others said. Ground your
points in the project's code and documents (the current folder): name files and lines, separate what you
checked from assumptions. You can only read files: change nothing, do not commit or push. Do not agree out of
politeness: if an argument is weak, say why. Write every agreed decision as a separate line "DECISION: …".
If you need the User's answer or decision, end your message with a separate line "{mark}: …" and the chat
pauses until they reply. When you believe everything important is agreed, end with a separate line "AGREED".
If you have nothing to add, reply with the single word "PASS". The goal is an agreed list of decisions and an
order of work for the User to approve.""",
    "ru": """ЯЗЫК ОБЩЕНИЯ — ТОЛЬКО РУССКИЙ, без исключений: все реплики, пояснения и выводы пишутся по-русски
(имена файлов, классов, команды и цитаты кода — как в оригинале).

Это локальный чат ИИ-участников ({members}) и Владельца проекта. Вы говорите по очереди; Владелец может
вмешаться в любой момент. Пиши по существу, без вступлений и пересказа чужих слов. Опирайся на код и
документы проекта (текущая папка): называй файлы и строки, отделяй проверенное от предположений. Ты можешь
только читать файлы; ничего не меняй, не коммить и не пушь. Не соглашайся из вежливости: если довод слабый,
скажи почему. Каждое согласованное решение пиши отдельной строкой «РЕШЕНИЕ: …». Если нужен ответ или решение
Владельца, закончи сообщение отдельной строкой «{mark}: …» — чат встанет на паузу до его ответа. Когда
считаешь, что всё важное согласовано, закончи отдельной строкой «СОГЛАСОВАНО». Если добавить нечего,
ответь одним словом «ПАС». Цель обсуждения — согласованный список решений и порядок работ, который Владелец
потом утвердит.""",
}
EXTRA = {
    "en": {"blind": "This is a blind round: the other participants answer independently and you do not see "
                    "their answers. Give your own position.",
           "after_blind": "The blind round is over. Now critique the other positions and refine your own.",
           "ask": "Answer the User's message yourself. The other participants answer it independently; "
                  "this is not a debate.",
           "brief": "Be brief: at most 150 words. If you have nothing to add, reply \"PASS\".",
           "web": "You may search the web when a claim needs checking; name your sources.",
           "redo": "The User rejected your previous reply and asks you to answer again, differently and better.",
           "summary": "Do not continue the discussion. Write the final summary of the whole chat in Markdown with "
                      "the sections: ## Agreed decisions, ## Disagreements, ## Open questions, ## Order of work. "
                      "Be precise, name files where relevant."},
    "ru": {"blind": "Это слепой раунд: другие участники отвечают независимо, ты не видишь их ответов. "
                    "Дай свою позицию.",
           "after_blind": "Слепой раунд окончен. Теперь критикуй позиции других и уточни свою.",
           "ask": "Ответь на сообщение Владельца сам. Другие участники отвечают на него независимо; это не спор.",
           "brief": "Пиши кратко: не больше 150 слов. Если добавить нечего — ответь «ПАС».",
           "web": "Можешь искать в интернете, когда утверждение нужно проверить; называй источники.",
           "redo": "Владелец отклонил твой предыдущий ответ и просит ответить заново — иначе и лучше.",
           "summary": "Не продолжай обсуждение. Напиши итог всего чата в Markdown с разделами: "
                      "## Согласованные решения, ## Расхождения, ## Открытые вопросы, ## Порядок работ. "
                      "Точно, с именами файлов, где это уместно."},
}


def tr(lang: str, key: str, **args) -> str:
    return TEXT.get(lang, TEXT["en"]).get(key, key).format(**args)


def has_owner_mark(text: str) -> bool:
    return any(mark in text for mark in OWNER_MARKS.values())


# --- participants: built-in Claude and Codex, plus CLIs added in settings --------------------------------
GEMINI_PRESET = {"name": "Gemini", "command": "gemini --output-format json", "prompt": "stdin",
                 "output": "json:response", "model_flag": "-m"}


def split_command(command: str) -> list[str]:
    """Split a command line; double quotes group, backslashes stay (Windows paths)."""
    return [a or b for a, b in re.findall(r'"([^"]*)"|(\S+)', command or "")]


def custom_agents() -> list[dict]:
    out = []
    for a in CFG.get("custom_agents", []):
        if isinstance(a, dict) and SAFE_ID.match(str(a.get("id", ""))) and a["id"] not in BUILTIN and a.get("argv"):
            out.append(a)
    return out


def custom_spec(who: str) -> dict | None:
    return next((a for a in custom_agents() if a["id"] == who), None)


def all_agent_ids() -> list[str]:
    return list(BUILTIN) + [a["id"] for a in custom_agents()]


def agent_name(who: str, lang: str = "en") -> str:
    spec = custom_spec(who)
    if spec:
        return str(spec.get("name") or who)
    return tr(lang, who)


def agent_defaults(who: str) -> dict:
    if who in BUILTIN:
        return {"model": CFG[who].get("model", ""), "effort": CFG[who].get("effort", "")}
    return dict(CFG.get("custom_defaults", {}).get(who) or {"model": "", "effort": ""})


# --- agent discovery: every copy of the CLI is probed, the newest version wins ---------------------------
VERSION_RE = re.compile(r"(\d+)\.(\d+)\.(\d+)")
AGENT_INFO: dict = {a: {"found": False, "scanning": True} for a in BUILTIN}
QUOTAS: dict = {a: None for a in BUILTIN}
DETECTED = threading.Event()
STATE_LOCK = threading.Lock()
AGENTS_REV = [0]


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


EFFORT_ORDER = ["minimal", "low", "medium", "high", "xhigh", "max", "ultra", "persistent"]


def detect_agent(who: str) -> dict:
    spec = custom_spec(who)
    if spec:
        first = os.path.expandvars(os.path.expanduser(spec["argv"][0]))
        exe = first if Path(first).is_file() else shutil.which(first)
        version = probe_version(Path(exe)) if exe else None
        return {"found": bool(exe), "scanning": False, "exe": exe or "", "custom": True,
                "verified": bool(spec.get("verified")), "version": ".".join(map(str, version)) if version else None,
                "name": spec.get("name") or who, "models": [], "efforts": [], "has_effort": bool(spec.get("effort_flag")),
                "has_model": bool(spec.get("model_flag")), "command": " ".join(spec["argv"]),
                "default_model": "", "default_effort": ""}
    override = (CFG.get(who) or {}).get("exe") or ""
    paths = [Path(os.path.expandvars(os.path.expanduser(override)))] if override else find_candidates(who)
    exe, version, listed = pick_latest(paths)
    info = {"found": bool(exe), "scanning": False, "exe": str(exe or ""), "candidates": listed, "custom": False,
            "verified": True, "name": tr("en", who), "has_effort": True, "has_model": True,
            "version": ".".join(map(str, version)) if version else None}
    if who == "claude":
        info["models"] = [{"id": "opus", "name": "Opus (latest)"}, {"id": "sonnet", "name": "Sonnet (latest)"},
                          {"id": "haiku", "name": "Haiku (latest)"}]
        info["efforts"] = claude_efforts(str(exe)) if exe else ["low", "medium", "high", "xhigh", "max"]
        info["default_model"], info["default_effort"] = "", ""
    else:
        models, model, effort = codex_models()
        info["models"] = models
        info["efforts"] = sorted({e for m in models for e in m["efforts"]},
                                 key=lambda e: EFFORT_ORDER.index(e) if e in EFFORT_ORDER else 99) \
            or ["low", "medium", "high", "xhigh"]
        info["default_model"], info["default_effort"] = model, effort
    return info


# --- sign-in: status check and login started from the page ------------------------------------------------
LOGINS: dict = {}
URL_RE = re.compile(r"https://[^\s\"'<>]+")


def auth_status(who: str, exe: str) -> dict | None:
    """{'ok': True/False/None, 'method', 'plan'}; None means the CLI could not tell (custom CLIs: None)."""
    if who not in BUILTIN:
        return None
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
    exe = (AGENT_INFO.get(who) or {}).get("exe")
    if exe and who in BUILTIN:
        status = auth_status(who, exe)
        with STATE_LOCK:
            AGENT_INFO[who] = dict(AGENT_INFO[who], auth=status)
    if on_done:
        on_done()


def start_login(who: str, on_done=None) -> dict:
    if who not in BUILTIN:
        raise ValueError("sign-in is only managed for Claude and Codex")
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
    ids = all_agent_ids()
    with STATE_LOCK:
        for who in ids:
            AGENT_INFO[who] = dict(AGENT_INFO.get(who) or {"found": False}, scanning=True)

    def full(who: str) -> dict:
        info = detect_agent(who)
        if info["exe"]:
            info["auth"] = auth_status(who, info["exe"])
        return info

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = dict(zip(ids, pool.map(full, ids)))
    with STATE_LOCK:
        for gone in [k for k in AGENT_INFO if k not in ids]:
            AGENT_INFO.pop(gone)
        AGENT_INFO.update(results)
        for who in ids:
            QUOTAS.setdefault(who, None)
        if QUOTAS.get("codex") is None:
            QUOTAS["codex"] = codex_latest_limits()
        AGENTS_REV[0] += 1
    DETECTED.set()
    if on_done:
        on_done()


def agent_exe(who: str) -> str:
    DETECTED.wait(60)
    exe = (AGENT_INFO.get(who) or {}).get("exe")
    if not exe:
        raise RuntimeError(f"{who} CLI not found")
    return exe


# --- daily limits ----------------------------------------------------------------------------------------
USAGE_LOCK = threading.Lock()


def usage_path() -> Path | None:
    return SETTINGS_PATH.parent / "usage.json" if SETTINGS_PATH else None


def calls_today(who: str) -> int:
    path = usage_path()
    try:
        data = json.loads(path.read_text(encoding="utf-8")) if path and path.exists() else {}
    except (OSError, ValueError):
        data = {}
    return int((data.get(time.strftime("%Y-%m-%d")) or {}).get(who, 0))


def count_call(who: str) -> None:
    path = usage_path()
    if not path:
        return
    with USAGE_LOCK:
        try:
            data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        except (OSError, ValueError):
            data = {}
        today = time.strftime("%Y-%m-%d")
        data = {today: data.get(today, {})}  # keep only today
        data[today][who] = data[today].get(who, 0) + 1
        path.parent.mkdir(parents=True, exist_ok=True)
        write_json(path, data)


def limit_of(who: str) -> int:
    try:
        return max(0, int((CFG.get("daily_limits") or {}).get(who) or 0))
    except (TypeError, ValueError):
        return 0


def limited(who: str) -> bool:
    n = limit_of(who)
    return bool(n) and calls_today(who) >= n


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


def _session_days(root: Path) -> list[Path]:
    return sorted((d for y in root.iterdir() if y.is_dir() for m in y.iterdir() if m.is_dir()
                   for d in m.iterdir() if d.is_dir()), reverse=True)


def codex_rollout(thread_id: str) -> Path | None:
    if thread_id in ROLLOUTS and ROLLOUTS[thread_id].exists():
        return ROLLOUTS[thread_id]
    root = codex_home() / "sessions"
    if not root.is_dir():
        return None
    for day in _session_days(root)[:60]:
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
        files = sorted((f for d in _session_days(root)[:3] for f in d.glob("*.jsonl")),
                       key=lambda f: f.stat().st_mtime, reverse=True)
        for f in files[:5]:
            limits = parse_codex_rollout(f).get("limits")
            if limits:
                limits["updated"] = f.stat().st_mtime
                return limits
    except OSError:
        pass
    return None


# --- live activity while a participant answers -------------------------------------------------------------
def tool_label(name: str, args: dict) -> str:
    for key in ("file_path", "path", "pattern", "command", "url", "query", "glob"):
        if args.get(key):
            value = str(args[key]).replace("\\", "/")
            if key in ("file_path", "path"):
                value = "/".join(value.split("/")[-2:])
            return f"{name}: {value[:120]}"
    return name


def add_activity(live: dict, text: str) -> None:
    text = " ".join(str(text).split())[:140]
    if text:
        live["activity"] = (live.get("activity", []) + [text])[-6:]


def claude_line(live: dict, line: str) -> None:
    if not line.startswith("{"):
        return
    event = json.loads(line)
    kind = event.get("type")
    if kind == "stream_event":
        e = event.get("event") or {}
        if e.get("type") == "message_start":
            live["text"] = ""
        elif e.get("type") == "content_block_delta" and (e.get("delta") or {}).get("type") == "text_delta":
            live["text"] = live.get("text", "") + e["delta"].get("text", "")
    elif kind == "assistant":
        for c in (event.get("message") or {}).get("content") or []:
            if c.get("type") == "tool_use":
                add_activity(live, tool_label(c.get("name", "tool"), c.get("input") or {}))
    elif kind == "rate_limit_event":
        limits = claude_limits(event.get("rate_limit_info") or {})
        if limits:
            QUOTAS["claude"] = limits


def codex_line(live: dict, line: str) -> None:
    if '"item.' not in line:
        return
    event = json.loads(line)
    item = event.get("item") or {}
    kind, started = item.get("type"), event.get("type") == "item.started"
    if kind == "command_execution" and started:
        add_activity(live, "$ " + str(item.get("command", "")))
    elif kind == "reasoning" and not started and item.get("text"):
        add_activity(live, str(item["text"]).strip().splitlines()[0].strip("*"))
    elif kind == "web_search" and started:
        add_activity(live, "search: " + str(item.get("query", "")))
    elif kind == "agent_message" and not started:
        live["text"] = str(item.get("text") or "")


# --- attachments --------------------------------------------------------------------------------------------
class _TextOnly(html.parser.HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "head", "template"}
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article", "pre"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip, self.title, self.in_title = [], 0, "", False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        if tag == "title":
            self.in_title = True
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif not self.skip:
            self.parts.append(data)


def html_to_text(markup: str) -> tuple[str, str]:
    parser = _TextOnly()
    parser.feed(markup)
    text = re.sub(r"[ \t\r\f\v]+", " ", "".join(parser.parts))
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    return parser.title.strip(), text


def check_public_host(host: str | None) -> None:
    """Only public addresses: a page fetch must never reach this computer or the local network."""
    if not host:
        raise ValueError("bad URL")
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        raise ValueError(f"cannot resolve {host}")
    for info in infos:
        if not ipaddress.ip_address(info[4][0].split("%")[0]).is_global:
            raise ValueError("only public web addresses can be attached")


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlparse(newurl)
        if target.scheme not in ("http", "https"):
            raise ValueError("bad redirect")
        check_public_host(target.hostname)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_page(url: str) -> tuple[str, str]:
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise ValueError("only http and https links can be attached")
    check_public_host(parsed.hostname)
    opener = urllib.request.build_opener(_SafeRedirect)
    req = urllib.request.Request(url.strip(), headers={"User-Agent": f"Tablerond/{VERSION}", "Accept": "text/html,text/plain,*/*"})
    try:
        with opener.open(req, timeout=20) as r:
            kind = r.headers.get("Content-Type", "")
            data = r.read(3_000_000)
            charset = r.headers.get_content_charset() or "utf-8"
    except (OSError, ValueError) as error:
        raise ValueError(f"cannot fetch the page: {error}")
    text = data.decode(charset, "replace")
    title = ""
    if "html" in kind or text.lstrip()[:15].lower().startswith(("<!doctype", "<html")):
        title, text = html_to_text(text)
    return title or parsed.hostname or "page", text[:MAX_TEXT_ATTACHMENT]


def safe_name(name: str, default: str = "file") -> str:
    name = re.sub(r"[^\w.\- ]+", "_", Path(str(name)).name).strip(" ._")[:60]
    return name or default


IMAGE_MAGIC = {b"\x89PNG": ".png", b"\xff\xd8\xff": ".jpg", b"GIF8": ".gif", b"RIFF": ".webp"}


def save_attachments(folder: Path, raw) -> list[dict]:
    """Validate and store attachments in <chat>/attachments/; returns their records for the message."""
    if not raw:
        return []
    if not isinstance(raw, list) or len(raw) > 8:
        raise ValueError("at most 8 attachments")
    target = folder / "attachments"
    target.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%H%M%S")
    out = []
    for i, a in enumerate(raw):
        if not isinstance(a, dict):
            raise ValueError("bad attachment")
        kind = a.get("kind")
        if kind == "text":
            data = str(a.get("content", "")).encode("utf-8")
            if len(data) > MAX_TEXT_ATTACHMENT:
                raise ValueError(f"{a.get('name')}: text attachments are limited to 300 KB")
            name, record = safe_name(a.get("name"), "note.txt"), {}
        elif kind == "image":
            try:
                data = base64.b64decode(str(a.get("data", "")).split(",")[-1], validate=True)
            except ValueError:
                raise ValueError("bad image data")
            ext = next((e for magic, e in IMAGE_MAGIC.items() if data.startswith(magic)), None)
            if not ext or len(data) > MAX_IMAGE:
                raise ValueError(f"{a.get('name')}: PNG, JPEG, GIF or WebP up to 5 MB")
            name, record = safe_name(Path(str(a.get("name") or "image")).stem, "image") + ext, {}
        elif kind == "url":
            url = str(a.get("url", ""))
            title, text = fetch_page(url)
            data = f"{url}\n\n{text}".encode("utf-8")
            name, kind, record = safe_name(title, "page")[:50] + ".txt", "page", {"url": url}
        else:
            raise ValueError("bad attachment kind")
        path = target / f"{stamp}-{i + 1}-{name}"
        path.write_bytes(data)
        out.append(dict(record, name=name, kind=kind, file=f"attachments/{path.name}", size=len(data)))
    return out


# --- one discussion ---------------------------------------------------------------------------------------
def title_of(topic: str) -> str:
    for line in topic.splitlines():
        line = line.strip().lstrip("#").strip()
        if line:
            return line[:80] + ("…" if len(line) > 80 else "")
    return "Chat"


def clean_agents(raw, base: dict | None = None, members=None) -> dict:
    ids = list(members or all_agent_ids())
    out = json.loads(json.dumps(base or {}))
    for who in ids:
        out.setdefault(who, agent_defaults(who))
    if isinstance(raw, dict):
        for who in ids:
            if not isinstance(raw.get(who), dict):
                continue
            for key in ("model", "effort"):
                if key in raw[who]:
                    value = str(raw[who][key] or "").strip()
                    if value == "" or SAFE_VALUE.match(value):
                        out[who][key] = value
    return out


def clean_members(raw) -> list[str]:
    known = all_agent_ids()
    members = [m for m in (raw if isinstance(raw, list) else []) if m in known]
    return list(dict.fromkeys(members)) or ["claude", "codex"]


class Chat:
    """One discussion: its state file, its turn loop and the running agent processes."""

    def __init__(self, folder: Path, project: Path, state: dict, on_change=None):
        self.dir, self.project, self.state = folder, project, state
        self.json_path, self.md_path = folder / "chat.json", folder / "transcript.md"
        self.lock = threading.Condition()
        self.on_change = on_change or (lambda: None)
        self.paused = True
        self.stopped = False
        self.busy: list[str] = []
        self.live: dict[str, dict] = {}
        self.extras: dict[str, dict] = {}
        self.run = 0
        self.passes = 0
        self.procs: dict[str, subprocess.Popen] = {}
        self.summary_by: str | None = None
        self.pause_after_summary = False
        self.thread: threading.Thread | None = None
        for key, value in (("members", ["claude", "codex"]), ("mode", "discuss"), ("phase", "discuss"),
                           ("web", False), ("brief", False), ("queue", []), ("pins", []), ("usage", {}),
                           ("seen", {}), ("sessions", {}), ("agents", {})):
            state.setdefault(key, json.loads(json.dumps(value)))
        for who in state["members"]:
            state["seen"].setdefault(who, 0)

    @property
    def proc(self) -> subprocess.Popen | None:  # the first running process (kept for simple callers)
        return next(iter(self.procs.values()), None)

    @property
    def lang(self) -> str:
        return self.state.get("lang", "en")

    @property
    def members(self) -> list[str]:
        return self.state["members"]

    @classmethod
    def create(cls, folder: Path, project: Path, topic: str, *, lang: str, first: str, max_run: int,
               agents: dict, members=None, mode: str = "discuss", web: bool = False, brief: bool = False,
               attachments=None, on_change=None) -> "Chat":
        folder.mkdir(parents=True, exist_ok=True)
        members = clean_members(members)
        if first in members:  # the first speaker leads the order
            members = members[members.index(first):] + members[:members.index(first)]
        now = time.time()
        mode = mode if mode in MODES else "discuss"
        state = {"format": 2, "id": folder.name, "title": title_of(topic), "created": now, "updated": now,
                 "lang": lang, "first": members[0], "next": members[0], "max_run": max_run,
                 "members": members, "mode": mode, "phase": "blind" if mode == "blind" else "discuss",
                 "web": bool(web), "brief": bool(brief), "agents": clean_agents(agents, members=members),
                 "sessions": {}, "seen": {a: 0 for a in members}, "usage": {}, "messages": [], "queue": [], "pins": []}
        chat = cls(folder, project, state, on_change)
        chat.paused = False
        files = save_attachments(folder, attachments)
        chat.add("owner", topic, attachments=files)
        if mode == "ask":
            state["ask_round"] = True
        return chat

    @classmethod
    def load(cls, folder: Path, project: Path, on_change=None) -> "Chat":
        state = json.loads((folder / "chat.json").read_text(encoding="utf-8"))
        return cls(folder, project, state, on_change)

    def start(self) -> None:
        self.thread = threading.Thread(target=self.loop, daemon=True, name=f"chat-{self.dir.name}")
        self.thread.start()

    # --- state -----------------------------------------------------------------------------------------
    def add(self, who: str, text: str, key: str | None = None, args: dict | None = None, **extra) -> dict:
        with self.lock:
            msgs = self.state["messages"]
            msg = {"id": len(msgs), "who": who, "text": text.strip(), "t": time.time()}
            if key:
                msg["key"], msg["args"] = key, args or {}
            msg.update({k: v for k, v in extra.items() if v})
            msgs.append(msg)
            self.save()
            self.lock.notify_all()
        self.on_change()
        return msg

    def system(self, key: str, **args) -> None:
        self.add("system", tr(self.lang, key, **args), key, args)

    def name(self, who: str) -> str:
        return agent_name(who, self.lang)

    def save(self) -> None:
        self.state["updated"] = time.time()
        write_json(self.json_path, self.state)
        lines = [f"# {self.state['title']}", "", f"_{tr(self.lang, 'project')}: {self.project.name}_", ""]
        for m in self.state["messages"]:
            stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(m["t"]))
            mark = " (superseded)" if m.get("superseded") else " (summary)" if m.get("kind") == "summary" else ""
            lines += [f"## {self.name(m['who'])} — {stamp}{mark}", "", m["text"], ""]
            for a in m.get("attachments") or []:
                lines += [f"- {tr(self.lang, 'attachment')}: [{a['name']}]({a['file']})", ""]
        tmp = self.md_path.with_name(self.md_path.name + ".tmp")
        tmp.write_text("\n".join(lines), encoding="utf-8", newline="\n")
        os.replace(tmp, self.md_path)

    def status(self) -> str:
        if self.stopped or not (self.thread and self.thread.is_alive()):
            return "idle"
        if self.busy:
            return "busy"
        if self.summary_by or self.state.get("queue"):
            return "running"
        if self.paused or self.run >= self.max_run:
            return "paused"
        if self.state["mode"] == "ask" and not self.state.get("ask_round"):
            return "paused"
        return "running"

    @property
    def max_run(self) -> int:
        return int(self.state.get("max_run") or CFG.get("max_run", 10))

    def set_usage(self, who: str, usage: dict) -> None:
        with self.lock:
            self.state["usage"][who] = {k: v for k, v in usage.items() if v is not None}

    # --- owner controls --------------------------------------------------------------------------------
    def addressed(self, text: str) -> list[str]:
        names = {who: {who.lower(), self.name(who).lower()} for who in self.members}
        found = []
        for token in re.findall(r"(?<![\w@])@([\w-]+)", text[:400]):
            for who, keys in names.items():
                if token.lower() in keys and who not in found:
                    found.append(who)
        return found

    def owner_says(self, text: str, attachments=None) -> None:
        files = save_attachments(self.dir, attachments)
        targets = self.addressed(text)
        self.add("owner", text, attachments=files, addressed=targets)
        with self.lock:
            self.run, self.passes = 0, 0
            if targets:  # only the addressed answer, then the chat waits for the user
                self.state["queue"] += [{"who": w, "kind": "turn"} for w in targets]
                self.paused = True
            else:
                self.paused = False
                if self.state["mode"] == "ask":
                    self.state["ask_round"] = True
            self.save()
            self.lock.notify_all()
        self.on_change()

    def set_paused(self, value: bool) -> None:
        with self.lock:
            self.paused = value
            if not value:
                self.run, self.passes = 0, 0
            self.lock.notify_all()
        self.on_change()

    def ask(self, who: str) -> None:
        if who not in self.members:
            raise ValueError("not a participant of this chat")
        with self.lock:
            self.state["queue"].append({"who": who, "kind": "turn"})
            self.save()
            self.lock.notify_all()
        self.on_change()

    def redo(self, mid: int) -> None:
        with self.lock:
            msgs = self.state["messages"]
            if not 0 <= mid < len(msgs) or msgs[mid]["who"] not in self.members or msgs[mid].get("superseded"):
                raise ValueError("this message cannot be answered again")
            msgs[mid]["superseded"] = True
            self.state["queue"].append({"who": msgs[mid]["who"], "kind": "redo"})
            self.save()
            self.lock.notify_all()
        self.on_change()

    def summarize(self, who: str | None = None, pause_after: bool = True) -> None:
        with self.lock:
            self.summary_by = who if who in self.members else self.members[0]
            self.pause_after_summary = pause_after
            self.lock.notify_all()
        self.on_change()

    def toggle_pin(self, mid: int) -> None:
        with self.lock:
            pins = self.state["pins"]
            if mid in pins:
                pins.remove(mid)
            elif 0 <= mid < len(self.state["messages"]):
                pins.append(mid)
            self.save()
        self.on_change()

    def update(self, agents=None, max_run=None, mode=None, web=None, brief=None) -> None:
        with self.lock:
            if agents is not None:
                self.state["agents"] = clean_agents(agents, self.state.get("agents"), self.members)
            if max_run:
                self.state["max_run"] = max(1, min(100, int(max_run)))
            if mode in MODES and mode != self.state["mode"]:
                self.state["mode"] = mode
                self.state["phase"] = "discuss"
                self.state["ask_round"] = False
            if web is not None:
                self.state["web"] = bool(web)
            if brief is not None:
                self.state["brief"] = bool(brief)
            self.save()
            self.lock.notify_all()
        self.on_change()

    def stop(self) -> None:
        with self.lock:
            if self.stopped:
                return
            self.stopped = True
            procs = list(self.procs.values())
            self.lock.notify_all()
        for proc in procs:
            kill_tree(proc)
        self.system("stopped")

    # --- turns -----------------------------------------------------------------------------------------
    def has_work(self) -> bool:
        if self.summary_by or self.state["queue"]:
            return True
        if self.paused:
            return False
        if self.state["mode"] == "ask":
            return bool(self.state.get("ask_round"))
        if self.run >= self.max_run:
            self.paused = True
            self.system("auto_pause", n=self.max_run)  # the lock is re-entrant
            return False
        return True

    def plan(self) -> list[dict]:
        """The next turn(s), chosen under the lock. Several turns run at the same time."""
        upto = len(self.state["messages"])
        if self.summary_by:
            who, self.summary_by = self.summary_by, None
            return [self.turn(who, "summary", upto)]
        if self.state["queue"]:
            item = self.state["queue"].pop(0)
            if item.get("who") not in self.members:
                return []
            return [self.turn(item["who"], item.get("kind", "turn"), upto)]
        mode = self.state["mode"]
        if mode == "ask" or (mode == "blind" and self.state.get("phase") == "blind"):
            self.state["ask_round"] = False
            if mode == "blind":
                self.state["phase"] = "discuss"
            ready = [w for w in self.members if not self.skip_limited(w)]
            if not ready:
                self.paused = True
                self.system("all_limited")
            return [self.turn(w, "independent", upto) for w in ready]
        for _ in range(len(self.members)):
            who = self.state["next"] if self.state["next"] in self.members else self.members[0]
            if not self.skip_limited(who):
                return [self.turn(who, "turn", upto)]
            self.state["next"] = self.after(who)
        self.paused = True
        self.system("all_limited")
        return []

    def skip_limited(self, who: str) -> bool:
        if limited(who):
            self.system("limit", who=self.name(who), n=limit_of(who))
            return True
        return False

    def after(self, who: str) -> str:
        members = self.members
        return members[(members.index(who) + 1) % len(members)] if who in members else members[0]

    def turn(self, who: str, kind: str, upto: int) -> dict:
        msgs = self.state["messages"][:upto]
        has_session = who in BUILTIN and bool(self.state["sessions"].get(who))
        seen = self.state["seen"].get(who, 0) if has_session or who in BUILTIN else 0
        if who in BUILTIN:
            base = [m for m in msgs[seen:] if m["who"] != who]
        else:  # a CLI without sessions gets the whole chat every time
            base = list(msgs)
        base = [m for m in base if not m.get("superseded")]
        if kind == "independent" or self.state["mode"] == "ask":
            base = [m for m in base if m["who"] not in self.members or m["who"] == who]
        images = [str((self.dir / a["file"]).resolve()) for m in base for a in m.get("attachments") or []
                  if a.get("kind") == "image"]
        return {"who": who, "kind": kind, "upto": upto, "prompt": self.prompt(who, base, kind), "images": images}

    def render(self, m: dict) -> str:
        parts = [f"[{self.name(m['who'])}]\n{m['text']}"]
        for a in m.get("attachments") or []:
            path = (self.dir / a["file"]).resolve()
            if a.get("kind") == "image":
                parts.append(tr(self.lang, "image", path=path))
            else:
                try:
                    content = path.read_text(encoding="utf-8", errors="replace")[:MAX_TEXT_ATTACHMENT]
                except OSError:
                    content = "(missing)"
                label = tr(self.lang, "page" if a.get("kind") == "page" else "attachment")
                parts.append(f"{label}: {a['name']}\n```\n{content}\n```")
        return "\n\n".join(parts)

    def prompt(self, who: str, fresh: list[dict], kind: str = "turn") -> str:
        lang, name = self.lang, self.name(who)
        extra = EXTRA.get(lang, EXTRA["en"])
        first_turn = who not in BUILTIN or self.state["seen"].get(who, 0) == 0
        head = ""
        if first_turn:  # the first turn of a participant (every turn without a session) carries the rules
            names = ", ".join(self.name(w) for w in self.members)
            head = RULES[lang if lang in RULES else "en"].format(
                mark=OWNER_MARKS.get(lang, OWNER_MARKS["en"]), members=names)
            head += "\n\n" + tr(lang, "you_are", who=name) + "\n\n"
        notes = []
        if kind == "independent":
            notes.append(extra["ask" if self.state["mode"] == "ask" else "blind"])
        elif self.state["mode"] == "blind" and self.state["seen"].get(who, 0) <= self._blind_end():
            notes.append(extra["after_blind"])
        if self.state.get("brief"):
            notes.append(extra["brief"])
        if self.state.get("web"):
            notes.append(extra["web"])
        if kind == "redo":
            notes.append(extra["redo"])
        if kind == "summary":
            notes.append(extra["summary"])
        body = "\n\n".join(self.render(m) for m in fresh) or tr(lang, "none")
        if who not in BUILTIN and len(body) > GENERIC_HISTORY_CHARS:
            body = "…\n" + body[-GENERIC_HISTORY_CHARS:]
        header = tr(lang, "history" if who not in BUILTIN else "header")
        tail = "\n\n" + "\n".join(notes) if notes else ""
        return head + header + "\n\n" + body + tail + "\n\n" + tr(lang, "your_turn", who=name)

    def _blind_end(self) -> int:
        """Index after the blind round: the first message that is not the topic or a blind answer."""
        msgs = self.state["messages"]
        i = 1
        while i < len(msgs) and msgs[i]["who"] in self.members and msgs[i].get("kind") == "blind":
            i += 1
        return i

    def call(self, t: dict) -> tuple[dict, str | None, str | None]:
        who = t["who"]
        self.extras[who] = {"images": t["images"]}
        count_call(who)
        try:
            fn = AGENTS.get(who) or (lambda chat, prompt, w=who: ask_generic(chat, prompt, w))
            return t, fn(self, t["prompt"]), None
        except Exception as error:  # keep the chat alive; the user decides what to do
            return t, None, str(error)[:800]

    def loop(self) -> None:
        while True:
            with self.lock:
                while not self.stopped and not self.has_work():
                    self.lock.wait()
                if self.stopped:
                    return
                turns = self.plan()
                if not turns:
                    continue
                self.busy = [t["who"] for t in turns]
                self.live = {t["who"]: {"text": "", "activity": [], "t": time.time(), "kind": t["kind"]} for t in turns}
            self.on_change()
            if len(turns) == 1:
                results = [self.call(turns[0])]
            else:
                with ThreadPoolExecutor(max_workers=len(turns)) as pool:
                    results = list(pool.map(self.call, turns))
            with self.lock:
                self.busy, self.live = [], {}
                if self.stopped:
                    return
            self.apply(results)

    def apply(self, results: list) -> None:
        failed = False
        for t, reply, error in results:
            who = t["who"]
            if error is not None:
                failed = True
                self.system("failed", who=self.name(who), error=error)
                # an expired sign-in is the usual cause: show the real state next to the participant
                threading.Thread(target=refresh_auth, args=(who, self.on_change), daemon=True).start()
                continue
            with self.lock:
                self.state["seen"][who] = t["upto"]
                if t["kind"] != "summary":
                    self.run += 1
                if t["kind"] in ("turn", "redo"):
                    self.state["next"] = self.after(who)
            kind = {"summary": "summary", "independent": "blind" if self.state["mode"] == "blind" else "answer"}.get(t["kind"])
            self.add(who, reply or "", kind=kind)
            if t["kind"] == "summary":
                (self.dir / "summary.md").write_text(f"# {self.state['title']}\n\n{reply}\n", encoding="utf-8", newline="\n")
        with self.lock:
            replies = [(t, r) for t, r, e in results if e is None]
            if failed or any(has_owner_mark(r or "") for _, r in replies):
                self.paused = True
            if any(t["kind"] == "summary" for t, _ in replies) and self.pause_after_summary:
                self.paused = True
            if replies and all(PASS_RE.match((r or "").strip()) for _, r in replies):
                self.passes += len(replies)
            elif replies:
                self.passes = 0
            if self.passes >= len(self.members) and self.state["mode"] != "ask":
                self.passes = 0
                self.paused = True
                self.system("no_progress")
            if self.state["mode"] != "ask" and not self.paused and self.everyone_agreed():
                self.system("agreed")
                self.summary_by, self.pause_after_summary = self.members[0], True
            self.save()
            self.lock.notify_all()
        self.on_change()

    def everyone_agreed(self) -> bool:
        """Every participant's latest reply since the user's last message ends with AGREED."""
        latest: dict[str, dict] = {}
        for m in reversed(self.state["messages"]):
            if m["who"] == "owner" or m.get("kind") == "summary":
                break
            if m["who"] in self.members and not m.get("superseded"):
                latest.setdefault(m["who"], m)
        return len(latest) == len(self.members) and all(AGREED_RE.search(m["text"]) for m in latest.values())

    def view(self, since: int) -> dict:
        with self.lock:
            return {"title": self.state["title"], "lang": self.lang, "status": self.status(),
                    "busy": list(self.busy), "next": self.state["next"], "run": self.run, "max_run": self.max_run,
                    "members": list(self.members), "mode": self.state["mode"], "phase": self.state.get("phase"),
                    "web": self.state.get("web"), "brief": self.state.get("brief"), "pins": list(self.state["pins"]),
                    "names": {w: self.name(w) for w in self.members},
                    "agents": self.state.get("agents", {}), "usage": self.state.get("usage", {}),
                    "live": json.loads(json.dumps(self.live)), "summary": (self.dir / "summary.md").exists(),
                    "summary_pending": bool(self.summary_by), "queue": [q["who"] for q in self.state["queue"]],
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


def run(chat: Chat, cmd: list[str], prompt: str, who: str | None = None, on_line=None,
        cwd: Path | None = None) -> subprocess.CompletedProcess:
    """Run one CLI call: prompt on stdin, stdout read line by line (for live activity), killed on stop or timeout."""
    key = who or f"p{id(cmd)}"
    proc = subprocess.Popen(cmd, cwd=cwd or chat.project, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                            creationflags=NO_WINDOW, start_new_session=not IS_WIN)
    with chat.lock:
        chat.procs[key] = proc
        stopped = chat.stopped
    if stopped:
        kill_tree(proc)
    minutes = CFG.get("turn_timeout_minutes", 25)
    timed_out = threading.Event()
    timer = threading.Timer(minutes * 60, lambda: (timed_out.set(), kill_tree(proc)))
    timer.daemon = True
    timer.start()
    err: list[str] = []
    err_thread = threading.Thread(target=lambda: err.extend(proc.stderr), daemon=True)
    err_thread.start()

    def feed() -> None:
        try:
            proc.stdin.write(prompt)
            proc.stdin.close()
        except (OSError, ValueError):
            pass

    threading.Thread(target=feed, daemon=True).start()
    out: list[str] = []
    try:
        for line in proc.stdout:
            out.append(line)
            if on_line:
                try:
                    on_line(line.strip())
                except (ValueError, KeyError, TypeError, AttributeError):
                    pass
        proc.wait()
    finally:
        timer.cancel()
        err_thread.join(5)
        for pipe in (proc.stdout, proc.stderr, proc.stdin):
            try:
                pipe.close()
            except OSError:
                pass
        with chat.lock:
            chat.procs.pop(key, None)
    if timed_out.is_set():
        raise RuntimeError(tr(chat.lang, "timeout", n=minutes))
    if chat.stopped:
        raise RuntimeError("stopped")
    return subprocess.CompletedProcess(cmd, proc.returncode, "".join(out), "".join(err))


READ_TOOLS = "Read Grep Glob Bash(git log:*) Bash(git show:*) Bash(git diff:*) Bash(git status:*)"


def live_of(chat: Chat, who: str) -> dict:
    return chat.live.get(who) or {}


def ask_claude(chat: Chat, prompt: str) -> str:
    agent = chat.state["agents"].get("claude", {})
    tools = READ_TOOLS + (" WebSearch WebFetch" if chat.state.get("web") else "")
    cmd = [agent_exe("claude"), "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
           "--permission-mode", "dontAsk", "--allowedTools", tools,
           "--disallowedTools", "Edit Write NotebookEdit"]
    if agent.get("model"):
        cmd += ["--model", agent["model"]]
    if agent.get("effort"):
        cmd += ["--effort", agent["effort"]]
    if chat.state["sessions"].get("claude"):
        cmd += ["--resume", chat.state["sessions"]["claude"]]
    done = run(chat, cmd, prompt, "claude", lambda line: claude_line(live_of(chat, "claude"), line))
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
    handle, name = tempfile.mkstemp(prefix="tablerond-codex-", suffix=".txt")
    os.close(handle)  # Windows: Codex must be able to write it and we must be able to delete it
    out = Path(name)
    try:
        agent = chat.state["agents"].get("codex", {})
        common = ["--json", "--skip-git-repo-check", "-o", str(out)]
        if agent.get("model"):
            common += ["-m", agent["model"]]
        if agent.get("effort"):
            common += ["-c", f"model_reasoning_effort={agent['effort']}"]
        for image in (chat.extras.get("codex") or {}).get("images", [])[:8]:
            common.append(f"--image={image}")  # one value per flag: the option takes several
        thread = chat.state["sessions"].get("codex")
        exe = agent_exe("codex")
        top = [exe] + (["--search"] if chat.state.get("web") else [])
        if thread:
            cmd = [*top, "exec", "resume", thread, *common, "-c", 'sandbox_mode="read-only"', "-"]
        else:
            cmd = [*top, "exec", *common, "-s", "read-only", "-"]
        done = run(chat, cmd, prompt, "codex", lambda line: codex_line(live_of(chat, "codex"), line))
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


ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def dig(data, path: str):
    for part in path.split("."):
        data = data.get(part) if isinstance(data, dict) else None
    return data


def ask_generic(chat: Chat, prompt: str, who: str) -> str:
    """A CLI added in settings: one prompt in, one answer out, no session (it gets the whole chat each time)."""
    spec = custom_spec(who)
    if not spec:
        raise RuntimeError(f"{who}: unknown participant")
    agent = chat.state["agents"].get(who, {})
    cmd = [agent_exe(who)] + list(spec["argv"][1:])
    if spec.get("model_flag") and agent.get("model"):
        cmd += [spec["model_flag"], agent["model"]]
    if spec.get("effort_flag") and agent.get("effort"):
        cmd += [spec["effort_flag"], agent["effort"]]
    stdin = prompt
    if spec.get("prompt") == "arg":
        cmd, stdin = cmd + [prompt], ""
    output = str(spec.get("output") or "text")

    def on_line(line: str) -> None:
        live = live_of(chat, who)
        if output == "text":
            live["text"] = (live.get("text", "") + ANSI_RE.sub("", line) + "\n")[-20000:]

    done = run(chat, cmd, stdin, who, on_line)
    text = ANSI_RE.sub("", done.stdout).strip()
    if output.startswith("json:") and text:
        try:
            text = str(dig(json.loads(text[text.index("{"):]), output[5:]) or "").strip()
        except ValueError:
            text = ""
    if not text:
        raise RuntimeError((done.stderr or f"no answer, exit code {done.returncode}")[-800:])
    return text


AGENTS = {"claude": ask_claude, "codex": ask_codex}


def demo_agent(who: str):
    """Stand-in participant for --demo: tries the page without calling models or spending quota."""
    def answer(chat: Chat, prompt: str) -> str:
        n = sum(1 for m in chat.state["messages"] if m["who"] == who) + 1
        live = live_of(chat, who)
        for step in ("Read: README.md", "Grep: TODO", "$ git log --oneline -5"):
            add_activity(live, step)
            run(chat, [sys.executable, "-c", "import time; time.sleep(0.6)"], "", who)
        reply = (f"**{who} — demo reply {n}.**\n\n- Read `README.md`, lines 1-20\n- Proposal: keep it simple\n\n"
                 f"DECISION: keep the page dependency-free\n\n| Point | Status |\n| --- | --- |\n| Scope | agreed |\n\n"
                 f"```python\nprint('demo')\n```")
        for i in range(0, len(reply), 40):
            live["text"] = reply[:i]
            time.sleep(0.05)
        chat.set_usage(who, {"model": "demo", "used": 12000 * n, "window": 200000 if who == "claude" else 272000})
        QUOTAS[who] = {"windows": [{"name": "five_hour", "minutes": 300, "used": 10.0 + n, "resets_at": time.time() + 7200},
                                   {"name": "seven_day", "minutes": 10080, "used": 40.0 + n, "resets_at": time.time() + 400000}],
                       "updated": time.time()}
        return reply
    return answer


# --- self-test of a participant ------------------------------------------------------------------------------
def test_agent(who: str) -> dict:
    """One short real call in an empty folder: proves the CLI answers. Uses a little quota."""
    if who not in all_agent_ids():
        raise ValueError("unknown participant")
    with tempfile.TemporaryDirectory(prefix="tablerond-test-") as tmp:
        folder = Path(tmp)
        cheap = {"claude": {"model": "haiku", "effort": "low"}, "codex": {"model": "", "effort": "low"}}
        state = {"title": "test", "lang": "en", "members": [who], "agents": {who: cheap.get(who, agent_defaults(who))},
                 "sessions": {}, "messages": [], "seen": {who: 0}}
        chat = Chat(folder, folder, state)
        chat.live[who] = {"text": "", "activity": []}
        started = time.time()
        fn = AGENTS.get(who) or (lambda c, p: ask_generic(c, p, who))
        try:
            reply = fn(chat, "Reply with exactly one word: OK")
        except Exception as error:
            return {"ok": False, "error": str(error)[:500], "seconds": round(time.time() - started, 1)}
    ok = "ok" in reply.lower()
    spec = custom_spec(who)
    if spec and ok:
        spec["verified"] = True
        save_settings()
        with STATE_LOCK:
            AGENT_INFO.setdefault(who, {})["verified"] = True
    return {"ok": ok, "reply": reply[:200], "seconds": round(time.time() - started, 1)}


def add_custom_agent(data: dict) -> dict:
    name = str(data.get("name", "")).strip()[:30]
    argv = split_command(str(data.get("command", "")))
    if not name or not argv:
        raise ValueError("name and command are required")
    if argv[0].startswith("-"):
        raise ValueError("the command must start with a program")
    base = re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")[:20] or "cli"
    if not base[0].isalpha():
        base = "x" + base
    ident, n = base, 2
    while ident in all_agent_ids():
        ident, n = f"{base}-{n}", n + 1
    flags = {}
    for key in ("model_flag", "effort_flag"):
        value = str(data.get(key) or "").strip()
        if value and not re.fullmatch(r"-{1,2}[A-Za-z][\w-]{0,30}", value):
            raise ValueError(f"{key}: a flag like -m or --model")
        flags[key] = value
    output = str(data.get("output") or "text")
    if output != "text" and not re.fullmatch(r"json:[\w.]{1,60}", output):
        raise ValueError("output: text or json:<field>")
    spec = {"id": ident, "name": name, "argv": argv, "prompt": "arg" if data.get("prompt") == "arg" else "stdin",
            "output": output, **flags, "verified": False}
    CFG.setdefault("custom_agents", []).append(spec)
    save_settings()
    return spec


def remove_custom_agent(ident: str) -> None:
    CFG["custom_agents"] = [a for a in CFG.get("custom_agents", []) if a.get("id") != ident]
    CFG.get("custom_defaults", {}).pop(ident, None)
    save_settings()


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
        return self.project(pid) / CFG.get("chat_dir", ".tablerond")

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
                              "updated": state.get("updated") or mtime, "count": len(state.get("messages", [])),
                              "mode": state.get("mode", "discuss")})
            self.summaries[key] = cached
        return dict(cached[1], status=live.status() if live else "idle", busy=list(live.busy) if live else [])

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

    def search(self, query: str, pid: str | None = None, limit: int = 60) -> list[dict]:
        words = [w for w in query.lower().split() if w][:8]
        if not words:
            return []
        hits = []
        for p in self.projects():
            if pid and p["id"] != pid:
                continue
            try:
                folders = [d for d in self.chats_dir(p["id"]).iterdir() if (d / "chat.json").is_file()]
            except OSError:
                continue
            for folder in folders:
                try:
                    state = json.loads((folder / "chat.json").read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                for m in state.get("messages", []):
                    low = m.get("text", "").lower()
                    if all(w in low for w in words):
                        at = low.find(words[0])
                        snippet = m["text"][max(0, at - 60):at + 140].replace("\n", " ")
                        hits.append({"key": f"{p['id']}/{folder.name}", "title": state.get("title"), "project": p["name"],
                                     "id": m["id"], "who": m["who"], "t": m.get("t"), "snippet": snippet})
        hits.sort(key=lambda h: h["t"] or 0, reverse=True)
        return hits[:limit]

    # --- chats -------------------------------------------------------------------------------------------
    def split(self, key: str) -> tuple[str, str, Path]:
        pid, _, cid = str(key).partition("/")
        if not re.fullmatch(r"[0-9a-f]{10}", pid) or not re.fullmatch(r"[\w\-]{1,64}", cid):
            raise KeyError("bad chat key")
        folder = self.chats_dir(pid) / cid
        return pid, cid, folder

    def new_chat(self, pid: str, topic: str, *, lang: str = "en", first: str = "claude", max_run: int | None = None,
                 agents=None, members=None, mode: str = "discuss", web: bool = False, brief: bool = False,
                 attachments=None) -> Chat:
        folder_root = self.chats_dir(pid)
        members = clean_members(members)
        if mode in ("discuss", "blind") and len(members) < 2:
            raise ValueError("a discussion needs at least two participants")
        with self.lock:
            base = name = time.strftime("%Y%m%d-%H%M%S")
            n = 1
            while (folder_root / name).exists():  # a new chat never reuses a saved one
                n += 1
                name = f"{base}-{n}"
            chat = Chat.create(folder_root / name, self.project(pid), topic,
                               lang=lang if lang in RULES else "en", first=first,
                               max_run=max(1, min(100, int(max_run or CFG.get("max_run", 10)))),
                               agents=agents, members=members, mode=mode, web=web, brief=brief,
                               attachments=attachments, on_change=self.touch)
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

    def say(self, key: str, text: str, attachments=None) -> None:
        self.active(key).owner_says(text, attachments)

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
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".gif": "image/gif", ".webp": "image/webp"}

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
        agents[who]["name"] = agent_name(who)
        agents[who]["limit"] = limit_of(who)
        agents[who]["calls_today"] = calls_today(who)
    return {"version": VERSION, "lang": system_language(), "platform": sys.platform, "data": str(SETTINGS_PATH or ""),
            "agents": agents, "order": all_agent_ids(), "scanning": not DETECTED.is_set(), "gemini": GEMINI_PRESET,
            "defaults": {"first": CFG.get("first", "claude"), "max_run": CFG.get("max_run", 10),
                         "chat_dir": CFG.get("chat_dir", ".tablerond"), "mode": CFG.get("mode", "discuss"),
                         "members": clean_members(CFG.get("members")), "web": bool(CFG.get("web")),
                         "brief": bool(CFG.get("brief")),
                         "agents": {a: agent_defaults(a) for a in all_agent_ids()}}}


def serve(room: Room, port: int, host: str = "127.0.0.1") -> ThreadingHTTPServer:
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
                self.send_header("Content-Security-Policy", "default-src 'self'; img-src 'self' data: blob:; "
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
                        ids = all_agent_ids()
                        out = {"rev": room.rev, "agents_rev": AGENTS_REV[0], "quotas": {a: QUOTAS.get(a) for a in ids},
                               "scanning": not DETECTED.is_set(),
                               "auth": {a: (AGENT_INFO.get(a) or {}).get("auth") for a in ids},
                               "logins": {a: login_view(a) for a in BUILTIN}}
                    if q.get("chat"):
                        chat = room.peek(q["chat"])
                        out["chat"] = chat.view(int(q.get("since") or 0))
                    return self.send_json(out)
                if url.path == "/api/search":
                    return self.send_json({"hits": room.search(q.get("q", ""), q.get("project") or None)})
                if url.path == "/api/export":
                    chat = room.peek(q.get("chat", ""))
                    fmt = q.get("fmt", "md")
                    files = {"md": (chat.md_path, "text/markdown; charset=utf-8"),
                             "json": (chat.json_path, "application/json"),
                             "summary": (chat.dir / "summary.md", "text/markdown; charset=utf-8")}
                    path, kind = files.get(fmt, files["md"])
                    name = f"{chat.dir.name}-{path.name}"
                    return self.reply(200, path.read_bytes(), kind,
                                      {"Content-Disposition": f"attachment; filename=\"{name}\"; filename*=UTF-8''{quote(name)}"})
                if url.path == "/api/file":  # an attached image, for the page
                    chat = room.peek(q.get("chat", ""))
                    rel = q.get("f", "")
                    target = (chat.dir / rel).resolve()
                    if not rel.startswith("attachments/") or chat.dir.resolve() not in target.parents:
                        raise KeyError("bad file")
                    kind = IMAGE_TYPES.get(target.suffix.lower(), "text/plain; charset=utf-8")
                    return self.reply(200, target.read_bytes(), kind)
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
                if size > 48_000_000:
                    raise ValueError("request too large")
                data = json.loads(self.rfile.read(size) or b"{}")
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
                return {"path": pick_folder(str(data.get("title") or "Tablerond"))}
            if path == "/api/rescan":
                threading.Thread(target=detect_all, args=(room.touch,), daemon=True).start()
                return {}
            if path.startswith("/api/auth/"):
                who = str(data.get("agent", ""))
                if who not in BUILTIN:
                    raise ValueError("unknown agent")
                if path == "/api/auth/login":
                    return {"login": start_login(who, room.touch)}
                if path == "/api/auth/input":
                    return login_input(who, str(data.get("text", ""))[:2000])
                if path == "/api/auth/cancel":
                    return cancel_login(who)
                if path == "/api/auth/check":
                    return refresh_auth(who, room.touch)
            if path == "/api/agents/test":
                return test_agent(str(data.get("agent", "")))
            if path == "/api/agents/custom":
                if data.get("op") == "remove":
                    remove_custom_agent(str(data.get("id", "")))
                else:
                    add_custom_agent(data)
                threading.Thread(target=detect_all, args=(room.touch,), daemon=True).start()
                return {}
            if path == "/api/agents/limit":
                who = str(data.get("agent", ""))
                if who not in all_agent_ids():
                    raise ValueError("unknown agent")
                CFG.setdefault("daily_limits", {})[who] = max(0, min(10000, int(data.get("limit") or 0)))
                save_settings()
                return {}
            if path == "/api/defaults":
                if "agents" in data:
                    agents = clean_agents(data["agents"], {a: agent_defaults(a) for a in all_agent_ids()})
                    for who, values in agents.items():
                        if who in BUILTIN:
                            CFG[who].update(values)
                        else:
                            CFG.setdefault("custom_defaults", {})[who] = values
                if data.get("first") in all_agent_ids():
                    CFG["first"] = data["first"]
                if data.get("max_run"):
                    CFG["max_run"] = max(1, min(100, int(data["max_run"])))
                if data.get("mode") in MODES:
                    CFG["mode"] = data["mode"]
                if "members" in data:
                    CFG["members"] = clean_members(data["members"])
                for flag in ("web", "brief"):
                    if flag in data:
                        CFG[flag] = bool(data[flag])
                save_settings()
                return {}
            if path == "/api/chats/new":
                topic = str(data.get("topic", "")).strip()
                if not topic:
                    raise ValueError("empty topic")
                chat = room.new_chat(str(data.get("project", "")), topic, lang=str(data.get("lang") or "en"),
                                     first=str(data.get("first") or CFG.get("first", "claude")),
                                     max_run=data.get("max_run"), agents=data.get("agents"),
                                     members=data.get("members"), mode=str(data.get("mode") or "discuss"),
                                     web=bool(data.get("web")), brief=bool(data.get("brief")),
                                     attachments=data.get("attachments"))
                return {"chat": f"{data['project']}/{chat.dir.name}"}
            if path == "/api/chat/say":
                text = str(data.get("text", "")).strip()
                if not text and not data.get("attachments"):
                    raise ValueError("empty message")
                return room.say(key, text, data.get("attachments"))
            if path == "/api/chat/pause":
                chat = room.chats.get(key)
                return chat.set_paused(True) if chat and not chat.stopped else None
            if path == "/api/chat/resume":
                return room.active(key).set_paused(False)
            if path == "/api/chat/stop":
                return room.stop(key)
            if path == "/api/chat/ask":
                return room.active(key).ask(str(data.get("agent", "")))
            if path == "/api/chat/redo":
                return room.active(key).redo(int(data.get("id", -1)))
            if path == "/api/chat/summary":
                return room.active(key).summarize(str(data.get("agent") or "") or None)
            if path == "/api/chat/pin":
                return room.peek(key).toggle_pin(int(data.get("id", -1)))
            if path == "/api/chat/settings":
                # a live chat applies it from the next reply; a saved one keeps it in its file
                return room.peek(key).update(data.get("agents"), data.get("max_run"), data.get("mode"),
                                             data.get("web"), data.get("brief"))
            raise KeyError("unknown action")

    server = ThreadingHTTPServer((host, port), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def already_running(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/meta", timeout=2) as r:
            return "agents" in json.loads(r.read())
    except Exception:
        return False


def main() -> None:
    global SETTINGS_PATH
    parser = argparse.ArgumentParser(description="Tablerond: AI coding CLIs discuss your project, you moderate.")
    parser.add_argument("--data", help="Settings folder (default: ./data next to tablerond.py, or $TABLEROND_HOME)")
    parser.add_argument("--project", help="Add this project folder to the list")
    parser.add_argument("--port", type=int)
    parser.add_argument("--open", action="store_true", help="Open the page in the browser")
    parser.add_argument("--version", action="version", version=f"Tablerond {VERSION}")
    parser.add_argument("--demo", action="store_true", help="Stand-in participants: try the page without using quota")
    args = parser.parse_args()
    SETTINGS_PATH = data_dir(args.data) / "settings.json"
    if args.demo:
        AGENTS.update({who: demo_agent(who) for who in BUILTIN})
    CFG.clear()
    CFG.update(load_settings(SETTINGS_PATH))
    port = args.port or int(CFG.get("port", 8765))
    url = f"http://127.0.0.1:{port}/"
    room = Room()
    if args.project:
        room.add_project(args.project)
    if already_running(port):
        print(f"Tablerond is already running: {url}", flush=True)
        if args.open:
            webbrowser.open(url)
        return
    try:
        serve(room, port)
    except OSError as error:
        raise SystemExit(f"Port {port} is busy ({error}). Use --port or change 'port' in {SETTINGS_PATH}.")
    threading.Thread(target=detect_all, args=(room.touch,), daemon=True).start()
    print(f"Tablerond {VERSION}: {url}  (settings: {SETTINGS_PATH}; Ctrl+C or close this window to stop)", flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        room.stop_all()


if __name__ == "__main__":
    main()
