"""Who may use the page: whoever holds this run's key.

The server listens on 127.0.0.1, but on a computer shared by several people every user can reach that address,
and the API can add a CLI command — i.e. run programs as the owner. So every run makes a random key:

- the launcher opens a small local HTML file that forwards to `/?k=<key>` (the key never appears in a process
  command line, where other users could read it), the server checks it, sets an HttpOnly, SameSite=Strict cookie
  and redirects to `/` (the key leaves the address bar and the history);
- every request except the lock page, the icon and `/api/hello` needs that cookie;
- the key and the forwarding file live in the data folder, readable by the owner only (on POSIX; on Windows the
  folder's own permissions apply), so the launcher can open the page of a server that is already running.

A new run makes a new key: an old cookie stops working and the page asks to open Tablerond from its launcher.
"""
from __future__ import annotations

import hmac
import html
import os
import secrets
from http.cookies import CookieError, SimpleCookie
from pathlib import Path

from . import config

COOKIE_DAYS = 30


def new_key() -> str:
    return secrets.token_urlsafe(32)


def cookie_name(port: int) -> str:
    return f"tablerond_{port}"  # cookies do not keep ports apart: two servers on two ports need two names


def has_key(cookie_header: str | None, port: int, key: str) -> bool:
    try:
        jar = SimpleCookie(cookie_header or "")
    except CookieError:
        return False
    morsel = jar.get(cookie_name(port))
    return bool(morsel) and hmac.compare_digest(morsel.value.encode(), key.encode())


def matches(value: str | None, key: str) -> bool:
    return bool(value) and hmac.compare_digest(str(value).encode(), key.encode())


def set_cookie(port: int, key: str) -> str:
    return f"{cookie_name(port)}={key}; Path=/; HttpOnly; SameSite=Strict; Max-Age={COOKIE_DAYS * 86400}"


def _private_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    if os.name != "nt":
        os.chmod(path, 0o600)  # also when the file already existed with wider permissions


def _folder() -> Path:
    return (config.SETTINGS_PATH.parent if config.SETTINGS_PATH else Path(config.HOME) / "data")


def key_file(port: int) -> Path:
    return _folder() / f"session-{port}.key"


def opener_file(port: int) -> Path:
    return _folder() / f"open-{port}.html"


def save(port: int, key: str) -> Path:
    """Store the key and the forwarding page; returns the page to open in the browser."""
    _private_write(key_file(port), key)
    url = html.escape(f"http://127.0.0.1:{port}/?k={key}")
    _private_write(opener_file(port), f'<!doctype html><meta charset="utf-8"><meta name="referrer" content="no-referrer">'
                                      f'<meta http-equiv="refresh" content="0;url={url}"><title>Tablerond</title>'
                                      f'<a href="{url}">Tablerond</a>')
    return opener_file(port)


def saved_key(port: int) -> str | None:
    try:
        return key_file(port).read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def forget(port: int) -> None:
    for path in (key_file(port), opener_file(port)):
        try:
            path.unlink()
        except OSError:
            pass


LOCKED_PAGE = """<!doctype html><html><head><meta charset="utf-8"><title>Tablerond</title>
<meta name="viewport" content="width=device-width,initial-scale=1"></head><body>
<h1>Tablerond</h1>
<p>Open Tablerond from its launcher (Start-Tablerond, start.sh or <code>python run.py --open</code>):
the page needs the key of this run.</p>
<p>Откройте Tablerond через его ярлык запуска (Start-Tablerond, start.sh или <code>python run.py --open</code>):
странице нужен ключ этого запуска.</p>
</body></html>""".encode("utf-8")
