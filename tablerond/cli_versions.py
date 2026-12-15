"""Advisory product identity and SemVer ordering, independent of automatic CLI selection."""
from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path

from . import safeio

PACKAGES = {"codex": "@openai/codex", "claude": "@anthropic-ai/claude-code", "gemini": "@google/gemini-cli"}
NOTES = {"codex": "https://github.com/openai/codex/releases",
         "claude": "https://code.claude.com/docs/en/setup",
         "gemini": "https://github.com/google-gemini/gemini-cli/releases",
         "desktop": "https://developers.openai.com/codex/changelog/"}
TAGS = {"codex": {"stable": "latest", "preview": "alpha"},
        "claude": {"stable": "stable", "latest": "latest"},
        "gemini": {"stable": "latest", "preview": "preview"}}

_NUMBER = r"(?:0|[1-9][0-9]*)"
_EXTRA = r"[a-zA-Z0-9-]+(?:\.[a-zA-Z0-9-]+)*"
SEMVER = re.compile(rf"({_NUMBER})\.({_NUMBER})\.({_NUMBER})(?:-({_EXTRA}))?(?:\+{_EXTRA})?")


def order(value):
    """Build metadata is immaterial. Numeric identifiers precede non-numeric ones."""
    if not isinstance(value, str) or len(value) > 100 or not (match := SEMVER.fullmatch(value)):
        return None
    major, minor, patch, suffix = match.groups()
    parts = []
    for item in suffix.split(".") if suffix else ():
        if item.isdigit():
            if len(item) > 1 and item.startswith("0"):
                return None
            parts.append((0, int(item)))
        else:
            parts.append((1, item))
    return int(major), int(minor), int(patch), not suffix, tuple(parts)


def stamp(path: Path):
    try:
        info = path.stat()
        if not info.st_ino:
            return ""
        identity = (os.path.normcase(str(path.resolve(strict=True))), info.st_dev, info.st_ino,
                    info.st_size, info.st_mtime_ns)
        return hashlib.sha256(repr(identity).encode()).hexdigest()
    except (OSError, ValueError, RuntimeError):
        return ""


def _desktop(path):
    parts = "/".join(path.parts).replace("\\", "/").lower()
    return ("/codex.app/contents/resources/" in parts or
            bool(re.search(r"/openai/codex/bin/(?:[a-f0-9]{16}/)?codex\.exe$", parts)
                 and "/programs/openai/codex/bin/" not in parts) or
            bool(re.search(r"/windowsapps/openai\.codex_[^/]+/", parts)))


def _gemini(path, version):
    """A bare numeric banner needs corroboration from the package owning the entry point."""
    try:
        target = path.resolve(strict=True)
        if target.suffix.lower() == ".cmd":
            root = target.parent / "node_modules/@google/gemini-cli"
            shim = safeio.read_bytes(target, 16384).decode().replace("\\", "/")
            if "node_modules/@google/gemini-cli/dist/index.js" not in shim:
                return False
            target = root / "dist/index.js"
        else:
            root = target.parent.parent
        if target != root / "dist/index.js":
            return False
        data = safeio.load_json(safeio.read_bytes(root / "package.json", 128000))
        if not isinstance(data, dict) or data.get("name") != PACKAGES["gemini"] or data.get("version") != version:
            return False
        entry = data.get("bin")
        if isinstance(entry, dict):
            entry = entry.get("gemini")
        return (entry in ("dist/index.js", "./dist/index.js") and
                target == root / "dist/index.js" and target.is_file())
    except (OSError, ValueError, RuntimeError):
        return False


def distribution(path, banner, version):
    if not order(version):
        return ""
    if banner == "codex-cli " + version:
        try:
            if _desktop(path) or _desktop(path.resolve(strict=True)):
                return "desktop"
        except (OSError, RuntimeError, ValueError):
            return ""
        return "codex"
    if banner == version + " (Claude Code)":
        return "claude"
    if banner == version and _gemini(path, version):
        return "gemini"
    return ""


class Probe(tuple):
    """Retain the existing numeric discovery order, but never drop a prerelease for update checks."""
    def __new__(cls, numbers, path, banner, label, before):
        result = super().__new__(cls, numbers)
        result.label = label
        result.stamp = before if before and before == stamp(path) else ""
        result.distribution = distribution(path, banner, label) if result.stamp else ""
        return result


def details(path, version):
    return {"exe": str(path), "version": getattr(version, "label", None) or
            (".".join(map(str, version)) if version else None),
            "distribution": getattr(version, "distribution", ""), "stamp": getattr(version, "stamp", "")}
