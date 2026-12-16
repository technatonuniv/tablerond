"""Build on the target OS. Only the build environment needs PyInstaller."""
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "desktop"
MAC = sys.platform == "darwin"
WIN = os.name == "nt"
ARCH = "arm64" if platform.machine().lower() in ("arm64", "aarch64") else "x64"


def build(out: Path, *, app=False):
    work = out / ("bundle" if app else "portable")
    work.mkdir(parents=True)
    icon = ASSETS / ("Tablerond.icns" if MAC else "Tablerond.ico")
    cmd = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--noupx", "--log-level", "WARN",
           "--name", "Tablerond", "--paths", str(ROOT), "--distpath", str(work),
           "--specpath", str(work), "--workpath", str(work / "build"),
           "--onedir" if app else "--onefile"]
    if WIN or app:
        cmd.extend(["--windowed", "--icon", str(icon)])
    if app:
        cmd.extend(["--osx-bundle-identifier", "org.tablerond.desktop"])
    # The Qt window is the normal client of a standalone build: bundle the pinned PySide6 (QtWidgets, QtSvg,
    # QtNetwork for the single-instance socket) and the desktop modules that are imported by name.
    cmd.extend(["--hidden-import", "PySide6.QtSvg", "--hidden-import", "PySide6.QtNetwork"])
    for module in sorted(p.stem for p in (ROOT / "tablerond").glob("desktop_*.py")):
        cmd.extend(["--hidden-import", "tablerond." + module])
    cmd.extend(["--add-data", f"{ASSETS / 'Tablerond.png'}{os.pathsep}desktop"])
    for src, dst in [(ROOT / "web", "web"), (ROOT / "guides", "guides"), (ASSETS / "launcher.png", ".")]:
        cmd.extend(["--add-data", f"{src}{os.pathsep}{dst}"])
    cmd.extend(["--add-data", f"{out / 'notices.txt'}{os.pathsep}.",
                "--add-data", f"{ROOT / 'LICENSE'}{os.pathsep}."])
    if MAC:
        import certifi
        cmd.extend(["--add-data", f"{certifi.where()}{os.pathsep}."])
    subprocess.run([*cmd, str(ASSETS / "launcher.py")], cwd=ROOT, check=True)
    return work / ("Tablerond.exe" if WIN else "Tablerond")


def main():
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True, exist_ok=False)
    subprocess.run([sys.executable, str(ASSETS / "notices.py"), str(out / "notices.txt")], check=True)
    exe = build(out)
    stage = out / "stage"
    stage.mkdir()
    if WIN:
        shutil.copy2(exe, stage / "Tablerond.exe")
    elif MAC:
        build(out, app=True)
        shutil.copy2(exe, stage / f"Tablerond-macOS-{ARCH}")
    else:
        shutil.copy2(exe, stage / "Tablerond-Linux")
        appdir = out / "AppDir"
        appdir.mkdir()
        shutil.copy2(exe, appdir / "AppRun")
        shutil.copy2(ASSETS / "Tablerond.png", appdir)
        shutil.copy2(ASSETS / "Tablerond.desktop", appdir)


if __name__ == "__main__":
    main()
