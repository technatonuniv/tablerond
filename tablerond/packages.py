"""Optional components from the reviewed allowlist (docs/CHAT_EXCHANGE.md §15): encryption, desktop, semantic.

Installation happens only on the owner's action. By default the application downloads the pinned files
itself (`fetch`): HTTPS only, from the URLs in the lock, resumable after an interruption, with progress and
cancel; an offline machine can instead use a folder holding the same files. Either way every file is
checked against `optional_lock.LOCK` for this platform by size and SHA-256 before anything is unpacked,
so a changed or substituted download is rejected. Wheels are unpacked (never executed) into a private staging
folder under `data/packages/`, then published by an atomic rename into `<group>/<lock digest>/`, and
`active.json` names the published version. The previous version stays until the next install, so a
failed or unwanted update is rolled back by `rollback`. Nothing is written to the user profile or the
interpreter's site-packages, and nothing is downloaded in the background or without that action.

`activate` adds the active versions to `sys.path` at startup, before anything imports them.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import shutil
import sys
import threading
import time
import urllib.parse
import urllib.request
import uuid
import zipfile

from . import config
from .optional_lock import LOCK

_lock = threading.Lock()
_active: dict[str, Path] = {}


def platform_key() -> str | None:
    machine = platform.machine().lower()
    arch = {"amd64": "x64", "x86_64": "x64", "arm64": "arm64", "aarch64": "arm64"}.get(machine)
    system = {"win32": "windows", "darwin": "macos", "linux": "linux"}.get(sys.platform)
    return f"{system}-{arch}" if arch and system else None


def home() -> Path:
    return config.storage() / "packages"


def _digest(group: str, plat: str) -> str:
    entry = LOCK[group]
    pinned = {"wheels": entry["wheels"].get(plat), "model": entry.get("model")}
    return hashlib.sha256(json.dumps(pinned, sort_keys=True).encode()).hexdigest()[:16]


def files(group: str, plat: str | None = None) -> list[dict]:
    """The pinned files this platform needs for `group`, wheels first, with name, size, hash and source."""
    plat = plat or platform_key()
    entry = LOCK[group]
    if plat not in entry["wheels"]:
        return []
    out = [{"kind": "wheel", **w} for w in entry["wheels"][plat]]
    out += [{"kind": "model", **m} for m in (entry.get("model") or {}).get("files", [])]
    return out


def _state() -> dict:
    try:
        return json.loads((home() / "active.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_state(state: dict) -> None:
    home().mkdir(parents=True, exist_ok=True)
    tmp = home() / f"active.{uuid.uuid4().hex}.tmp"
    tmp.write_text(json.dumps(state, indent=1, sort_keys=True), encoding="utf-8")
    os.replace(tmp, home() / "active.json")


def installed(group: str) -> Path | None:
    """The folder of the active, current version of `group`, or None."""
    entry = _state().get(group)
    plat = platform_key()
    if not entry or not plat or entry.get("digest") != _digest(group, plat):
        return None
    folder = home() / group / entry["digest"]
    return folder if folder.is_dir() else None


def model_dir() -> Path | None:
    folder = installed("semantic")
    return folder / "model" if folder else None


def status() -> list[dict]:
    plat = platform_key()
    state = _state()
    out = []
    for group, entry in LOCK.items():
        need = files(group, plat)
        current = installed(group)
        out.append({
            "group": group, "purpose": entry["purpose"], "platform": plat, "supported": bool(need),
            "packages": entry["packages"], "model": {k: v for k, v in (entry.get("model") or {}).items() if k != "files"},
            "files": [{k: f[k] for k in ("kind", "file", "size", "sha256", "url")} for f in need],
            "download_size": sum(f["size"] for f in need),
            "installed": bool(current), "active": current is not None and group in _active,
            "outdated": bool(state.get(group)) and current is None,
            "rollback": bool(state.get(group, {}).get("previous")),
            "installed_at": state.get(group, {}).get("at"),
        })
    return out


def _sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _locate(folder: Path, name: str, depth: int = 3) -> Path | None:
    """`name` in `folder` or a subfolder up to `depth` levels, so a download folder works as it is."""
    level = [Path(folder)]
    for _ in range(depth + 1):
        nxt = []
        for d in level:
            if (d / name).is_file():
                return d / name
            try:
                nxt += [c for c in d.iterdir() if c.is_dir() and not c.is_symlink()]
            except OSError:
                continue
        level = nxt
    return None


def missing(group: str, folder: Path) -> list[dict]:
    """Pinned files absent from `folder` or different from the lock (by size, then hash)."""
    out = []
    for f in files(group):
        path = _locate(folder, f["file"])
        if path is None:
            out.append({**f, "problem": "missing"})
        elif path.stat().st_size != f["size"] or _sha256(path) != f["sha256"]:
            out.append({**f, "problem": "different"})
    return out


class Cancelled(Exception):
    """The owner stopped a download; the partial file stays and the next attempt resumes it."""


# The lock's sources; redirects (CDNs of these hosts) must stay on HTTPS. The SHA-256 check is what makes
# the bytes trustworthy, the host list only keeps a damaged lock from fetching elsewhere.
HOSTS = ("files.pythonhosted.org", "huggingface.co")
CHUNK = 1 << 20


class _HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).scheme != "https":
            raise ValueError("a download was redirected away from HTTPS")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def downloads() -> Path:
    return home() / "downloads"


def _fetch_file(f: dict, folder: Path, progress, done: int, total: int, cancel) -> None:
    final = folder / f["file"]
    if final.is_file() and final.stat().st_size == f["size"] and _sha256(final) == f["sha256"]:
        return
    url = urllib.parse.urlsplit(f["url"])
    if url.scheme != "https" or url.hostname not in HOSTS:
        raise ValueError(f"{f['file']}: the pinned source is not an allowed HTTPS host")
    part = folder / (f["file"] + ".part")
    have = part.stat().st_size if part.is_file() else 0
    if have > f["size"]:
        part.unlink()
        have = 0
    opener = urllib.request.build_opener(_HttpsOnly())
    request = urllib.request.Request(f["url"], headers={"User-Agent": "Tablerond", **(
        {"Range": f"bytes={have}-"} if have else {})})
    with opener.open(request, timeout=60) as response:
        if have and response.status != 206:
            have = 0  # the server ignored the range: start over
        with open(part, "ab" if have else "wb") as out:
            while True:
                if cancel is not None and cancel.is_set():
                    raise Cancelled()
                block = response.read(CHUNK)
                if not block:
                    break
                out.write(block)
                have += len(block)
                if have > f["size"]:
                    break
                if progress:
                    progress(done + have, total, f["file"])
    if have != f["size"] or _sha256(part) != f["sha256"]:
        part.unlink(missing_ok=True)
        raise ValueError(f"{f['file']} does not match the pinned SHA-256; it was discarded")
    os.replace(part, final)


def fetch(group: str, progress=None, cancel=None) -> dict:
    """Download what this platform needs for `group`, verify it and install it. Files already downloaded
    and verified are reused; a broken connection resumes on the next attempt."""
    need = files(group)
    if not need:
        raise ValueError(f"{group} has no pinned files for this platform ({platform_key()})")
    folder = downloads() / group
    folder.mkdir(parents=True, exist_ok=True)
    total, done = sum(f["size"] for f in need), 0
    for f in need:
        _fetch_file(f, folder, progress, done, total, cancel)
        done += f["size"]
        if progress:
            progress(done, total, f["file"])
    result = install(group, folder)
    shutil.rmtree(folder, ignore_errors=True)  # unpacked copies are what is used; no second copy kept
    return result


def _unpack_wheel(wheel: Path, target: Path) -> None:
    """Unpack a verified wheel. Member names stay inside `target` (no absolute paths, drives or `..`)."""
    with zipfile.ZipFile(wheel) as archive:
        for info in archive.infolist():
            name = PurePosixPath(info.filename)
            if name.is_absolute() or ".." in name.parts or ":" in info.filename or "\\" in info.filename:
                raise ValueError(f"unsafe path in {wheel.name}")
            # Scripts and headers of a wheel's data directory are not needed to import the package.
            if name.parts and name.parts[0].endswith(".data") and len(name.parts) > 1 and name.parts[1] != "purelib" \
                    and name.parts[1] != "platlib":
                continue
            if name.parts and name.parts[0].endswith(".data"):
                name = PurePosixPath(*name.parts[2:])
            dest = target.joinpath(*name.parts)
            if info.is_dir():
                dest.mkdir(parents=True, exist_ok=True)
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as src, open(dest, "xb") as out:
                shutil.copyfileobj(src, out, 1 << 20)
            mode = (info.external_attr >> 16) & 0o777
            if mode & 0o111 and os.name != "nt":
                dest.chmod(mode)


def install(group: str, folder: Path) -> dict:
    """Verify every pinned file in `folder`, unpack into staging and publish atomically."""
    if group not in LOCK:
        raise ValueError("unknown component")
    plat = platform_key()
    need = files(group, plat)
    if not need:
        raise ValueError(f"{group} has no pinned files for this platform ({plat})")
    if not Path(folder).is_dir():
        raise ValueError("choose the folder with the downloaded files")
    problems = missing(group, folder)
    if problems:
        raise ValueError("files are missing or differ from the pinned versions: " +
                         ", ".join(f"{p['file']} ({p['problem']})" for p in problems))
    digest = _digest(group, plat)
    with _lock:
        base = home() / group
        base.mkdir(parents=True, exist_ok=True)
        final = base / digest
        if not final.is_dir():
            staging = base / f".staging-{uuid.uuid4().hex}"
            try:
                staging.mkdir()
                for f in need:
                    source = _locate(folder, f["file"])
                    if f["kind"] == "wheel":
                        _unpack_wheel(source, staging / "lib")
                    else:
                        (staging / "model").mkdir(exist_ok=True)
                        shutil.copyfile(source, staging / "model" / f["file"])
                        if _sha256(staging / "model" / f["file"]) != f["sha256"]:
                            raise ValueError(f"{f['file']} changed while copying")
                (staging / "lock.json").write_text(json.dumps({"group": group, "platform": plat, "files": need},
                                                              indent=1), encoding="utf-8")
                os.replace(staging, final)
            finally:
                if staging.exists():
                    shutil.rmtree(staging, ignore_errors=True)
        state = _state()
        old = state.get(group)
        state[group] = {"digest": digest, "at": time.time(),
                        "previous": old["digest"] if old and old.get("digest") != digest else (old or {}).get("previous")}
        _save_state(state)
    # A component that was not loaded yet works at once; replacing a loaded one, or the desktop client,
    # takes effect after a restart.
    was_active = group in _active
    activate()
    return {"group": group, "installed": True, "restart": was_active or group == "desktop"}


def rollback(group: str) -> dict:
    """Make the previous installed version active again (it must still pass the current lock to load)."""
    with _lock:
        state = _state()
        entry = state.get(group)
        if not entry or not entry.get("previous") or not (home() / group / entry["previous"]).is_dir():
            raise ValueError("no previous version to return to")
        state[group] = {"digest": entry["previous"], "at": time.time(), "previous": entry["digest"]}
        _save_state(state)
    return {"group": group, "restart": True}


def remove(group: str) -> dict:
    """Deactivate and delete every unpacked version of `group`; takes effect after a restart."""
    with _lock:
        state = _state()
        state.pop(group, None)
        _save_state(state)
        target = home() / group
        if target.is_dir() and group not in _active:
            shutil.rmtree(target, ignore_errors=True)
    return {"group": group, "restart": group in _active}


def clean() -> None:
    """Leftover staging folders and inactive versions other than the rollback target."""
    state = _state()
    for group in LOCK:
        base = home() / group
        if not base.is_dir() or group in _active:
            continue
        keep = {state.get(group, {}).get("digest"), state.get(group, {}).get("previous")}
        for child in base.iterdir():
            if child.name.startswith(".staging-") or child.name not in keep:
                shutil.rmtree(child, ignore_errors=True)


def activate() -> list[str]:
    """Put the active components on `sys.path`; called once at startup before they are imported."""
    try:
        clean()
    except OSError:
        pass
    done = []
    for group in LOCK:
        folder = installed(group)
        if folder is None or group in _active:
            continue
        lib = folder / "lib"
        if lib.is_dir():
            sys.path.append(str(lib))
            if os.name == "nt":
                # Native modules of these wheels load their DLLs from their own package folders.
                for sub in ("PySide6", "shiboken6", "onnxruntime/capi", "numpy.libs", "cryptography"):
                    if (lib / sub).is_dir():
                        os.add_dll_directory(str(lib / sub))
        _active[group] = folder
        done.append(group)
    return done
