"""Git plumbing for managed copies. Never check out project filters or stage unselected paths."""
from __future__ import annotations

import os
import stat
import subprocess
from pathlib import Path

from . import config, safeio, team_tools, workspace_files as files
from .repo import COMMIT
from .team_policy import require


def _git(root, *args, data=b"", index=None):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("GIT_")}
    env.update(GIT_OPTIONAL_LOCKS="0", GIT_TERMINAL_PROMPT="0", GIT_NO_LAZY_FETCH="1",
               GIT_NO_REPLACE_OBJECTS="1", GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull)
    if args == ("config", "--default", "false", "--get", "core.autocrlf"):
        # Read the checkout convention only. Global helpers remain disabled for every file operation.
        del env["GIT_CONFIG_NOSYSTEM"], env["GIT_CONFIG_GLOBAL"]
    if index:
        env["GIT_INDEX_FILE"] = str(index)
    try:
        done = subprocess.run(["git", "-C", str(root), "--literal-pathspecs", "-c", f"core.hooksPath={os.devnull}",
                               "-c", "core.fsmonitor=false", "-c", "core.untrackedCache=false", *args],
                              env=env, input=data, capture_output=True, timeout=60, creationflags=config.NO_WINDOW)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("wsGit") from exc
    require(not done.returncode, "wsGit")
    return done.stdout


def _oid(root, *args, **kw):
    value = _git(root, *args, **kw).decode("ascii").strip()
    require(COMMIT.fullmatch(value), "wsGit")
    return value


def kind(project):
    """Missing Git support is not proof of a plain directory if repository markers exist."""
    safeio.directory(project)
    for folder in (project, *project.parents):
        try:
            (folder / ".git").lstat()
        except FileNotFoundError:
            continue
        require(folder == project, "wsRoot")
        marker = project / ".git"
        if stat.S_ISDIR(marker.lstat().st_mode):
            safeio.directory(marker, root=project)
        else:
            safeio.regular(marker)
        top = _git(project, "rev-parse", "--show-toplevel").decode().rstrip("\r\n")
        require(Path(top).resolve(strict=True) == project.resolve(strict=True), "wsRoot")
        return "git"
    require(not ((project / "HEAD").exists() and (project / "objects").exists()), "wsRoot")
    return "directory"


def repository(project):
    """Pin the administrative directory before authorizing a new branch."""
    marker = project / ".git"
    common = Path(_git(project, "rev-parse", "--path-format=absolute", "--git-common-dir").decode().rstrip("\r\n"))
    safeio.directory(common)
    if stat.S_ISDIR(marker.lstat().st_mode):
        require(safeio.directory(marker, root=project).resolve() == common.resolve(), "wsIdentity")
    else:
        safeio.regular(marker)
        admin = Path(_git(project, "rev-parse", "--absolute-git-dir").decode().rstrip("\r\n"))
        require(admin.parent == common / "worktrees", "wsIdentity")
        safeio.directory(admin, root=common)
        backlink = safeio.read_bytes(admin / "gitdir", 16384, root=common).decode().rstrip("\r\n")
        require((admin / backlink).resolve(strict=True) == marker.resolve(strict=True), "wsIdentity")
    return dict(path=str(common.resolve(strict=True)), identity=files.identity(common))


def head(project):
    return _oid(project, "rev-parse", "--verify", "HEAD^{commit}")


def checkout_endings(project, original, current):
    """Recognize only exact CRLF checkouts of tracked LF input. Never strip whitespace."""
    result = []
    for path in original.keys() & current.keys():
        base = original[path]["text"]
        if "\r" in base or "\n" not in base or base.replace("\n", "\r\n") != current[path]["text"]:
            continue
        meta = _git(project, "ls-files", "--eol", "-z", "--", path)
        eol = meta.partition(b"\t")[0]
        if eol.split()[:2] == [b"i/lf", b"w/crlf"]:
            auto = _git(project, "config", "--default", "false", "--get", "core.autocrlf").strip().lower()
            if b"eol=crlf" in eol or (auto in (b"true", b"on", b"1", b"yes") and
                                    b"eol=lf" not in eol and b"-text" not in eol):
                result.append(path)
    return sorted(result)


