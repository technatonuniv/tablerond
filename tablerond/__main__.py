"""Command line: `python run.py [--open] [--port N] [--project DIR] [--data DIR] [--demo]` (or `python -m tablerond`)."""
from __future__ import annotations

import argparse
import os
import threading
import time
import webbrowser

import json

from . import access, config, packages, providers
from .clis import detect_all
from .cli_paths import windows_value
from .config import CFG, VERSION, data_dir, load_settings
from .room import Room
from .server import already_running, serve


def main(argv: list[str] | None = None, *, desktop=None) -> None:
    parser = argparse.ArgumentParser(prog="tablerond",
                                     description="Tablerond: AI participants discuss your project, you moderate.")
    parser.add_argument("--data", help="Settings folder (default: ./data next to the program, or $TABLEROND_HOME)")
    parser.add_argument("--project", help="Add this project folder to the list")
    parser.add_argument("--port", type=int)
    parser.add_argument("--open", action="store_true", help="Open the page in the browser")
    parser.add_argument("--version", action="version", version=f"Tablerond {VERSION}")
    parser.add_argument("--demo", action="store_true", help="Stand-in participants: try the page without using quota")
    parser.add_argument("--components", action="store_true",
                        help="List the optional components (encryption, desktop, semantic) and the files they need")
    parser.add_argument("--install-component", nargs="+", metavar="NAME [FOLDER]",
                        help="Download and install an optional component (or install it from a folder with its "
                             "pinned files); every file is checked by SHA-256")
    parser.add_argument("--remove-component", metavar="NAME")
    parser.add_argument("--rollback-component", metavar="NAME", help="Return to the previously installed version")
    parser.add_argument("--browser", action="store_true",
                        help="Use the page in the browser even when the desktop window (Qt) is installed")
    parser.add_argument("--window-smoke", action="store_true", help=argparse.SUPPRESS)  # packaged build check
    if desktop:
        parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args(argv)
    if desktop:
        args.open = not args.no_browser
    if config.IS_WIN and not args.demo and not os.environ.get("CODEX_HOME"):
        home = windows_value("CODEX_HOME")
        if home and os.path.isabs(home) and os.path.isdir(home):
            os.environ["CODEX_HOME"] = home
    config.SETTINGS_PATH = data_dir(args.data) / "settings.json"
    CFG.clear()
    CFG.update(load_settings(config.SETTINGS_PATH))
    CFG["demo"] = args.demo
    if args.components or args.install_component or args.remove_component or args.rollback_component:
        try:
            if args.install_component:
                name, *folder = args.install_component
                if len(folder) > 1:
                    raise ValueError("give a component name and at most one folder")

                def show(done, total, file):
                    print(f"\r{file}: {done * 100 // max(total, 1)}% of {total // (1 << 20)} MiB", end="", flush=True)
                result = packages.install(name, folder[0]) if folder else packages.fetch(name, show)
                print()
            elif args.remove_component:
                result = packages.remove(args.remove_component)
            elif args.rollback_component:
                result = packages.rollback(args.rollback_component)
            else:
                result = packages.status()
        except (OSError, ValueError) as error:
            raise SystemExit(f"Component: {error}")
        print(json.dumps(result, indent=1, ensure_ascii=False))
        return
    packages.activate()
    if args.window_smoke and not desktop_available():
        raise SystemExit("window smoke: the desktop component (PySide6) cannot be imported")
    if not args.browser and not desktop and desktop_available():
        try:
            providers.reload_profiles()
        except (OSError, ValueError, RecursionError):
            print("API profiles unavailable. Check api.json in the data folder.", flush=True)
        room = Room()
        if args.project:
            room.add_project(args.project)
        from .desktop_app import run
        raise SystemExit(run(room, args))
    port = args.port or int(CFG.get("port", 8765))
    url = f"http://127.0.0.1:{port}/"
    if already_running(port, demo=args.demo):
        print(f"Tablerond is already running: {url}", flush=True)
        if args.open:
            webbrowser.open(access.opener_file(port).as_uri())
        return
    try:
        providers.reload_profiles()
    except (OSError, ValueError, RecursionError):
        print("API profiles unavailable. Check api.json in the data folder.", flush=True)
    room = Room()
    if args.project:
        room.add_project(args.project)
    key = access.new_key()
    try:
        server = serve(room, port, key=key, picker=desktop.pick if desktop else None)
    except OSError as error:
        raise SystemExit(f"Port {port} is busy ({error}). Use --port or change 'port' in {config.SETTINGS_PATH}.")
    threading.Thread(target=detect_all, args=(room.touch,), daemon=True).start()
    try:
        page = access.save(port, key)
        if desktop:
            desktop.run(page, args.open)
            return
        print(f"Tablerond {VERSION}: {page.as_uri()}\n(settings: {config.SETTINGS_PATH}; Ctrl+C or close this window to stop)",
              flush=True)
        if args.open:
            webbrowser.open(page.as_uri())
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        pass
    finally:
        room.stop_all()
        server.shutdown()
        server.server_close()
        access.forget(port)


def desktop_available() -> bool:
    """The Qt window runs when the desktop component (or a PySide6 the owner installed) can be imported."""
    import importlib.util
    try:
        return all(importlib.util.find_spec(name) for name in ("PySide6.QtWidgets", "PySide6.QtSvg",
                                                                "PySide6.QtNetwork"))
    except (ImportError, ValueError):
        return False


if __name__ == "__main__":
    main()
