"""Desktop client core: in-process access to the application handlers, background requests, texts and icons.

The Qt window calls the same Python handlers as the HTTP adapter (`server.routes`), so every action passes the
same validation, policy and audit code. There is no listener: the process that owns the window is the owner.
Rules for every desktop module:
- only the GUI thread touches widgets; handlers run in `Requests` workers and come back through a signal;
- a result is delivered only while its owner widget exists and its ticket is still the latest for that slot;
- data crosses threads as plain JSON values (copied), never as live objects.
"""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path
from typing import Any, Callable

from PySide6.QtCore import QByteArray, QObject, QRectF, QRunnable, QSize, Qt, QThreadPool, Signal
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QApplication, QWidget
import shiboken6

from . import config, languages
from .config import CFG
from .room import Room


class Backend:
    """The application services and their handlers, created once per process."""

    def __init__(self, room: Room, picker=None):
        from .cli_updates import Updates
        from .library_service import LibraryService
        from .server import routes
        from .team_service import Teams
        from .workspaces import Workspaces
        self.room = room
        self.updates = Updates(demo=bool(CFG.get("demo")))
        self.teams = Teams(room, self.updates)
        self.copies = Workspaces(self.teams)
        self.library = LibraryService(room)
        self.get, self.post = routes(room, picker=picker, updates=self.updates, teams=self.teams,
                                     copies=self.copies, library=self.library)
        threading.Thread(target=self.updates.automatic, daemon=True).start()

    def call(self, route: str, data: dict | None = None, *, method: str | None = None) -> Any:
        """Run one handler. The data goes through JSON as over HTTP: same types, no shared objects.
        GET handlers receive string values like a parsed query."""
        data = json.loads(json.dumps(data or {}, ensure_ascii=False))
        if method == "GET" or (method is None and route in self.get and route not in self.post):
            query = {k: v if isinstance(v, str) else json.dumps(v) if isinstance(v, (dict, list)) else
                     ("true" if v is True else "false" if v is False else str(v)) for k, v in data.items()
                     if v is not None}
            result = self.get[route](query)
        elif route in self.post:
            result = self.post[route](data)
        else:
            raise KeyError("unknown action")
        return json.loads(json.dumps(result if result is not None else {}, ensure_ascii=False, allow_nan=False))

    def export_chat(self, query: dict) -> tuple[bytes, str, str]:
        from .server import export_chat
        return export_chat(self.room, query)

    def attachment(self, query: dict) -> tuple[bytes, str]:
        from .server import chat_attachment
        return chat_attachment(self.room, query)

    def artifact(self, query: dict) -> bytes:
        return self.copies.artifact(query)

    def close(self) -> None:
        for service in (self.updates, self.teams, self.library):
            try:
                service.close()
            except Exception:  # closing must reach every service
                pass


# --- texts --------------------------------------------------------------------------------------------------

_FIELD = re.compile(r"\{(\w+)\}")
# Strings used only by the desktop client during development; the locale pack's "desktop" group wins.
_DEV_TEXT: dict[str, tuple[str, str]] = {}


def register(table: dict[str, tuple[str, str]]) -> None:
    """Add (English, Russian) desktop strings that are not in the locale packs yet."""
    _DEV_TEXT.update(table)


def fill(template: str, args: dict | None = None) -> str:
    if not args:
        return template
    return _FIELD.sub(lambda m: str(args[m.group(1)]) if m.group(1) in args else m.group(0), template)


class Text:
    """Translated strings from the shared locale packs (the same ones the page uses)."""

    def __init__(self, lang: str):
        self.lang = lang if lang in languages.LANGUAGES else "en"
        self.pack = languages.pack(self.lang)
        self.english = languages.pack("en")
        self.rtl = self.lang in languages.RTL

    def _get(self, group: str, key: str, args: dict | None) -> str:
        value = self.pack.get(group, {}).get(key) or self.english.get(group, {}).get(key)
        if value is None and group == "desktop" and key in _DEV_TEXT:
            value = _DEV_TEXT[key][1 if self.lang == "ru" else 0]
        return fill(value if isinstance(value, str) else key, args)

    def ui(self, key: str, **args) -> str:
        return self._get("ui", key, args)

    def lib(self, key: str, **args) -> str:
        return self._get("library", key, args)

    def team(self, key: str, **args) -> str:
        return self._get("team", key, args)

    def demo(self, key: str, **args) -> str:
        return self._get("teamDemo", key, args)

    def desk(self, key: str, **args) -> str:
        return self._get("desktop", key, args)

    def system(self, key: str, **args) -> str:
        return self._get("text", key, args)

    def error(self, error: BaseException | str) -> str:
        """An error from a handler: a known key in any group is shown translated, anything else as is."""
        message = error.args[0] if isinstance(error, BaseException) and error.args else str(error)
        message = str(message)
        for group in ("library", "team", "ui", "desktop"):
            if message in self.pack.get(group, {}) or message in self.english.get(group, {}):
                return self._get(group, message, None)
        return self.ui("errorPrefix", e=message) if "errorPrefix" in self.english["ui"] else message

    def has(self, group: str, key: str) -> bool:
        return key in self.english.get(group, {})


