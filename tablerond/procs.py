"""Running a CLI as a child process: prompt on stdin, output read line by line for live activity, the whole
process tree killed on Stop or timeout. Also the "current seat" of the calling thread.
"""
from __future__ import annotations

import os
import re
import signal
import subprocess
import threading
from pathlib import Path
from typing import TYPE_CHECKING

from .config import CFG, IS_WIN, NO_WINDOW
from .i18n import tr

if TYPE_CHECKING:  # type hints only: importing chat at run time would be circular
    from .chat import Chat


# The seat ("claude", "claude~2", …) a CLI call is made for. Chat.call sets it in the thread that calls the
# runner, so runners with the plain (chat, prompt) signature still know whose session and settings to use.
SEAT = threading.local()


def current_workdir() -> Path | None:
    """The worktree of a work-mode turn (set by Chat.call); None for an ordinary, read-only turn."""
    path = getattr(SEAT, "workdir", None)
    return Path(path) if path else None


def current_member(default: str) -> str:
    """The seat a CLI call is made for (set by Chat.call in the calling thread)."""
    return getattr(SEAT, "who", None) or default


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


# Windows starts a .cmd/.bat file through cmd.exe, which parses the whole command line again: `&`, `|`, `%VAR%`
# or an unbalanced quote inside one argument runs other commands, and Python does not escape for cmd.exe. npm
# installs CLIs as .cmd shims, and arguments can carry text from models or web pages, so arguments to a batch
# file must be plain. (Prompts go through stdin and are not affected.)
BATCH_UNSAFE = re.compile(r'[%!^&|<>"\r\n]')
BATCH_KEY_VALUE = re.compile(r'^[\w.-]+="[\w.-]*"$')  # e.g. sandbox_mode="read-only": balanced, nothing to expand


def is_batch(exe: str) -> bool:
    return IS_WIN and str(exe).lower().endswith((".cmd", ".bat"))


def check_args(cmd: list[str]) -> None:
    """Refuse a command line that cmd.exe could split into other commands."""
    if not is_batch(cmd[0]):
        return
    for arg in cmd[1:]:
        if BATCH_UNSAFE.search(arg) and not BATCH_KEY_VALUE.match(arg):
            raise RuntimeError(f"{Path(cmd[0]).name} is a batch file and this argument would let Windows run other "
                               f"commands, so it is not passed: {arg[:60]!r}. Send the prompt through stdin, or "
                               f"use the CLI's .exe if it has one.")


def run(chat: Chat, cmd: list[str], prompt: str, who: str | None = None, on_line=None,
        cwd: Path | None = None) -> subprocess.CompletedProcess:
    """Run one CLI call: prompt on stdin, stdout read line by line (for live activity), killed on stop or timeout."""
    key = who or current_member("") or f"p{id(cmd)}"
    check_args(cmd)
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


def live_of(chat: Chat, who: str) -> dict:
    return chat.live.get(who) or {}
