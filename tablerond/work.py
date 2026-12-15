"""Optional work in an owner-authorized Git worktree. A chat file is never proof of ownership."""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import subprocess
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from . import config, procs, safeio
from .config import BUILTIN, CFG
from .repo import COMMIT, git, git_environment, git_head, not_chats

MAX_SHOWN_DIFF = 290_000
# Serialize Git mutations, including decisions from two tabs or a cached and a reloaded Chat.
_LOCK = threading.RLock()


def enabled() -> bool:
    return bool(CFG.get("work_mode"))


def can_work(who: str) -> bool:
    return who.split("~", 1)[0] in BUILTIN


def worktrees_root() -> Path:
    return config.storage() / "worktrees"


def _run(project: Path, *args: str, stdin: bytes | None = None) -> subprocess.CompletedProcess:
    # Preserve binary patches and line endings exactly. A participant must not be able to install a Git hook.
    return procs.capture(["git", "-C", str(project), "-c", f"core.hooksPath={os.devnull}",
                          "-c", "core.fsmonitor=false", *args], env=git_environment(), data=stdin, timeout=120)


def _checked(project: Path, *args: str, stdin: bytes | None = None) -> bytes:
    done = _run(project, *args, stdin=stdin)
    if done.returncode:
        reason = (done.stderr or done.stdout).decode("utf-8", "replace").strip()[-400:]
        raise ValueError(f"Git failed ({args[0]}): {reason or done.returncode}")
    return done.stdout


def _text(project: Path, *args: str) -> str:
    return _checked(project, *args).decode("utf-8", "strict").strip()


def _oid(value: str) -> str:
    if not COMMIT.fullmatch(value):
        raise ValueError("invalid Git object id")
    return value


def _record(token: str) -> Path:
    if not isinstance(token, str) or not re.fullmatch("[0-9a-f]{32}", token):
        raise ValueError("unknown worktree")
    return worktrees_root() / (token + ".json")


def _identity(path: Path) -> list[int]:
    info = path.lstat()
    return [info.st_dev, info.st_ino]


def _root(project: Path) -> Path:
    data = config.storage()
    if data.resolve().is_relative_to(project.resolve()) or project.resolve().is_relative_to(worktrees_root().resolve()):
        raise ValueError("work mode requires a data folder outside the project")
    return safeio.directory(worktrees_root(), root=data, create=True)


def registered(project: Path, chat_id: str, info: dict) -> dict:
    """Only records created by this installation can identify a worktree. Never follow a path from chat.json."""
    if not isinstance(info, dict):
        raise ValueError("invalid worktree record")
    path = _record(info.get("token"))
    root = _root(project)
    record = json.loads(safeio.read_bytes(path, 16_384, root=config.storage()))
    wt = root / info["token"]
    if (not isinstance(record, dict) or record.get("project") != str(project.resolve())
            or record.get("chat") != chat_id or record.get("path") != str(wt)
            or not re.fullmatch(r"tablerond/" + re.escape(chat_id) + r"(?:-\d+)?", record.get("branch", ""))
            or any(info.get(k) != record[k] for k in ("path", "branch", "base", "by", "token"))):
        raise ValueError("worktree does not belong to this chat")
    _oid(record["base"])
    if not can_work(record["by"]) or _identity(safeio.directory(wt, root=root)) != record["identity"]:
        raise ValueError("worktree has changed")
    return record


def _owned(project: Path, chat_id: str, info: dict, *, head: str | None = None) -> Path:
    record = registered(project, chat_id, info)
    wt = Path(record["path"])
    branch = "refs/heads/" + record["branch"]
    if safeio.read_bytes(wt / ".git", 16_384, root=wt).hex() != record["gitfile"]:
        raise ValueError("worktree metadata has changed")
    common = (project / _text(project, "rev-parse", "--git-common-dir")).resolve()
    details = _text(wt, "rev-parse", "--show-toplevel", "--git-common-dir", "--symbolic-full-name", "HEAD").splitlines()
    if len(details) != 3 or str(common) != record["common"] or common != (wt / details[1]).resolve():
        raise ValueError("worktree repository has changed")
    if Path(details[0]).resolve() != wt.resolve() or details[2] != branch:
        raise ValueError("worktree path or branch has changed")
    # Porcelain -z does not quote spaces, Unicode or newlines in filenames. Check the same record as a unit.
    for block in _checked(project, "worktree", "list", "--porcelain", "-z").split(b"\0\0"):
        fields = block.decode("utf-8", "strict").split("\0")
        if (fields[0].startswith("worktree ") and Path(fields[0][9:]) == wt
                and f"branch {branch}" in fields and f"HEAD {head or record['base']}" in fields
                and not any(f.startswith(("locked", "prunable")) for f in fields)):
            return wt
    raise ValueError("worktree is no longer registered on the expected branch and commit")


def create(project: Path, chat_id: str, who: str) -> dict:
    if not enabled() or not can_work(who) or not re.fullmatch(r"[\w-]{1,64}", chat_id):
        raise ValueError("work mode is not permitted")
    with _LOCK:
        head = git_head(project)
        if not head or Path(_text(project, "rev-parse", "--show-toplevel")).resolve() != project.resolve():
            raise ValueError("work mode needs a Git project root with at least one commit")
        common = (project / _text(project, "rev-parse", "--git-common-dir")).resolve()
        root = _root(project)
        branch, n = f"tablerond/{chat_id}", 1
        while git(project, "rev-parse", "--verify", "--quiet", f"refs/heads/{branch}") is not None:
            n += 1
            branch = f"tablerond/{chat_id}-{n}"
        token = secrets.token_hex(16)
        path = root / token
        path.mkdir(mode=0o700)  # never clean up or reuse a pre-existing directory
        _checked(project, "worktree", "add", "-b", branch, str(path), head)
        info = dict(branch=branch, path=str(path), base=head, by=who, token=token)
        record = dict(info, project=str(project.resolve()), chat=chat_id, identity=_identity(path), common=str(common),
                      gitfile=safeio.read_bytes(path / ".git", 16_384, root=path).hex())
        safeio.write_bytes(_record(token), json.dumps(record).encode(), root=config.storage(), replace=False)
        _owned(project, chat_id, info)
        return dict(info, status="running", t=time.time())


