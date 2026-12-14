"""Assemble the universal ZIP from the four tested native builds, preserving Unix execute bits."""
from pathlib import Path
import hashlib
import shutil
import stat
import sys
import zipfile


def assemble(builds, version):
    output = Path("release")
    output.mkdir()
    prefix = f"Tablerond-{version}"
    with zipfile.ZipFile(output / f"{prefix}-Portable.zip", "x") as archive:
        def add(source, name, executable=True):
            info = zipfile.ZipInfo(f"Tablerond/{name}")
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | (0o755 if executable else 0o644)) << 16
            archive.writestr(info, source.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)

        add(builds / "windows-x64/Tablerond.exe", "Tablerond.exe")
        add(builds / "linux-x64/Tablerond-Linux", "Tablerond-Linux")
        add(Path("desktop/Tablerond-macOS.command"), "Tablerond-macOS.command")
        for arch in ("arm64", "x64"):
            name = f"Tablerond-macOS-{arch}"
            add(builds / f"macos-{arch}" / name, "runtime/" + name)
        for doc in ("LICENSE", "desktop/START-HERE.txt"):
            add(Path(doc), Path(doc).name, False)
        for folder in ("macos-x64", "macos-arm64", "windows-x64", "linux-x64"):
            add(builds / folder / "notices.txt", f"runtime/{folder}-notices.txt", False)

    for folder, suffix in (("macos-arm64", "macOS-arm64.dmg"), ("macos-x64", "macOS-x64.dmg"),
                           ("linux-x64", "Linux-x64.AppImage"), ("windows-x64", "Windows-x64-Setup.exe")):
        path = builds / folder / f"{prefix}-{suffix}"
        shutil.copyfile(path, output / path.name)
    sums = "".join(f"{hashlib.sha256(p.read_bytes()).hexdigest()}  {p.name}\n" for p in sorted(output.iterdir()))
    (output / "SHA256SUMS.txt").write_text(sums, "ascii", newline="\n")
    print(sums)


if __name__ == "__main__":
    assemble(Path(sys.argv[1]), sys.argv[2])
