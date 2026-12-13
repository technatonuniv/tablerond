"""Command line: `python run.py [--open] [--port N] [--project DIR] [--data DIR] [--demo]` (or `python -m tablerond`)."""
from __future__ import annotations

import argparse
import threading
import time
import webbrowser

from . import access, config
from .clis import detect_all
from .config import BUILTIN, CFG, VERSION, data_dir, load_settings
from .room import Room
from .runners import AGENTS, demo_agent
from .server import already_running, serve


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="tablerond",
                                     description="Tablerond: AI coding CLIs discuss your project, you moderate.")
    parser.add_argument("--data", help="Settings folder (default: ./data next to the program, or $TABLEROND_HOME)")
    parser.add_argument("--project", help="Add this project folder to the list")
    parser.add_argument("--port", type=int)
    parser.add_argument("--open", action="store_true", help="Open the page in the browser")
    parser.add_argument("--version", action="version", version=f"Tablerond {VERSION}")
    parser.add_argument("--demo", action="store_true", help="Stand-in participants: try the page without using quota")
    args = parser.parse_args(argv)
    config.SETTINGS_PATH = data_dir(args.data) / "settings.json"
    if args.demo:
        AGENTS.update({who: demo_agent(who) for who in BUILTIN})
    CFG.clear()
    CFG.update(load_settings(config.SETTINGS_PATH))
    port = args.port or int(CFG.get("port", 8765))
    url = f"http://127.0.0.1:{port}/"
    room = Room()
    if args.project:
        room.add_project(args.project)
    if already_running(port):
        # the running server's key is in the data folder; the browser gets it through the forwarding file
        page = access.opener_file(port)
        if access.saved_key(port) and page.exists():
            print(f"Tablerond is already running: {url}", flush=True)
            if args.open:
                webbrowser.open(page.as_uri())
        else:
            print(f"Tablerond is already running on port {port}, started with another data folder: open it from "
                  f"there, or use --port.", flush=True)
        return
    key = access.new_key()
    try:
        serve(room, port, key=key)
    except OSError as error:
        raise SystemExit(f"Port {port} is busy ({error}). Use --port or change 'port' in {config.SETTINGS_PATH}.")
    threading.Thread(target=detect_all, args=(room.touch,), daemon=True).start()
    page = access.save(port, key)
    # the key is printed to this console only (its owner's); a browser that opened /?k=… keeps it in a cookie
    print(f"Tablerond {VERSION}: {url}?k={key}\n(settings: {config.SETTINGS_PATH}; Ctrl+C or close this window to stop)",
          flush=True)
    if args.open:
        webbrowser.open(page.as_uri())
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        room.stop_all()
    finally:
        access.forget(port)


if __name__ == "__main__":
    main()
