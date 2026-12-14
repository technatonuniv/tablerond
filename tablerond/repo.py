"""Read-only Git and file access to the project: the changes to discuss, what changed since a chat last ran,
and the project files the user can attach.
"""
from __future__ import annotations

import os
import re
import subprocess
from pathlib import Path

from . import safeio
from .config import CFG, MAX_TEXT_ATTACHMENT, NO_WINDOW, chat_root


SAFE_REF = re.compile(r"^(?!-)[\w./@^~{}+-]{1,100}$")
COMMIT = re.compile(r"(?:[a-f0-9]{40}|[a-f0-9]{64})")
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build", ".idea", ".vscode", "target"}
MAX_DIFF = 290_000


def git(project: Path, *args: str, timeout: int = 20) -> str | None:
    """Output of a read-only git command in the project; None when it fails (no repository, bad revision)."""
    try:
        done = subprocess.run(["git", "-C", str(project), *args], capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def not_chats() -> list[str]:
    """Pathspec that leaves out the chat folder: chats committed by mistake are not "changes" to discuss."""
    return ["--", ".", f":(exclude){CFG.get('chat_dir', '.tablerond')}"]


def git_head(project: Path) -> str | None:
    out = git(project, "rev-parse", "HEAD")
    return out.strip() if out and COMMIT.fullmatch(out.strip()) else None


def git_info(project: Path) -> dict:
    head = git(project, "rev-parse", "--abbrev-ref", "HEAD")
    if head is None:
        return {"repo": False}
    refs = (git(project, "for-each-ref", "--format=%(refname:short)", "--sort=-committerdate",
                "refs/heads", "refs/remotes") or "").split()
    log = (git(project, "log", "-n", "30", "--format=%h%x09%s") or "").splitlines()
    return {"repo": True, "current": head.strip(), "branches": [r for r in refs if not r.endswith("/HEAD")][:100],
            "commits": [dict(zip(("sha", "subject"), line.split("\t", 1))) for line in log if "\t" in line],
            "dirty": bool((git(project, "status", "--porcelain") or "").strip())}


def git_changes(project: Path, base: str = "", head: str = "") -> str:
    """Changes to discuss as one text: commits, files, diff. No base: uncommitted; no head: up to the working tree."""
    for ref in (base, head):
        if ref and not SAFE_REF.fullmatch(ref):
            raise ValueError("bad revision")
    if head and not base:
        raise ValueError("choose a base revision")
    if not base:
        span, log_span = ["HEAD"], None
    elif not head:
        span, log_span = [base], f"{base}..HEAD"
    else:
        span, log_span = [f"{base}...{head}"], f"{base}..{head}"
    diff = git(project, "diff", "--no-color", "--no-ext-diff", *span, *not_chats(), timeout=60)
    if diff is None:
        raise ValueError("not a Git repository or unknown revision")
    if not diff.strip():
        raise ValueError("no changes to discuss")
    stat = git(project, "diff", "--no-color", "--stat", *span, *not_chats()) or ""
    log = (git(project, "log", "--oneline", "-n", "100", log_span) or "") if log_span else ""
    text = (f"# Changes: {base or 'HEAD'} → {head or 'working tree'}\n\n" + (f"## Commits\n{log}\n" if log else "")
            + f"## Files\n{stat}\n## Diff\n{diff}")
    data = text.encode("utf-8")
    return data[:MAX_DIFF].decode("utf-8", "ignore") + "\n… (cut)" if len(data) > MAX_DIFF else text


def project_files(project: Path, query: str = "", limit: int = 200) -> list[str]:
    chat_dir = CFG.get("chat_dir", ".tablerond")
    out = git(project, "ls-files", "-co", "--exclude-standard")
    if out is not None:
        files = out.splitlines()
    else:
        files = []
        for root, dirs, names in os.walk(project):
            allowed = []
            for d in dirs:
                if d in SKIP_DIRS or d == chat_dir or d.startswith("."):
                    continue
                try:
                    safeio.directory(Path(root) / d, root=project)
                    allowed.append(d)
                except (OSError, ValueError):
                    continue
            dirs[:] = allowed
            rel = Path(root).relative_to(project)
            files += [(rel / n).as_posix() for n in names]
            if len(files) > 20000:
                break
    words = query.lower().split()
    hits = [f for f in files if not f.startswith(chat_dir + "/") and all(w in f.lower() for w in words)]
    return sorted(hits, key=lambda f: (f.count("/"), f.lower()))[:limit]


def read_project_file(project: Path, rel: str) -> bytes:
    parts = [safeio.component(p) for p in rel.replace("\\", "/").split("/")]
    target = project.joinpath(*parts)
    try:
        safeio.directory(target.parent, root=project)
        safeio.regular(target)
        # Compare long names too: NTFS may expose a second, short spelling of a private folder.
        actual = target.resolve(strict=True).relative_to(project.resolve(strict=True))
        names = {p.casefold() for p in (*parts, *actual.parts)}
        if chat_root(project).name.casefold() in names:
            raise ValueError(f"{rel}: chat materials cannot be attached")
        if ".git" in names:  # .git/config may hold credentials in remote URLs
            raise ValueError(f"{rel}: files of the Git repository itself cannot be attached")
        data = safeio.read_bytes(target, MAX_TEXT_ATTACHMENT, root=project)
    except OSError as exc:
        raise ValueError(f"{rel}: not a readable project file") from exc
    if b"\0" in data[:8192]:
        raise ValueError(f"{rel}: not a text file")
    return data
