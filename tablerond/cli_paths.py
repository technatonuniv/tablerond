"""Find built-in CLIs using trusted installation locations and the current OS search path."""
from __future__ import annotations

import os
import re
import sys
from pathlib import Path

from .config import BUILTIN, IS_WIN
from .procs import BATCH_UNSAFE, is_batch


def windows_value(key: str, *, machine=False) -> str:
    if not IS_WIN:
        return ""
    import winreg
    base = winreg.HKEY_LOCAL_MACHINE if machine else winreg.HKEY_CURRENT_USER
    subkey = r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment" if machine else "Environment"
    try:
        with winreg.OpenKey(base, subkey) as env:
            value, kind = winreg.QueryValueEx(env, key)
            if kind == winreg.REG_EXPAND_SZ:
                return winreg.ExpandEnvironmentStrings(value)
            return value if kind == winreg.REG_SZ else ""
    except OSError:
        return ""


def search_dirs(name: str):
    # Explorer and an installer can pass down an older PATH. Read persisted paths on every rescan.
    paths = [os.environ.get("PATH", "")]
    if IS_WIN:
        paths.extend((windows_value("Path", machine=True), windows_value("Path")))
    for path in paths:
        for entry in path.split(os.pathsep):
            if entry.strip():
                yield Path(entry.strip().strip('"'))
    home = Path.home()
    for key in ("PNPM_HOME", "NVM_SYMLINK"):
        if os.environ.get(key):
            yield Path(os.environ[key])
    if os.environ.get("NPM_CONFIG_PREFIX"):
        prefix = Path(os.environ["NPM_CONFIG_PREFIX"])
        yield prefix if IS_WIN else prefix / "bin"
    yield from (home / ".local/bin", home / ".claude/local", home / f".{name}/bin",
                home / ".npm-global/bin", home / ".bun/bin", home / ".volta/bin")
    if IS_WIN:
        for var, sub in (("APPDATA", "npm"), ("LOCALAPPDATA", "pnpm"),
                         ("LOCALAPPDATA", "Programs/claude"), ("LOCALAPPDATA", "Microsoft/WinGet/Links")):
            if os.environ.get(var):
                yield Path(os.environ[var]) / sub
        if name == "codex":
            for local in _local_roots():
                yield local / "Programs/OpenAI/Codex/bin"
            home_dir = os.environ.get("CODEX_HOME") or windows_value("CODEX_HOME")
            if home_dir:
                yield Path(home_dir) / "packages/standalone/current/bin"
    else:
        yield home / ".local/share/pnpm"
        if sys.platform == "darwin" and name == "codex":
            for apps in (Path("/Applications"), home / "Applications"):
                yield apps / "Codex.app/Contents/Resources"
        yield from (Path("/usr/local/bin"), Path("/opt/homebrew/bin"), Path("/usr/bin"), home / "bin")


def _absolute(path: Path) -> bool:
    # Never search the current project, relative PATH entries, UNC shares or device namespaces.
    return path.is_absolute() and (not IS_WIN or bool(re.fullmatch(r"[a-zA-Z]:", path.drive)))


def _local_roots():
    # GUI launchers may inherit a redirected or missing LOCALAPPDATA.
    local = os.environ.get("LOCALAPPDATA")
    if local and _absolute(Path(local)):
        yield Path(local)
    yield Path.home() / "AppData/Local"


def _desktop_copies(local: Path):
    root = local / "OpenAI/Codex/bin"
    yield root / "codex.exe"
    # Desktop puts different builds in sibling directories. Never walk arbitrary downloads or projects.
    try:
        for folder in sorted(root.iterdir()):
            if re.fullmatch(r"[0-9a-fA-F]{16}", folder.name):
                yield folder / "codex.exe"
    except OSError:
        pass


def _programs(name: str):
    for folder in search_dirs(name):
        if _absolute(folder):
            exts = (".exe", ".cmd", ".bat")
            for ext in (exts if IS_WIN and not name.lower().endswith(exts) else ("",)):
                yield folder / (name + ext)
    if IS_WIN and name == "codex":
        for local in _local_roots():
            yield from _desktop_copies(local)


def executable(path: Path) -> bool:
    if not _absolute(path) or (is_batch(str(path)) and BATCH_UNSAFE.search(str(path))):
        return False
    return path.is_file() and (IS_WIN or os.access(path, os.X_OK))


def find_candidates(name: str) -> list[Path]:
    found, seen = [], set()
    for path in _programs(name):
        try:
            if not executable(path):
                continue
            key = os.path.normcase(str(path.resolve(strict=True)))
        except (OSError, RuntimeError, ValueError):
            continue
        if key not in seen:
            seen.add(key)
            found.append(path)
    return found


def custom_executable(program: str) -> str:
    path = Path(os.path.expandvars(os.path.expanduser(program)))
    if path.is_absolute():
        return str(path) if executable(path) else ""
    if path.name != program or program in ("", ".", ".."):
        return ""
    # Custom tools keep PATH order and may have no --version command.
    return next((str(p) for p in find_candidates(program)), "")


def chosen_path(name: str, value: str, *, custom=False) -> Path:
    """The picker takes a file, never a command or shell arguments."""
    if (not custom and name not in BUILTIN) or not isinstance(value, str) or not 1 <= len(value) <= 4096:
        raise ValueError("invalid CLI path")
    text = value.strip()
    if text.startswith('"') and text.endswith('"'):
        text = text[1:-1]
    path = Path(text)
    names = {name + ext for ext in ((".exe", ".cmd", ".bat") if IS_WIN else ("",))}
    if (re.search(r'[\x00-\x1f"]', text) or ".." in path.parts or
            (not custom and (path.name.lower() if IS_WIN else path.name) not in names) or
            (IS_WIN and path.suffix.lower() not in (".exe", ".cmd", ".bat")) or not executable(path)):
        raise ValueError("invalid CLI path")
    return path
