"""Regenerate `tablerond/optional_lock.py`: pinned files of the optional packages for every platform.

Maintainer tool, run only when the allowlist changes (docs/CHAT_EXCHANGE.md §15). It reads public PyPI
metadata for the pinned versions and hashes the model files from a local folder downloaded at the pinned
revision; the application itself never contacts the network. Review the diff before committing.

    python tools/lock_optional.py --model <folder with model.onnx and tokenizer.json>
"""
import argparse
import hashlib
import json
from pathlib import Path
import pprint
import re
import sys
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tablerond import semantic  # noqa: E402

GROUPS = {
    "encryption": {
        "purpose": "AES-256-GCM for password-protected library archives",
        # 48.0.1 is the newest release with a macOS x86_64 (universal2) wheel; the AEAD API is the same.
        "packages": {"cryptography": {"*": "51.0.1", "macos-x64": "48.0.1"}, "cffi": "2.1.1", "pycparser": "3.12"},
    },
    "desktop": {
        "purpose": "Qt Widgets for the native desktop client",
        "packages": {"PySide6-Essentials": "6.12.1", "shiboken6": "6.12.1"},
    },
    "semantic": {
        "purpose": "Local meaning search: ONNX Runtime on the CPU with multilingual-e5-small",
        "packages": {"onnxruntime": "1.32.0", "numpy": "2.5.5"},
    },
}
LICENSES = {"cryptography": "Apache-2.0 OR BSD-3-Clause", "cffi": "MIT-0", "pycparser": "BSD-3-Clause",
            "PySide6-Essentials": "LGPL-3.0-only (Qt for Python)", "shiboken6": "LGPL-3.0-only",
            "onnxruntime": "MIT", "numpy": "BSD-3-Clause (bundled OpenBLAS: BSD-3-Clause)"}
PLATFORMS = {
    "windows-x64": [r"win_amd64"],
    "windows-arm64": [r"win_arm64"],
    "macos-arm64": [r"macosx_\d+_\d+_arm64", r"macosx_\d+_\d+_universal2"],
    "macos-x64": [r"macosx_\d+_\d+_x86_64", r"macosx_\d+_\d+_universal2"],
    "linux-x64": [r"manylinux_2_(?:17|2[0-9]|3[0-4])_x86_64", r"manylinux2014_x86_64"],
    "linux-arm64": [r"manylinux_2_(?:17|2[0-9]|3[0-9])_aarch64", r"manylinux2014_aarch64"],
}
PY = (3, 14)


def python_rank(tags: str) -> int | None:
    """cp314 first, then a stable-ABI wheel for an older CPython, then pure Python; free-threaded and newer
    interpreters are not ours."""
    py, abi = tags.split("-")[:2]
    if py == f"cp{PY[0]}{PY[1]}" and abi == f"cp{PY[0]}{PY[1]}":
        return 0
    match = re.fullmatch(r"cp3(\d+)", py)
    if match and "abi3" in abi.split(".") and int(match.group(1)) <= PY[1]:
        return 1
    if py in ("py3", "py2.py3") and abi == "none":
        return 2
    return None


def pick(files: list[dict], patterns: list[str]) -> dict | None:
    best = None
    for f in files:
        name = f["filename"]
        if not name.endswith(".whl"):
            continue
        parts = name[:-4].split("-")
        rank = python_rank("-".join(parts[-3:-1]))
        if rank is None:
            continue
        plat = parts[-1]
        if plat == "any":
            score = (rank, 9)
        else:
            hits = [i for i, p in enumerate(patterns) if any(re.fullmatch(p, t) for t in plat.split("."))]
            if not hits:
                continue
            score = (rank, hits[0])
        if best is None or score < best[0]:
            best = (score, f)
    return best and {"file": best[1]["filename"], "url": best[1]["url"], "size": best[1]["size"],
                     "sha256": best[1]["digests"]["sha256"]}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True, type=Path)
    args = ap.parse_args()
    lock = {}
    for group, spec in GROUPS.items():
        entry = {"purpose": spec["purpose"], "packages": {}, "wheels": {p: [] for p in PLATFORMS}}
        for name, versions in spec["packages"].items():
            versions = versions if isinstance(versions, dict) else {"*": versions}
            entry["packages"][name] = {"version": versions["*"], "license": LICENSES[name],
                                       **({"per_platform": {k: v for k, v in versions.items() if k != "*"}}
                                          if len(versions) > 1 else {})}
            metas = {v: json.load(urllib.request.urlopen(f"https://pypi.org/pypi/{name}/{v}/json", timeout=60))
                     for v in set(versions.values())}
            for plat, patterns in PLATFORMS.items():
                version = versions.get(plat, versions["*"])
                chosen = pick(metas[version]["urls"], patterns)
                entry["wheels"][plat].append(chosen and {"package": name, "version": version, **chosen})
        # A platform is supported only when every package of the group has a wheel for it.
        entry["wheels"] = {p: w for p, w in entry["wheels"].items() if all(w)}
        lock[group] = entry
    lock["semantic"]["model"] = {
        "name": semantic.MODEL, "revision": semantic.REVISION, "license": "MIT",
        "files": [{"file": name, "url": f"https://huggingface.co/{semantic.MODEL}/resolve/{semantic.REVISION}/onnx/{name}",
                   "size": (args.model / name).stat().st_size, "sha256": sha256(args.model / name)}
                  for name in semantic.FILES]}
    text = ('"""Pinned files of the optional packages. Generated by tools/lock_optional.py; do not edit."""\n\n'
            "LOCK = " + pprint.pformat(lock, width=110, sort_dicts=False) + "\n")
    (ROOT / "tablerond" / "optional_lock.py").write_bytes(text.encode())
    for group, entry in lock.items():
        print(group, "platforms:", ", ".join(entry["wheels"]))


if __name__ == "__main__":
    main()
