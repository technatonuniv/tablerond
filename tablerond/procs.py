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


MAX_CLI_BYTES = 8 * 1024 * 1024
MAX_GIT_BYTES = 16 * 1024 * 1024


def capture(cmd, *, timeout, cwd=None, env=None, data=None, limit=None, on_line=None,
            chat=None, key=None) -> subprocess.CompletedProcess:
    """Drain both pipes concurrently. A partial response is never a successful review or reply."""
    remaining = MAX_GIT_BYTES if limit is None else limit
    lock = threading.Lock()
    failed = []
    proc = subprocess.Popen(cmd, cwd=cwd, env=env, stdin=subprocess.DEVNULL if data is None else subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, bufsize=-1,
                            creationflags=NO_WINDOW, start_new_session=not IS_WIN)
    if chat is not None:
        with chat.lock:
            chat.procs[key] = proc
            stopped = chat.stopped
        if stopped:
            kill_tree(proc)

    def feed():
        try:
            with proc.stdin:
                proc.stdin.write(data)
        except (OSError, ValueError):
            pass

    def drain(pipe, buf, listener):
        nonlocal remaining
        try:
            with pipe:
                while True:
                    # readline without a size can allocate indefinitely for a single record.
                    chunk = pipe.readline(remaining + 1) if listener else pipe.read1(65536)
                    if not chunk:
                        return
                    with lock:
                        if len(chunk) > remaining:
                            raise ValueError("Child process output limit exceeded")
                        remaining -= len(chunk)
                    buf.extend(chunk)
                    if listener:
                        try:
                            listener(chunk.decode("utf-8", "replace").strip())
                        except (ValueError, KeyError, TypeError, AttributeError):
                            pass
        except Exception as exc:
            failed.append(exc)
            kill_tree(proc)

    out, err = bytearray(), bytearray()
    readers = [threading.Thread(target=drain, args=args, daemon=True) for args in
               ((proc.stdout, out, on_line), (proc.stderr, err, None))]
    try:
        for thread in readers:
            thread.start()
        if data is not None:
            threading.Thread(target=feed, daemon=True).start()
        proc.wait(timeout=timeout)
        for thread in readers:
            thread.join(5)
            if thread.is_alive():
                raise subprocess.TimeoutExpired(cmd, timeout)
    finally:
        if proc.poll() is None:
            kill_tree(proc)
            proc.wait()
        if chat is not None:
            with chat.lock:
                chat.procs.pop(key, None)
    if failed:
        raise failed[0]
    return subprocess.CompletedProcess(cmd, proc.returncode, bytes(out), bytes(err))


def run(chat: Chat, cmd: list[str], prompt: str, who: str | None = None, on_line=None,
        cwd: Path | None = None) -> subprocess.CompletedProcess:
    """Run one CLI call with live activity, cancellation and a shared stdout/stderr budget."""
    key = who or current_member("") or f"p{id(cmd)}"
    check_args(cmd)
    minutes = CFG.get("turn_timeout_minutes", 25)
    try:
        done = capture(cmd, cwd=cwd or chat.project, data=prompt.encode("utf-8"), limit=MAX_CLI_BYTES,
                       on_line=on_line, timeout=minutes * 60, chat=chat, key=key)
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(tr(chat.lang, "timeout", n=minutes)) from exc
    if chat.stopped:
        raise RuntimeError("stopped")
    done.stdout = done.stdout.decode("utf-8", "replace").replace("\r\n", "\n")
    done.stderr = done.stderr.decode("utf-8", "replace").replace("\r\n", "\n")
    return done

def live_of(chat: Chat, who: str) -> dict:
    return chat.live.get(who) or {}
