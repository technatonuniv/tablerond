"""Work mode (optional, off by default): one participant makes the agreed changes.

Safety model: the participant never writes in the user's working folder. It works in a separate `git worktree`
on a new branch `tablerond/<chat>`, kept in the data folder outside the project. Nothing is committed while it
works and nothing is ever pushed. Afterwards the user sees the diff and decides:

- keep    — commit the changes on the branch and remove the worktree (the user merges the branch when ready);
- apply   — copy the changes into the working folder as uncommitted edits (`git apply`, all or nothing);
- drop    — remove the worktree and the branch.

Only Claude and Codex can work: Tablerond can restrict where they write (Claude: `Edit Write` without Bash in a
folder of its own; Codex: the `workspace-write` sandbox). Other CLIs cannot be restricted, so they cannot work.
"""
from __future__ import annotations

import hashlib
import re
import shutil
import subprocess
import time
from pathlib import Path

from . import config
from .config import BUILTIN, CFG, NO_WINDOW
from .repo import git, git_head

# A diff larger than this is not shown in the chat (the branch still has all of it).
MAX_SHOWN_DIFF = 290_000


def enabled() -> bool:
    return bool(CFG.get("work_mode"))


def can_work(who: str) -> bool:
    return who.split("~", 1)[0] in BUILTIN


def worktrees_root() -> Path:
    # In the data folder, not in the project: a worktree inside the project would show up in its `git status`
    # and the participants of other chats would read half-done code.
    base = config.SETTINGS_PATH.parent if config.SETTINGS_PATH else Path(config.HOME) / "data"
    return base / "worktrees"


def _run(project: Path, *args: str, stdin: str | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(project), *args], input=stdin, capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120, creationflags=NO_WINDOW)


def _check(done: subprocess.CompletedProcess, what: str) -> str:
    if done.returncode:
        raise ValueError(f"{what}: {(done.stderr or done.stdout).strip()[-400:]}")
    return done.stdout


def create(project: Path, chat_id: str) -> dict:
    """A fresh worktree on a new branch from the project's HEAD (uncommitted edits of the user are not in it)."""
    head = git_head(project)
    if not head:
        raise ValueError("work mode needs a Git repository with at least one commit")
    branch, n = f"tablerond/{chat_id}", 1
    while git(project, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}") is not None:
        n += 1
        branch = f"tablerond/{chat_id}-{n}"
    tag = hashlib.sha1(str(project.resolve()).encode("utf-8")).hexdigest()[:8]  # same chat id in two projects
    path = worktrees_root() / f"{tag}-{branch.split('/', 1)[1]}"
    if path.exists():
        shutil.rmtree(path, ignore_errors=True)
    path.parent.mkdir(parents=True, exist_ok=True)
    _check(_run(project, "worktree", "add", "-b", branch, str(path), head), "git worktree add")
    return {"branch": branch, "path": str(path), "base": head, "status": "running", "t": time.time()}


def diff(work: dict) -> tuple[str, str]:
    """(stat, diff) of everything the participant changed, new files included."""
    wt = Path(work["path"])
    _run(wt, "add", "-A", "--", ".", f":(exclude){CFG.get('chat_dir', '.tablerond')}")
    stat = _run(wt, "diff", "--cached", "--stat", work["base"]).stdout.strip()
    text = _run(wt, "diff", "--cached", "--binary", work["base"]).stdout
    return stat, text


def _identity(project: Path) -> list[str]:
    """The user's Git identity when set; otherwise a neutral one, so a commit never fails for lack of it."""
    if (git(project, "config", "user.email") or "").strip():
        return []
    return ["-c", "user.name=Tablerond", "-c", "user.email=tablerond@localhost"]


def _remove(project: Path, work: dict, delete_branch: bool) -> None:
    _run(project, "worktree", "remove", "--force", work["path"])
    if Path(work["path"]).exists():  # Windows: a file still open; the folder is ours, so remove it anyway
        shutil.rmtree(work["path"], ignore_errors=True)
        _run(project, "worktree", "prune")
    if delete_branch:
        _run(project, "branch", "-D", work["branch"])


def keep(project: Path, work: dict, message: str) -> str:
    """Commit the changes on the branch and remove the worktree; the branch stays for the user to merge."""
    stat, _ = diff(work)
    if stat:
        _check(_run(Path(work["path"]), *_identity(project), "commit", "-q", "--no-verify", "-m", message),
               "git commit")
    _remove(project, work, delete_branch=False)
    return work["branch"]


def apply(project: Path, work: dict) -> None:
    """Copy the changes into the user's working folder as uncommitted edits. `git apply` changes nothing when a
    single hunk does not fit, so a failure leaves the working folder as it was."""
    _, text = diff(work)
    if text.strip():
        _check(_run(project, "apply", "--whitespace=nowarn", "-", stdin=text), "git apply")
    _remove(project, work, delete_branch=True)


def drop(project: Path, work: dict) -> None:
    _remove(project, work, delete_branch=True)


def shown(text: str) -> str:
    data = text.encode("utf-8")
    return data[:MAX_SHOWN_DIFF].decode("utf-8", "ignore") + "\n… (cut)" if len(data) > MAX_SHOWN_DIFF else text


def safe_branch_message(title: str) -> str:
    return "Tablerond: " + re.sub(r"\s+", " ", title).strip()[:120]

