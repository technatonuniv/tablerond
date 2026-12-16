"""Open in another client: Codex, Claude Code, Antigravity, Gemini CLI or Gemini Apps (docs/CHAT_EXCHANGE.md §8).

Three distinct results. *Original* opens an exact source conversation that the connected profile still
holds, by its full ID; *branch* forks it where the client supports that; *context* starts a fresh
conversation carrying a reviewed packet. Capabilities come from probing the installed client's own help
text, never from a version guess. The default is an unsent draft: the client opens and the packet waits in a
private file for the owner to paste. A first model request is a separate, explicitly approved, text-only call
whose returned conversation ID is verified before it is opened, and an uncertain send is never repeated.
Every attempt is tracked in `launches`; starting a process proves only an attempt.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import time
import webbrowser

from . import library_continue
from .library_store import Library, Priority, new_id
from .procs import IS_WIN, NO_WINDOW, check_args

DESTINATIONS = {
    "codex": {"connector": "codex", "label": "Codex"},
    "claude": {"connector": "claude", "label": "Claude Code"},
    "antigravity": {"connector": "antigravity", "label": "Antigravity"},
    "gemini": {"connector": "gemini-cli", "label": "Gemini CLI"},
    "gemini-apps": {"connector": "gemini-apps", "label": "Gemini Apps"},
}
GEMINI_APPS = "https://gemini.google.com/app"
NATIVE_ID = re.compile(r"[0-9A-Za-z][0-9A-Za-z_-]{7,127}")
STATES = ("prepared", "approved", "sent", "conversation_verified", "open_requested", "open_verified",
          "cancelled", "failed", "unknown")
FINAL = ("open_verified", "cancelled", "failed")
PACKET_DAYS = 7
HELP_TIMEOUT = 15


# -- capabilities --------------------------------------------------------------------------------------

def _help(argv: list[str]) -> str:
    try:
        check_args(argv)
        done = subprocess.run(argv, capture_output=True, timeout=HELP_TIMEOUT, creationflags=NO_WINDOW,
                              stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError, RuntimeError):
        return ""
    return (done.stdout + done.stderr).decode("utf-8", "replace")


def probe(destination: str, exe: str | None, run=_help) -> dict:
    """What this installed client can do, each with a reason when it cannot."""
    caps = {"installed": bool(exe), "original": False, "branch": False, "send": False, "reason": {}}
    if destination == "gemini-apps":
        caps.update(installed=True, reason={"original": "Takeout exports carry no conversation link",
                                            "branch": "the site has no supported fork",
                                            "send": "sending happens on the site by the owner"})
        return caps
    if not exe:
        caps["reason"] = {k: "client not found" for k in ("original", "branch", "send")}
        return caps
    if destination == "codex":
        resume, fork, run_help = run([exe, "resume", "--help"]), run([exe, "fork", "--help"]), run([exe, "exec", "--help"])
        caps["original"] = "SESSION_ID" in resume or "session" in resume.lower()
        caps["branch"] = "SESSION_ID" in fork or "fork" in fork.lower()
        caps["send"] = "--json" in run_help
    elif destination == "claude":
        text = run([exe, "--help"])
        caps["original"] = "--resume" in text
        caps["branch"] = "--fork-session" in text
        caps["send"] = "--output-format" in text and "--print" in text
    elif destination == "gemini":
        text = run([exe, "--help"])
        caps["original"] = "--resume" in text
    elif destination == "antigravity":
        text = run([exe, "--help"]) + run([exe, "resume", "--help"])
        caps["original"] = "resume" in text.lower()
    for key in ("original", "branch", "send"):
        if not caps[key]:
            caps["reason"][key] = "this installed version does not offer it"
    return caps


def _source(lib: Library, conversation: str, connector: str) -> dict | None:
    """The exact native ID of a conversation from this connector, if its connection still sees it."""
    with lib.read() as conn:
        row = conn.execute(
            "SELECT so.native_id, so.state, c.state, c.profile_ns, so.scope FROM source_objects so JOIN connections c "
            "ON c.id = so.connection_id WHERE so.local_kind = 'conversation' AND so.local_id = ? AND so.kind = 'chat' "
            "AND so.connector = ?", (conversation, connector)).fetchone()
    if not row:
        return None
    return {"native": row[0], "present": row[1] == "present", "connected": row[2] == "connected",
            "profile": row[3], "scope": row[4]}


def options(lib: Library, conversations: list[str], destination: str, caps: dict) -> list[dict]:
    """The three results for this selection and destination, each available or with its reason."""
    if destination not in DESTINATIONS:
        raise ValueError("unknown destination")
    connector = DESTINATIONS[destination]["connector"]
    single = conversations[0] if len(conversations) == 1 else None
    source = _source(lib, single, connector) if single else None
    out = []
    for result in ("original", "branch"):
        reason = None
        if not single:
            reason = "several conversations: continue with context"
        elif source is None:
            reason = "not a conversation of this client: continue with context"
        elif not (source["present"] and source["connected"]):
            reason = "the original is no longer visible to the connected profile"
        elif destination == "gemini" and source["native"].startswith("hash:"):
            reason = "the project of this session is not confirmed"
        elif not NATIVE_ID.fullmatch(source["native"].split("#")[0]) or "#" in source["native"]:
            reason = "this item has no full conversation ID"
        elif not caps.get(result):
            reason = caps.get("reason", {}).get(result, "not supported")
        out.append({"result": result, "available": reason is None, "reason": reason,
                    "native": source["native"] if source and reason is None else None})
    out.append({"result": "context", "available": caps.get("installed", False),
                "reason": None if caps.get("installed") else "client not found", "send": caps.get("send", False)})
    return out


def command(destination: str, result: str, exe: str, native: str | None = None) -> list[str]:
    """The interactive command line; IDs are validated, nothing else from content goes on it."""
    if native is not None and not NATIVE_ID.fullmatch(native):
        raise ValueError("bad conversation ID")
    if result == "context":
        return [exe]
    if destination == "codex":
        return [exe, "resume" if result == "original" else "fork", native]
    if destination == "claude":
        return [exe, "--resume", native] + (["--fork-session"] if result == "branch" else [])
    if destination == "gemini" and result == "original":
        return [exe, "--resume", native]
    if destination == "antigravity" and result == "original":
        return [exe, "resume", native]
    raise ValueError("not supported for this destination")


# -- state tracking ------------------------------------------------------------------------------------

def _step(conn, launch: str, state: str, note: dict | None = None) -> None:
    if state not in STATES:
        raise ValueError("bad state")
    row = conn.execute("SELECT steps FROM launches WHERE id = ?", (launch,)).fetchone()
    steps = json.loads(row[0]) + [{"state": state, "at": time.time(), **(note or {})}]
    conn.execute("UPDATE launches SET state = ?, steps = ?, updated = ? WHERE id = ?",
                 (state, json.dumps(steps), time.time(), launch))


def _packets(lib: Library) -> Path:
    folder = lib.folder / "packets"
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    return folder


def prepare(lib: Library, destination: str, result: str, conversations: list[str], *, packet: dict | None = None,
            native: str | None = None) -> dict:
    """Record a prepared launch; a context packet is written to a private file for manual insertion."""
    if destination not in DESTINATIONS or result not in ("original", "branch", "context"):
        raise ValueError("unknown destination or result")
    packet_file = None
    if result == "context":
        if packet is None:
            raise ValueError("a context launch needs a reviewed packet")
        library_continue.check(packet)
        path = _packets(lib) / f"{secrets.token_hex(8)}.md"
        with open(path, "x", encoding="utf-8", newline="\n") as handle:
            handle.write(library_continue.render(packet))
        packet_file = str(path)
    launch = new_id()

    def op(conn):
        conn.execute("INSERT INTO launches(id, destination, result, conversations, packet, packet_file, native_id, "
                     "state, steps, created, updated) VALUES (?, ?, ?, ?, ?, ?, ?, 'prepared', ?, ?, ?)",
                     (launch, destination, result, json.dumps(conversations), packet and packet["digest"], packet_file,
                      native, json.dumps([{"state": "prepared", "at": time.time()}]), time.time(), time.time()))
    lib.write(op, priority=Priority.HIGH)
    return {"launch": launch, "packet_file": packet_file}


def get(lib: Library, launch: str) -> dict:
    with lib.read() as conn:
        row = conn.execute("SELECT id, destination, result, conversations, packet, packet_file, native_id, state, steps "
                           "FROM launches WHERE id = ?", (launch,)).fetchone()
    if not row:
        raise KeyError("no such launch")
    return {"launch": row[0], "destination": row[1], "result": row[2], "conversations": json.loads(row[3]),
            "packet": row[4], "packet_file": row[5], "native": row[6], "state": row[7], "steps": json.loads(row[8])}


def set_state(lib: Library, launch: str, state: str, **note) -> None:
    lib.write(lambda conn: _step(conn, launch, state, note), priority=Priority.HIGH)


def cancel(lib: Library, launch: str) -> None:
    current = get(lib, launch)
    if current["state"] in ("sent", "unknown", "conversation_verified"):
        raise ValueError("a request was already sent; reconcile it instead")
    set_state(lib, launch, "cancelled")
    _drop_packet(current)


def _drop_packet(current: dict) -> None:
    if current.get("packet_file"):
        Path(current["packet_file"]).unlink(missing_ok=True)


def expire_packets(lib: Library, days: int = PACKET_DAYS) -> int:
    """Remove packet files of finished launches and any older than the expiry."""
    folder, removed, limit = _packets(lib), 0, time.time() - days * 86400
    with lib.read() as conn:
        keep = {r[0] for r in conn.execute("SELECT packet_file FROM launches WHERE packet_file IS NOT NULL AND state "
                                           "NOT IN ('open_verified', 'cancelled', 'failed')")}
    for item in folder.glob("*.md"):
        if str(item) not in keep or item.stat().st_mtime < limit:
            item.unlink(missing_ok=True)
            removed += 1
    return removed


# -- opening -------------------------------------------------------------------------------------------

def terminal(argv: list[str], cwd: Path, *, popen=subprocess.Popen, which=shutil.which, folder: Path | None = None):
    """Open an interactive client in a new terminal window. Returns the attempt, or the command to run by hand
    when this system has no supported terminal."""
    check_args(argv)
    if IS_WIN:
        proc = popen(argv, cwd=str(cwd), creationflags=subprocess.CREATE_NEW_CONSOLE)
        return {"state": "open_requested", "pid": proc.pid}
    if sys.platform == "darwin":
        # Terminal.app opens a .command file in a new window; every argument is shell-quoted.
        script = (folder or cwd) / f"open-{secrets.token_hex(6)}.command"
        script.write_text(f"#!/bin/sh\ncd {shlex.quote(str(cwd))} || exit 1\nrm -f {shlex.quote(str(script))}\n"
                          f"exec {shlex.join(argv)}\n", encoding="utf-8")
        script.chmod(0o700)
        proc = popen(["open", "-a", "Terminal", str(script)])
        return {"state": "open_requested", "pid": proc.pid}
    for name, prefix in (("x-terminal-emulator", ["-e"]), ("gnome-terminal", ["--"]), ("konsole", ["-e"]),
                         ("xfce4-terminal", ["-x"]), ("xterm", ["-e"])):
        found = which(name)
        if found:
            proc = popen([found, *prefix, *argv], cwd=str(cwd), start_new_session=True)
            return {"state": "open_requested", "pid": proc.pid}
    return {"state": "manual", "command": shlex.join(argv), "cwd": str(cwd)}


def open_launch(lib: Library, launch: str, exe: str, cwd: Path, *, opener=terminal, browser=webbrowser.open) -> dict:
    """Open the prepared (or verified) result. Opening again never repeats a paid send."""
    current = get(lib, launch)
    if current["state"] in ("cancelled", "failed"):
        raise ValueError("this launch is closed")
    if current["destination"] == "gemini-apps":
        browser(GEMINI_APPS)
        set_state(lib, launch, "open_requested", how="browser")
        return {"state": "open_requested", "packet_file": current["packet_file"]}
    native = current["native"]
    result = current["result"]
    if current["state"] == "conversation_verified":
        result = "original"  # the new conversation exists: open exactly that one
    argv = command(current["destination"], result, exe, native)
    attempt = opener(argv, cwd, folder=_packets(lib))
    set_state(lib, launch, "open_requested" if attempt["state"] == "open_requested" else "prepared",
              how="terminal" if attempt["state"] == "open_requested" else "manual")
    return {**attempt, "packet_file": current["packet_file"]}


def confirm_open(lib: Library, launch: str) -> None:
    """The owner confirms the client opened the right conversation (focus is not observable from here)."""
    if get(lib, launch)["state"] != "open_requested":
        raise ValueError("nothing was opened yet")
    set_state(lib, launch, "open_verified")
    _drop_packet(get(lib, launch))


# -- approved first send -------------------------------------------------------------------------------

def send_command(destination: str, exe: str) -> list[str]:
    """Isolated, text-only first request; the prompt goes through stdin."""
    if destination == "claude":
        return [exe, "-p", "--output-format", "json", "--setting-sources", "user", "--strict-mcp-config",
                "--permission-mode", "dontAsk", "--tools", ""]
    if destination == "codex":
        return [exe, "exec", "--json", "--skip-git-repo-check", "-s", "read-only", "-"]
    raise ValueError("this destination has no verified first send; use the packet")


def _returned_id(destination: str, stdout: str) -> str | None:
    if destination == "claude":
        try:
            value = json.loads(stdout).get("session_id")
        except (ValueError, AttributeError):
            return None
        return value if isinstance(value, str) else None
    for line in stdout.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if isinstance(event, dict) and event.get("type") == "thread.started" and isinstance(event.get("thread_id"), str):
            return event["thread_id"]
    return None


def send(lib: Library, launch: str, exe: str, cwd: Path, packet: dict, *, approved_digest: str,
         run=subprocess.run, exists=None) -> dict:
    """Make the approved first request. The approval is bound to the packet digest; a launch that already sent
    (or might have) is never sent again. `exists(native)` verifies the returned conversation is persisted."""
    current = get(lib, launch)
    if current["result"] != "context" or current["packet"] != packet["digest"] or approved_digest != packet["digest"]:
        raise ValueError("the approval does not match this packet")
    library_continue.check(packet)
    if library_continue.verify(lib, packet):
        raise ValueError("libraryChanged")
    with lib.read() as conn:
        sent = conn.execute("SELECT id FROM launches WHERE packet = ? AND destination = ? AND (native_id IS NOT NULL "
                            "OR state IN ('sent', 'unknown', 'conversation_verified'))",
                            (packet["digest"], current["destination"])).fetchone()
    if sent:
        raise ValueError("this packet was already sent to this client; reconcile instead of sending again")
    argv = send_command(current["destination"], exe)
    check_args(argv)
    set_state(lib, launch, "approved")
    set_state(lib, launch, "sent")
    try:
        done = run(argv, cwd=str(cwd), input=library_continue.render(packet).encode("utf-8"), capture_output=True,
                   timeout=900, creationflags=NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as exc:
        set_state(lib, launch, "unknown", error=type(exc).__name__)
        return {"state": "unknown"}
    native = _returned_id(current["destination"], done.stdout.decode("utf-8", "replace"))
    if done.returncode != 0 and native is None:
        set_state(lib, launch, "failed", code=done.returncode)
        return {"state": "failed"}
    if native is None or not NATIVE_ID.fullmatch(native) or (exists is not None and not exists(native)):
        set_state(lib, launch, "unknown", reason="no verifiable conversation ID")
        return {"state": "unknown"}
    lib.write(lambda conn: conn.execute("UPDATE launches SET native_id = ? WHERE id = ?", (native, launch)),
              priority=Priority.HIGH)
    set_state(lib, launch, "conversation_verified", native=native)
    _drop_packet(current)
    return {"state": "conversation_verified", "native": native}


def reconcile(lib: Library, launch: str, native: str | None) -> dict:
    """Resolve an uncertain send: the owner (or a refresh) names the created conversation, or none was made."""
    current = get(lib, launch)
    if current["state"] not in ("sent", "unknown"):
        raise ValueError("nothing to reconcile")
    if native is None:
        set_state(lib, launch, "failed", reason="no conversation was created")
        return {"state": "failed"}
    if not NATIVE_ID.fullmatch(native):
        raise ValueError("bad conversation ID")
    lib.write(lambda conn: conn.execute("UPDATE launches SET native_id = ? WHERE id = ?", (native, launch)),
              priority=Priority.HIGH)
    set_state(lib, launch, "conversation_verified", native=native, how="reconciled")
    return {"state": "conversation_verified", "native": native}


def environment_ok() -> bool:
    """Interactive clients need a desktop session; a headless server offers the command instead."""
    return IS_WIN or sys.platform == "darwin" or bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))
