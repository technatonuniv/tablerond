"""File boundaries for data in a project. A checked filename alone does not protect its parent directories."""
from __future__ import annotations

import errno
import json
import math
import os
import re
import secrets
import time
import stat
from contextlib import ExitStack, contextmanager
from pathlib import Path


def load_json(raw: bytes):
    """Reject values that would break a subsequent UTF-8 response or a standards-compliant JSON reader."""
    def validate(value, depth=0):
        if depth > 64:
            raise ValueError("JSON too deeply nested")
        if isinstance(value, str):
            if not value.isascii() and re.search(r"[\ud800-\udfff]", value):
                raise ValueError("invalid Unicode in JSON")
        elif isinstance(value, float) and not math.isfinite(value):
            raise ValueError("invalid JSON number")
        elif isinstance(value, dict):
            for key, child in value.items():
                validate(key, depth + 1)
                validate(child, depth + 1)
        elif isinstance(value, list):
            for child in value:
                validate(child, depth + 1)

    try:
        data = json.loads(raw)
    except RecursionError as exc:
        raise ValueError("JSON too deeply nested") from exc
    validate(data)
    return data


def component(name: str) -> str:
    """One portable path component, including on Windows (device names, streams and drive-relative paths)."""
    if (not isinstance(name, str) or not name or name.endswith((".", " "))
            or re.search(r'[\\/:*?"<>|\x00-\x1f]', name)
            or re.fullmatch(r"(?i)(?:con|nul|prn|aux|conin\$|conout\$|(?:com|lpt)[\d¹²³])", name.split(".")[0].rstrip())):
        raise ValueError("unsafe filename")
    return name


def _link(info: os.stat_result) -> bool:
    # Junctions are reparse points, but not necessarily symbolic links (also on Python 3.11).
    return stat.S_ISLNK(info.st_mode) or (os.name == "nt" and bool(info.st_file_attributes & stat.FILE_ATTRIBUTE_REPARSE_POINT))


if os.name == "nt":
    import ctypes
    import msvcrt
    from ctypes import wintypes

    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    _open_directory = _kernel.CreateFileW
    _open_directory.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, wintypes.LPVOID,
                                wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
    _open_directory.restype = wintypes.HANDLE
    _close_handle = _kernel.CloseHandle
    _close_handle.argtypes = [wintypes.HANDLE]
    _close_handle.restype = wintypes.BOOL


def _pin_directory(path, stack):
    # Share reads and writes but not DELETE. Keep each ancestor pinned while opening the next one.
    # OPEN_EXISTING, FILE_FLAG_BACKUP_SEMANTICS | FILE_FLAG_OPEN_REPARSE_POINT.
    # Request FILE_LIST_DIRECTORY so Windows enforces the share mask for this open.
    handle = _open_directory(str(path), 1, 3, None, 3, 0x02200000, None)
    if handle == wintypes.HANDLE(-1).value:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        fd = msvcrt.open_osfhandle(handle, os.O_RDONLY)
    except BaseException:
        _close_handle(handle)
        raise
    stack.callback(os.close, fd)
    actual, named = os.fstat(fd), path.lstat()
    if _link(named) or _link(actual) or not stat.S_ISDIR(actual.st_mode) or not os.path.samestat(actual, named):
        raise ValueError("directory changed")
    return actual


def directory(path: Path, *, root: Path | None = None, create: bool = False) -> Path:
    """Walk below an owner-selected root one real directory at a time. Never mkdir through a project link."""
    base = root if root is not None else path
    parts = path.relative_to(base).parts
    if create and root is None:
        base.mkdir(mode=0o700, parents=True, exist_ok=True)
    if create and parts:
        with ExitStack() as stack:
            return _create_directories(base, parts, stack)
    current = base
    for part in (None, *parts):
        if part is not None:
            current /= component(part)
        info = current.lstat()
        if _link(info) or not stat.S_ISDIR(info.st_mode):
            raise ValueError("unsafe directory")
    return current


def _create_directories(base, parts, stack):
    if os.name == "nt":
        _pin_directory(base, stack)
        for part in parts:
            base /= component(part)
            base.mkdir(mode=0o700, exist_ok=True)
            _pin_directory(base, stack)
    else:
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        fd = os.open(base, flags)
        stack.callback(os.close, fd)
        for part in parts:
            base /= component(part)
            try:
                os.mkdir(part, mode=0o700, dir_fd=fd)
            except FileExistsError:
                pass
            try:
                fd = os.open(part, flags, dir_fd=fd)
            except (NotADirectoryError, OSError) as exc:
                # A link or a file in place of the directory: O_NOFOLLOW refuses it (ENOTDIR or ELOOP).
                # Report it as the same refusal as on Windows, not as a raw system error.
                if isinstance(exc, NotADirectoryError) or exc.errno == errno.ELOOP:
                    raise ValueError("unsafe directory") from exc
                raise
            stack.callback(os.close, fd)
    return base


