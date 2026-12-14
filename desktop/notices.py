"""Collect the redistributable notices from the interpreter and build environment."""
from importlib.metadata import distribution
from pathlib import Path
import sys
import sysconfig
import tkinter


def collect():
    stdlib = Path(sysconfig.get_path("stdlib"))
    license_file = next(p for p in (stdlib / "LICENSE.txt", Path(sys.base_prefix) / "LICENSE.txt") if p.is_file())
    yield "Python " + sys.version.split()[0], license_file
    tcl = Path(tkinter.Tcl().eval("info library"))
    for name in ("tcl", "tk"):
        for license_file in (tcl.parent / (name + str(tkinter.TclVersion)) / "license.terms",
                             Path("/usr/share/doc") / (name + str(tkinter.TclVersion)) / "copyright"):
            if license_file.is_file():
                yield name, license_file
                break
    for name in ["pyinstaller"] + (["certifi"] if sys.platform == "darwin" else []):
        package = distribution(name)
        yield name, next(package.locate_file(p) for p in package.files
                         if p.name.lower() in ("license", "copying.txt"))


if __name__ == "__main__":
    with open(sys.argv[1], "x", encoding="utf-8", newline="\n") as out:
        for label, src in collect():
            out.write(f"\n{label}\n{'=' * 50}\n{src.read_text('utf-8', errors='replace')}\n")
