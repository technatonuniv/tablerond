"""Finding the installed CLIs (every copy is probed, the newest wins), their models and efforts, and their
sign-in state; sign-in itself can be started from the page.
"""
from __future__ import annotations

import json
import os
import re
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from .cli_paths import chosen_path, custom_executable, find_candidates
from . import cli_versions
from .config import BUILTIN, CFG, IS_WIN, NO_WINDOW, SETTINGS_LOCK, save_settings
from .i18n import tr
from .registry import cli_ids, custom_spec
from .procs import kill_tree
from .usage import QUOTAS, codex_home, codex_latest_limits


VERSION_RE = re.compile(r"(\d{1,12})\.(\d{1,12})\.(\d{1,12})(?:[-+][0-9a-zA-Z.+-]+)?")
AGENT_INFO: dict = {a: {"found": False, "scanning": True} for a in BUILTIN}
DETECTED = threading.Event()
STATE_LOCK = threading.Lock()
AGENTS_REV = [0]
_SCAN_LOCK = threading.Lock()


def probe_version(path: Path) -> tuple[int, ...] | None:
    before = cli_versions.stamp(path)
    try:
        done = subprocess.run([str(path), "--version"], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=20, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode:
        return None
    for text in (done.stdout, done.stderr):
        if match := VERSION_RE.search(text or ""):
            probe = cli_versions.Probe(map(int, match.groups()), path, text.strip(), match[0][:101], before)
            return probe if probe.stamp else None
    return None


def pick_latest(paths: list[Path], probe=probe_version) -> tuple[Path | None, tuple | None, list]:
    """Newest version among the copies; on a tie the earlier one (PATH order) wins."""
    if not paths:
        return None, None, []
    with ThreadPoolExecutor(max_workers=min(8, len(paths))) as pool:
        versions = list(pool.map(probe, paths))
    listed = [cli_versions.details(p, v) for p, v in zip(paths, versions)]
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


def detect_agent(who: str, *, override=None) -> dict:
    spec = custom_spec(who)
    if CFG.get("demo"):
        return {"found": True, "scanning": False, "exe": "", "custom": bool(spec), "verified": True,
                "version": "demo", "name": spec["name"] if spec else tr("en", who), "models": [], "efforts": [],
                "has_model": False, "has_effort": False}
    if spec:
        if spec.get("prompt", "stdin") != "stdin":
            return {"found": False, "scanning": False, "exe": "", "custom": True, "needs_stdin": True,
                    "name": spec.get("name") or who, "models": [], "efforts": []}
        first = spec["argv"][0] if override is None else override
        exe = custom_executable(first)
        version = probe_version(Path(exe)) if exe else None
        signature = cli_versions.stamp(Path(exe)) if exe else ""
        verified = bool(signature and spec.get("verified") and signature == spec.get("verified_stamp"))
        return {"found": bool(exe), "scanning": False, "exe": exe or "", "custom": True, "stamp": signature,
                "manual": Path(first).is_absolute(), "verified": verified,
                "version": getattr(version, "label", None), "candidates": [cli_versions.details(exe, version)] if exe else [],
                "name": spec.get("name") or who, "models": [], "efforts": [], "has_effort": bool(spec.get("effort_flag")),
                "has_model": bool(spec.get("model_flag")), "command": " ".join([first, *spec["argv"][1:]]),
                "default_model": "", "default_effort": ""}
    if override is None:
        override = (CFG.get(who) or {}).get("exe") or ""
    paths = [Path(os.path.expandvars(os.path.expanduser(override)))] if override else find_candidates(who)
    exe, version, listed = pick_latest(paths)
    # A pinned selection never executes other programs. Reuse earlier probes only for
    # still-discoverable copies with the same filesystem identity, size and timestamps.
    known = (CFG.get(who) or {}).get("copies")
    if override and isinstance(known, dict) and known:
        for path in find_candidates(who):
            signature = cli_versions.stamp(path)
            cached = known.get(signature)
            if (not signature or signature == getattr(version, "stamp", "") or not isinstance(cached, dict)
                    or not cli_versions.order(cached.get("version")) or cached.get("distribution") not in cli_versions.NOTES):
                continue
            listed.append(dict(exe=str(path), stamp=signature, version=cached["version"],
                               distribution=cached["distribution"]))
    info = {"found": bool(exe), "scanning": False, "exe": str(exe or ""), "candidates": listed, "custom": False, "manual": bool(override),
            "verified": True, "name": tr("en", who), "has_effort": True, "has_model": True,
            "stamp": getattr(version, "stamp", ""),
            "version": next((c["version"] for c in listed if c["exe"] == str(exe)), None)}
    if who == "claude":
        info["models"] = [{"id": "opus", "name": "Opus"}, {"id": "sonnet", "name": "Sonnet"},
                          {"id": "haiku", "name": "Haiku"}]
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
    if CFG.get("demo"):
        return
    info = AGENT_INFO.get(who)
    if info and info.get("exe") and who in BUILTIN:
        try:
            status = auth_status(who, agent_exe(who))
        except RuntimeError:
            status = None
        with STATE_LOCK:
            if AGENT_INFO.get(who) is info and not info.get("changed"):
                AGENT_INFO[who] = dict(info, auth=status)
    if on_done:
        on_done()


def start_login(who: str, on_done=None) -> dict:
    if CFG.get("demo"):
        raise ValueError("sign-in is disabled in demo mode")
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


def _full(who: str, *, override=None) -> dict:
    info = detect_agent(who, override=override)
    if info["exe"] and who in BUILTIN:
        info["auth"] = auth_status(who, info["exe"])
    return info


def set_path(who: str, path: str) -> dict:
    """Change one installation for all its seats. Never persist an unverified built-in CLI."""
    if CFG.get("demo") or not isinstance(path, str) or not isinstance(who, str):
        raise ValueError("invalid CLI selection")
    with _SCAN_LOCK:
        spec = custom_spec(who)
        if who not in BUILTIN and (not spec or spec.get("prompt", "stdin") != "stdin"):
            raise ValueError("unknown CLI")
        try:
            target = str(chosen_path(who, path, custom=bool(spec))) if path else ""
        except (ValueError, OSError):
            return {"invalid": True}
        if spec and not target:
            # Remember the original command name even if a different binary is chosen later.
            target = spec.get("auto_command") or Path(spec["argv"][0]).name
        info = _full(who, override=target)
        if path and not info["found"]:
            return {"invalid": True}
        if target and who in BUILTIN:
            with STATE_LOCK:
                previous = AGENT_INFO.get(who, {}).get("candidates", [])
            seen = {c.get("stamp") for c in info["candidates"]}
            info["candidates"].extend(c for c in previous if c["exe"] != target and c.get("stamp")
                                      and c["stamp"] not in seen and c["stamp"] == cli_versions.stamp(Path(c["exe"])))
        with SETTINGS_LOCK:
            if spec and custom_spec(who) is not spec:
                raise ValueError("CLI removed")
            record = spec if spec else CFG[who]
            before = dict(record)
            if spec:
                record.setdefault("auto_command", Path(record["argv"][0]).name)
                record["argv"] = [target, *record["argv"][1:]]
                record["verified"] = info["verified"] = False
                record.pop("verified_stamp", None)
            else:
                record["exe"] = target
                if target:
                    record["copies"] = {c["stamp"]: dict(version=c["version"], distribution=c["distribution"])
                                        for c in info["candidates"] if c.get("stamp") and c.get("distribution")}
                else:
                    record.pop("copies", None)
            try:
                save_settings()
            except Exception:
                record.clear()
                record.update(before)
                raise
        with STATE_LOCK:
            AGENT_INFO[who] = info
            AGENTS_REV[0] += 1
        return {"found": info["found"]}


def detect_all(on_done=None) -> None:
    # A slow startup scan must not overwrite a newer manual choice.
    with _SCAN_LOCK:
        _detect_all(on_done)


def _detect_all(on_done) -> None:
    DETECTED.clear()
    ids = cli_ids()
    with STATE_LOCK:
        for who in ids:
            AGENT_INFO[who] = dict(AGENT_INFO.get(who) or {"found": False}, scanning=True)

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = dict(zip(ids, pool.map(_full, ids)))
    with STATE_LOCK:
        for gone in [k for k in AGENT_INFO if k not in ids]:
            AGENT_INFO.pop(gone)
        AGENT_INFO.update(results)
        for who in ids:
            QUOTAS.setdefault(who, None)
        if not CFG.get("demo") and QUOTAS.get("codex") is None:
            QUOTAS["codex"] = codex_latest_limits()
        AGENTS_REV[0] += 1
    DETECTED.set()
    if on_done:
        on_done()


def agent_exe(who: str) -> str:
    DETECTED.wait(60)
    info = AGENT_INFO.get(who) or {}
    exe = info.get("exe")
    if not exe:
        raise RuntimeError(f"{who} CLI not found")
    if info.get("changed") or ("stamp" in info and
                               (not info["stamp"] or cli_versions.stamp(Path(exe)) != info["stamp"])):
        with STATE_LOCK:
            if AGENT_INFO.get(who) is info:
                info.update(verified=False, auth=None, changed=True)
                AGENTS_REV[0] += 1
        raise RuntimeError(f"{who} CLI changed. Rescan participants before using it.")
    return exe
