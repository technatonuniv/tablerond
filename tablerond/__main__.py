"""Command line: `python run.py [--open] [--port N] [--project DIR] [--data DIR] [--demo]` (or `python -m tablerond`)."""
from __future__ import annotations

import argparse
import os
import threading
import time
import webbrowser

from . import access, config, providers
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
        print(f"Tablerond {VERSION}: {access.launch_url(port, key)}\n(settings: {config.SETTINGS_PATH}; Ctrl+C or close this window to stop)",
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


if __name__ == "__main__":
    main()
