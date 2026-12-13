"""Command line: `python run.py [--open] [--port N] [--project DIR] [--data DIR] [--demo]` (or `python -m tablerond`)."""
from __future__ import annotations

import argparse
import threading
import time
import webbrowser

from . import config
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
        print(f"Tablerond is already running: {url}", flush=True)
        if args.open:
            webbrowser.open(url)
        return
    try:
        serve(room, port)
    except OSError as error:
        raise SystemExit(f"Port {port} is busy ({error}). Use --port or change 'port' in {config.SETTINGS_PATH}.")
    threading.Thread(target=detect_all, args=(room.touch,), daemon=True).start()
    print(f"Tablerond {VERSION}: {url}  (settings: {config.SETTINGS_PATH}; Ctrl+C or close this window to stop)",
          flush=True)
    if args.open:
        webbrowser.open(url)
    try:
        while True:
            time.sleep(3600)
    except KeyboardInterrupt:
        room.stop_all()


if __name__ == "__main__":
    main()