def authorize(project: Path, chat_id: str, info: dict, who: str) -> Path:
    if not enabled() or not can_work(who) or info.get("by") != who or info.get("status") != "running":
        raise ValueError("work mode is not permitted")
    return _owned(project, chat_id, info)


@dataclass(frozen=True)
class Review:
    tree: str
    stat: str
    patch: bytes
    digest: str

    def excerpt(self) -> str:
        data = self.patch
        text = data[:MAX_SHOWN_DIFF].decode("utf-8", "replace")
        # A non-UTF-8 diff can expand when replacement characters are encoded again.
        encoded = text.encode("utf-8")
        if max(len(encoded), len(data)) > MAX_SHOWN_DIFF:
            return encoded[:MAX_SHOWN_DIFF].decode("utf-8", "ignore") + "\n… (cut)"
        return text


def _check_contents(wt: Path, expected: str) -> None:
    # git add ignores some untracked files. A clean comparison must not silently discard them.
    if (_text(wt, "write-tree") != expected
            or _checked(wt, "ls-files", "--others", "--directory", "--no-empty-directory", "-z")
            or _checked(wt, "diff-files", "--name-only", "-z")):
        raise ValueError("unreviewed files in the worktree")
    # A Git link stores an object id, never the contents of the embedded repository. Do not remove
    # a populated submodule or trust an index that deliberately hides working-tree changes.
    for row in _checked(wt, "ls-files", "-v", "--stage", "-z").split(b"\0"):
        if not row:
            continue
        if row[:2] != b"H ":
            raise ValueError("cannot review a partially tracked worktree")
        if row.startswith(b"H 160000 "):
            folder = wt / os.fsdecode(row.split(b"\t", 1)[1])
            if os.path.lexists(folder) and any(safeio.directory(folder, root=wt).iterdir()):
                raise ValueError("nested repository contents cannot be included in the comparison")


def review(project: Path, chat_id: str, info: dict) -> Review:
    """The immutable Git tree is the source of the preview, the commit and the patch."""
    with _LOCK:
        wt = _owned(project, chat_id, info)
        _checked(wt, "add", "-A", *not_chats())
        tree = _oid(_text(wt, "write-tree"))
        span = [info["base"], tree, "--"]
        options = ["diff", "--no-color", "--no-ext-diff", "--no-textconv", "--src-prefix=a/", "--dst-prefix=b/"]
        raw = _checked(wt, *options, "--raw", "--no-renames", "-z", *span)
        if any(b"160000" in entry[1:14].split() for entry in raw.split(b"\0")[::2]):
            raise ValueError("submodule changes need manual review")
        stat = _checked(wt, *options, "--stat", *span).decode("utf-8", "replace").strip()
        patch = _checked(wt, *options, "--binary", "--full-index", *span)
        base_tree = _oid(_text(wt, "rev-parse", info["base"] + "^{tree}"))
        if bool(patch) != (base_tree != tree):
            raise ValueError("incomplete Git diff")
        _check_contents(wt, tree)
        digest = hashlib.sha256((info["token"] + info["base"] + tree).encode() + patch).hexdigest()
        return Review(tree, stat, patch, digest)


def _remove(project: Path, chat_id: str, info: dict, *, kept_head: str | None = None, expected: str | None = None) -> None:
    wt = _owned(project, chat_id, info, head=kept_head)
    if expected is not None:
        _check_contents(wt, expected)
    _checked(project, "worktree", "remove", "--force", str(wt))
    if os.path.lexists(wt):
        raise ValueError("Git did not remove the worktree")
    if kept_head is None:
        # Atomic compare-and-delete: a moved branch must survive even after the worktree has gone.
        _checked(project, "update-ref", "--no-deref", "-d", "refs/heads/" + info["branch"], info["base"])
    _record(info["token"]).unlink()


def drop(project: Path, chat_id: str, info: dict) -> None:
    with _LOCK:
        _remove(project, chat_id, info)


class CleanupError(ValueError):
    """The decision succeeded. Retrying it as a new decision would be unsafe."""


def resolve(project: Path, chat_id: str, info: dict, action: str, approved: Review, title: str) -> None:
    with _LOCK:
        current = review(project, chat_id, info)
        if current.digest != approved.digest:
            raise ValueError("working copy changed since preview")
        kept = None
        if action == "keep" and current.patch:
            identity = [] if (git(project, "config", "user.email") or "").strip() else [
                "-c", "user.name=Tablerond", "-c", "user.email=tablerond@localhost"]
            message = "Tablerond: " + re.sub(r"\s+", " ", title).strip()[:120]
            kept = _oid(_text(project, *identity, "commit-tree", current.tree, "-p", info["base"], "-m", message))
            _checked(project, "update-ref", "--no-deref", "refs/heads/" + info["branch"], kept, info["base"])
        elif action == "apply" and current.patch:
            _checked(project, "apply", "-p1", "--whitespace=nowarn", "-", stdin=current.patch)
        elif action != "drop":
            raise ValueError("no reviewed changes to accept")
        try:
            _remove(project, chat_id, info, kept_head=kept, expected=current.tree)
        except (ValueError, OSError, subprocess.SubprocessError) as exc:
            if action != "drop":
                raise CleanupError(str(exc)) from exc
            raise