def baseline(project, base, paths):
    manifest, modes = {}, {}
    total = 0
    for name in paths:
        entry = _git(project, "ls-tree", "-z", base, "--", name)
        if not entry:
            # Git pathspecs do not report a parent blob or a symlink as a matching child.
            for parent in Path(name).parents:
                if parent != Path("."):
                    ancestor = _git(project, "ls-tree", "-z", base, "--", parent.as_posix())
                    require(not ancestor or ancestor.startswith(b"040000 tree "), "wsPaths")
            continue
        meta, raw = entry.rstrip(b"\0").split(b"\t", 1)
        mode, kind_name, oid = meta.decode("ascii").split()
        require(raw.decode() == name and mode in ("100644", "100755") and kind_name == "blob", "wsPaths")
        size = int(_git(project, "cat-file", "-s", oid))
        total += size
        require(size <= team_tools.MAX_FILE and total <= team_tools.MAX_TOTAL, "wsSize")
        content = _git(project, "cat-file", "blob", oid)
        require(len(content) == size and b"\0" not in content, "wsBinary")
        modes[name] = mode
        manifest[name] = dict(text=content.decode(), mode=files.mode_default() if os.name == "nt"
                              else (0o700 if mode == "100755" else 0o600))
    return manifest, modes


def create(project, folder, branch, base, expected):
    require(repository(project) == expected and head(project) == base, "wsChanged")
    _git(project, "worktree", "add", "--no-checkout", "-b", branch, str(folder), base)
    return dict(branch=branch, gitfile=safeio.read_bytes(folder / ".git", 16384, root=folder).hex(),
                common=expected)


def verify(project, folder, meta, base):
    branch = "refs/heads/" + meta["branch"]
    require(safeio.read_bytes(folder / ".git", 16384, root=folder).hex() == meta["gitfile"], "wsIdentity")
    require(repository(project) == repository(folder) == meta["common"], "wsIdentity")
    require(_git(folder, "symbolic-ref", "HEAD").decode().strip() == branch, "wsIdentity")
    for block in _git(project, "worktree", "list", "--porcelain", "-z").split(b"\0\0"):
        parts = block.decode().split("\0")
        if (parts[0].startswith("worktree ") and Path(parts[0][9:]) == folder
                and f"branch {branch}" in parts and f"HEAD {base}" in parts
                and not any(p.startswith(("locked", "prunable")) for p in parts)):
            return
    raise ValueError("wsIdentity")


def keep(project, folder, record, old, new, index):
    """Build the owner's commit from a scratch index. Verify all paths before moving the branch."""
    base, meta = record["base"], record["git"]
    verify(project, folder, meta, base)
    require(not os.path.lexists(index), "wsConflict")
    _git(folder, "read-tree", base, index=index)
    try:
        paths = sorted(set(files.changed(old, new)) |
                       set(files.changed(record["git_modes"], record["modes"][record["current"]])))
        changes = bytearray()
        for path in paths:
            if path in new:
                mode = record["modes"][record["current"]][path]
                blob = _oid(folder, "hash-object", "--no-filters", "-w", "--stdin", data=new[path]["text"].encode())
            else:
                mode, blob = "0", "0" * len(base)
            changes.extend(f"{mode} {blob}\t{path}\0".encode())
        _git(folder, "update-index", "-z", "--index-info", data=bytes(changes), index=index)
        tree = _oid(folder, "write-tree", index=index)
        diff = _git(folder, "diff-tree", "-r", "--no-renames", "--name-only", "-z", base, tree)
        require(sorted(diff.decode().strip("\0").split("\0")) == paths, "wsGit")
        actual, actual_modes = baseline(folder, tree, record["paths"])
        require(files.contents(actual) == files.contents(new) and actual_modes == record["modes"][record["current"]], "wsGit")
        commit = _oid(folder, "-c", "user.name=Tablerond", "-c", "user.email=tablerond@localhost",
                      "commit-tree", tree, "-p", base, "-m", "Tablerond: reviewed workspace " + record["id"])
        _git(folder, "update-ref", "--no-deref", "refs/heads/" + meta["branch"], commit, base)
        return commit
    finally:
        if index.exists():
            safeio.regular(index)
            index.unlink()


def remove(project, folder, meta, expected, *, kept=False):
    verify(project, folder, meta, expected)
    require(list(folder.iterdir()) == [folder / ".git"], "wsConflict")
    # A --no-checkout worktree appears dirty by construction. Remove only
    # its verified pointer and the empty directory. Ask Git to unregister
    # the missing tree without --force or a repository-wide prune.
    require(safeio.read_bytes(folder / ".git", 16384, root=folder).hex() == meta["gitfile"], "wsIdentity")
    (folder / ".git").unlink()
    folder.rmdir()
    _git(project, "worktree", "remove", str(folder))
    require(not os.path.lexists(folder), "wsGit")
    if not kept:
        _git(project, "update-ref", "--no-deref", "-d", "refs/heads/" + meta["branch"], expected)