# --- icons --------------------------------------------------------------------------------------------------

# The page's 16×16 stroke icons (web/app.js ICONS); tests keep both copies equal.
ICONS = {
    "check": "M2.8 8.3l3.3 3.2L13.3 4.5",
    "help": "M14.4 8A6.4 6.4 0 1 1 1.6 8a6.4 6.4 0 0 1 12.8 0M6 6a2 2 0 1 1 3.3 1.5C8.5 8 8 8.3 8 9.2M8 11.6h.01",
    "plus": "M8 3v10M3 8h10", "chev": "M4 6l4 4 4-4", "x": "M4 4l8 8M12 4l-8 8",
    "menu": "M2.5 4.5h11M2.5 8h11M2.5 11.5h11",
    "pause": "M5.5 3.5v9M10.5 3.5v9", "play": "M5 3.2l7.5 4.8L5 12.8z", "stop": "M4 4h8v8H4z",
    "send": "M2.5 8h10M8.5 4l4 4-4 4",
    "panel": "M2.5 3.5h11v9h-11zM10 3.5v9", "copy": "M5.5 5.5h7v7h-7zM3.5 10.5v-7h7",
    "folder": "M2 4.5h4l1.5 1.5H14v6.5H2z",
    "refresh": "M13 8a5 5 0 1 1-1.5-3.5M13 3v2.5h-2.5",
    "clip": "M10.5 5l-4.2 4.2a1.2 1.2 0 0 0 1.7 1.7l4.6-4.6a2.6 2.6 0 0 0-3.7-3.7L4.3 7.2a4 4 0 0 0 5.7 5.7l3.3-3.3",
    "link": "M7 9a2.5 2.5 0 0 0 3.5 0l2-2A2.5 2.5 0 0 0 9 3.5L8 4.5M9 7a2.5 2.5 0 0 0-3.5 0l-2 2A2.5 2.5 0 0 0 7 12.5l1-1",
    "quote": "M3 5.5h4v4H4.5L3 12zM9 5.5h4v4h-2.5L9 12z", "pin": "M8 10.5V14M5 10.5h6l-1-2.5V3.5H6V8z",
    "redo": "M12.5 5.5H6a3 3 0 0 0 0 6h4M10 3l2.5 2.5L10 8",
    "doc": "M4 2.5h5l3 3v8H4zM9 2.5v3h3M6 8.5h4M6 11h4",
    "search": "M7 11.5a4.5 4.5 0 1 1 0-9 4.5 4.5 0 0 1 0 9zM10.3 10.3L13.5 13.5",
    "down": "M8 3v8M4.5 7.5L8 11l3.5-3.5M3 13.5h10", "bolt": "M9 2L4 9h4l-1 5 5-7H8z",
    "bell": "M4 11V7.5a4 4 0 0 1 8 0V11l1 1.5H3zM6.5 14h3",
    "belloff": "M4 11V7.5a4 4 0 0 1 8 0V11l1 1.5H3zM6.5 14h3M2.5 2.5l11 11",
    "fork": "M5 2.5v4.5a3 3 0 0 0 3 3h0a3 3 0 0 1 3 3v.5M11 2.5v4M5 7v6.5",
    "edit": "M3 13l.6-2.6L10.5 3.5l2 2-6.9 6.9zM9.5 4.5l2 2",
    "trash": "M3 4.5h10M6.5 4.5V3h3v1.5M4.5 4.5l.7 9h5.6l.7-9",
    "scale": "M8 2.5v11M5 13.5h6M3 5h10M3 5l-1.5 4a1.8 1.8 0 0 0 3 0zM13 5l-1.5 4a1.8 1.8 0 0 0 3 0z",
    "list": "M6 4h7.5M6 8h7.5M6 12h7.5M2.5 4h.5M2.5 8h.5M2.5 12h.5", "branch": "M5 3v10M11 3v3a3 3 0 0 1-3 3H5",
}
# Desktop-only shapes in the same style.
EXTRA_ICONS = {
    "chat": "M2.5 3.5h11v7h-6l-3 2.5v-2.5h-2z",
    "library": "M3 2.5h2.5v11H3zM6.5 2.5H9v11H6.5zM10 3.2l2.3-.7 2.2 10.4-2.3.6z",
    "team": "M5.5 7a2 2 0 1 0 0-4 2 2 0 0 0 0 4zM2 13a3.5 3.5 0 0 1 7 0M11 7.5a1.7 1.7 0 1 0 0-3.4 1.7 1.7 0 0 0 0 3.4zM10 10a3 3 0 0 1 4.5 2.6",
    "gear": "M8 10.2a2.2 2.2 0 1 0 0-4.4 2.2 2.2 0 0 0 0 4.4zM8 1.8v1.7M8 12.5v1.7M1.8 8h1.7M12.5 8h1.7M3.6 3.6l1.2 1.2M11.2 11.2l1.2 1.2M3.6 12.4l1.2-1.2M11.2 4.8l1.2-1.2",
    "split": "M2.5 3.5h11v9h-11zM8 3.5v9",
    "window": "M2.5 3.5h11v9h-11zM2.5 6h11",
}


