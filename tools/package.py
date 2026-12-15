"""Build the three portable downloads from a committed Git tree, without reading local settings."""
import argparse
import gzip
import hashlib
import io
from pathlib import Path
import re
import stat
import subprocess
import tarfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
COMMON = {"run.py", "LICENSE", "README.md", "README.ru.md", "CHANGELOG.md", "AGENTS.md", "docs/API_PROVIDERS.md",
          "docs/ARCHITECTURE.md", "docs/REFERENCE.md", "docs/ROADMAP.md"}
LAUNCHERS = {"Windows": {"Start-Tablerond.cmd", "Start-Tablerond.ps1"},
             "macOS": {"start.sh"}, "Linux": {"start.sh"}}
RUNTIME = re.compile(r"tablerond/\w+\.py|web/[\w-]+\.(?:js|html|css|svg)|web/locales/[\w-]+\.json|guides/[\w-]+\.md")


def sources(tree):
    if tree != "HEAD" and not re.fullmatch("[a-f0-9]{40,64}", tree):
        raise ValueError("expected HEAD or a full object ID")
    files = {}
    raw = subprocess.check_output(["git", "archive", "--format=tar", tree], cwd=ROOT)
    required = COMMON.union(*LAUNCHERS.values())
    with tarfile.open(fileobj=io.BytesIO(raw), mode="r:") as archive:
        for entry in archive:
            name = entry.name
            if name not in required and not RUNTIME.fullmatch(name):
                continue
            if not entry.isfile() or name in files:
                raise ValueError(f"unexpected archive entry {name}")
            data = archive.extractfile(entry).read()
            if name.endswith((".ps1", ".cmd")):
                data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
            files[name] = data
    missing = required.difference(files)
    if missing:
        raise ValueError(f"missing files {sorted(missing)}")
    version = re.search(rb'^VERSION = "(\d+\.\d+\.\d+)"$', files["tablerond/config.py"], re.M)
    return version[1].decode("ascii"), files


def make_zip(path, contents):
    with zipfile.ZipFile(path, "x") as archive:
        for name, data, mode in contents:
            info = zipfile.ZipInfo(name)
            info.create_system = 3  # Store Unix execute bits for macOS even when building on Windows.
            info.external_attr = (stat.S_IFREG | mode) << 16
            archive.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)


def make_tar(path, contents):
    with path.open("xb") as dest, gzip.GzipFile(filename="", mode="wb", fileobj=dest, mtime=0) as compressed:
        with tarfile.open(fileobj=compressed, mode="w") as archive:
            for name, data, mode in contents:
                info = tarfile.TarInfo(name)
                info.mode, info.size = mode, len(data)
                archive.addfile(info, io.BytesIO(data))


def build(output, tree):
    version, files = sources(tree)
    output.mkdir(parents=True, exist_ok=False)
    checksums = []
    for system, launchers in LAUNCHERS.items():
        name = f"Tablerond-{version}"
        selected = {k: v for k, v in files.items() if k in COMMON or k in launchers or RUNTIME.fullmatch(k)}
        if system == "macOS":
            selected["Start-Tablerond.command"] = selected["start.sh"]
        contents = [(f"{name}/{key}", data, 0o755 if key.endswith((".sh", ".command")) else 0o644)
                    for key, data in sorted(selected.items())]
        is_tar = system == "Linux"
        path = output / (f"{name}-{system}" + (".tar.gz" if is_tar else ".zip"))
        (make_tar if is_tar else make_zip)(path, contents)
        checksums.append(f"{hashlib.sha256(path.read_bytes()).hexdigest()}  {path.name}\n")
    (output / "SHA256SUMS.txt").write_text("".join(checksums), encoding="ascii", newline="\n")
    print("".join(checksums), end="")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="New folder for release files")
    parser.add_argument("--tree", default="HEAD")
    args = parser.parse_args()
    build(args.output, args.tree)