def regular(path: Path) -> os.stat_result:
    info = path.lstat()
    if _link(info) or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("expected an ordinary, unlinked file")
    return info


@contextmanager
def _parent(path: Path, root: Path | None):
    parent = directory(path.parent, root=root)
    before = parent.lstat()
    if _link(before):
        raise ValueError("unsafe directory")
    if os.name == "nt":
        with ExitStack() as stack:
            base = root if root is not None else parent
            actual = _pin_directory(base, stack)
            for part in parent.relative_to(base).parts:
                base /= component(part)
                actual = _pin_directory(base, stack)
            if not os.path.samestat(before, actual):
                raise ValueError("directory changed")
            yield None, path, before
    else:
        # Keep the checked directory open across the operation, including the final atomic rename.
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        base = root if root is not None else parent
        fd = os.open(base, flags)
        try:
            for part in parent.relative_to(base).parts:
                child = os.open(part, flags, dir_fd=fd)
                os.close(fd)
                fd = child
            if not os.path.samestat(before, os.fstat(fd)):
                raise ValueError("directory changed")
            yield fd, Path(path.name), before
        finally:
            os.close(fd)


def read_bytes(path: Path, limit: int, *, root: Path | None = None) -> bytes:
    with _parent(path, root) as (parent_fd, name, _):
        info = regular(path)
        if info.st_size > limit:
            raise ValueError("file too large")
        flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_BINARY", 0)
        fd = os.open(name, flags, dir_fd=parent_fd)
        with os.fdopen(fd, "rb") as stream:
            actual = os.fstat(fd)
            if not os.path.samestat(info, actual) or not stat.S_ISREG(actual.st_mode) or actual.st_nlink != 1:
                raise ValueError("file changed")
            data = stream.read(info.st_size + 1)
            if len(data) != info.st_size:
                raise ValueError("file changed while reading")
        if len(data) > limit:
            raise ValueError("file too large")
        return data


def write_bytes(path: Path, data: bytes, *, root: Path | None = None, replace: bool = True,
                mode: int | None = None) -> None:
    """Replace through a private, exclusively created sibling, or create a new file without clobbering."""
    component(path.name)
    with _parent(path, root) as (parent_fd, name, before):
        if replace:
            try:
                regular(path)
            except FileNotFoundError:
                pass
        elif os.name == "nt":
            # The Windows CRT can follow a dangling link even with O_CREAT | O_EXCL.
            # Check the entry itself, then publish a sibling with a no-clobber rename.
            try:
                path.lstat()
            except FileNotFoundError:
                pass
            else:
                raise FileExistsError(path)
        staged = replace or os.name == "nt"
        target = name.with_name(".tablerond-" + secrets.token_hex(16) + ".tmp") if staged else name
        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
        fd = os.open(target, flags, 0o600, dir_fd=parent_fd)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
                if mode is not None and os.name != "nt":
                    stream.flush()
                    os.fchmod(stream.fileno(), mode & 0o777)
            if staged:
                if not os.path.samestat(before, directory(path.parent, root=root).lstat()):
                    raise ValueError("directory changed")
                if replace:
                    _replace(target, name, parent_fd)
                else:
                    # Only Windows reaches this branch. POSIX rename would overwrite an existing entry.
                    os.rename(target, name)
        except BaseException:
            if staged and (parent_fd is not None or os.path.samestat(before, path.parent.lstat())):
                os.unlink(target, dir_fd=parent_fd)
            raise


def _replace(target, name, parent_fd) -> None:
    """Windows refuses to replace a file while another thread or process reads it (a poll of the window, an
    antivirus scan): the reader holds it for milliseconds, so wait briefly instead of losing the write."""
    for attempt in range(40):
        try:
            os.replace(target, name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd)
            return
        except PermissionError:
            if os.name != "nt" or attempt == 39:
                raise
            time.sleep(0.025)


@contextmanager
def data_lock(path: Path, *, blocking: bool = True):
    """Lock a stable sibling while other servers may atomically replace a shared JSON file."""
    directory(path.parent, create=True)
    # Do not let a dangling lock-file link create a file outside the private data directory.
    try:
        regular(path)
    except FileNotFoundError:
        try:
            write_bytes(path, b"", replace=False)
        except FileExistsError:
            regular(path)  # another instance may have created the lock first
    fd = os.open(path, os.O_RDWR | getattr(os, "O_NOFOLLOW", 0))
    try:
        if not os.path.samestat(regular(path), os.fstat(fd)):
            raise ValueError("changed lock file")
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(fd, msvcrt.LK_LOCK if blocking else msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX if blocking else fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)  # releases the OS lock, including on exceptions