def icon(name: str, color: QColor | str | None = None, size: int = 32) -> QIcon:
    """A QIcon drawn from the shared path data in the current text colour."""
    path = ICONS.get(name) or EXTRA_ICONS.get(name)
    if not path:
        return QIcon()
    if color is None:
        app = QApplication.instance()
        color = app.palette().windowText().color() if app else QColor("#444")
    color = QColor(color).name()
    filled = "currentColor" if name in ("play", "stop") else "none"
    svg = (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 16 16"><path d="{path}" fill="{filled}" '
           f'stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"/></svg>'
           ).replace("currentColor", color)
    renderer = QSvgRenderer(QByteArray(svg.encode()))
    pixmap = QPixmap(QSize(size, size))
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter, QRectF(0, 0, size, size))
    painter.end()
    return QIcon(pixmap)


# --- background requests ------------------------------------------------------------------------------------

class _Job(QRunnable):
    def __init__(self, hub: "Requests", ticket: int, fn: Callable[[], Any]):
        super().__init__()
        self.hub, self.ticket, self.fn = hub, ticket, fn
        self.setAutoDelete(True)

    def run(self):
        try:
            result, error = self.fn(), None
        except Exception as exc:  # delivered to the caller's error handler on the GUI thread
            result, error = None, exc
        self.hub._finished.emit(self.ticket, result, error)


class Requests(QObject):
    """Runs handlers in a bounded pool and delivers the result on the GUI thread.

    `slot` names a place in the UI ("chat:<key>", "library-search"): a newer request for the same slot makes
    older results stale, so a late answer never overwrites a newer view. Without a slot every result is kept.
    """

    _finished = Signal(int, object, object)
    failed = Signal(str)  # an error nobody handled, already translated

    def __init__(self, backend: Backend, text: Text, threads: int = 6):
        super().__init__()
        self.backend, self.text = backend, text
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(threads)
        self._next = 0
        self._pending: dict[int, tuple] = {}
        self._latest: dict[str, int] = {}
        self._finished.connect(self._deliver, Qt.ConnectionType.QueuedConnection)

    def call(self, route: str, data: dict | None = None, done: Callable | None = None, fail: Callable | None = None,
             *, owner: QWidget | QObject | None = None, slot: str | None = None, method: str | None = None) -> int:
        return self.run(lambda: self.backend.call(route, data, method=method), done, fail, owner=owner, slot=slot)

    def run(self, fn: Callable[[], Any], done: Callable | None = None, fail: Callable | None = None, *,
            owner: QWidget | QObject | None = None, slot: str | None = None) -> int:
        self._next += 1
        ticket = self._next
        if slot:
            self._latest[slot] = ticket
        self._pending[ticket] = (done, fail, owner, slot)
        self.pool.start(_Job(self, ticket, fn))
        return ticket

    def _deliver(self, ticket: int, result, error) -> None:
        done, fail, owner, slot = self._pending.pop(ticket, (None, None, None, None))
        if owner is not None and not shiboken6.isValid(owner):
            return
        if slot and self._latest.get(slot) != ticket:
            return  # a newer request for the same place is on its way
        if error is not None:
            if fail:
                fail(error)
            else:
                self.failed.emit(self.text.error(error))
        elif done:
            done(result)

    def wait(self, msecs: int = 5000) -> bool:
        return self.pool.waitForDone(msecs)


class ChangeWatcher(QObject):
    """Emits `changed` when the room revision moves (new messages, status, participants) and every
    `heartbeat` seconds, so quotas and timers stay current without a polling loop in the GUI."""

    changed = Signal(int)

    def __init__(self, room: Room, heartbeat: float = 5.0):
        super().__init__()
        self.room, self.heartbeat = room, heartbeat
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, name="tablerond-changes", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self.room.touch()  # wake the waiting thread

    def _loop(self) -> None:
        rev = self.room.rev
        while not self._stop.is_set():
            new = self.room.wait_change(rev, self.heartbeat)
            if self._stop.is_set():
                return
            rev = new
            self.changed.emit(new)


def storage_file(name: str) -> Path:
    """A private file of the desktop client in the data folder (layout, drafts of open windows)."""
    folder = config.storage() / "desktop"
    folder.mkdir(parents=True, exist_ok=True)
    return folder / name
