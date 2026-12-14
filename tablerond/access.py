"""The browser needs two independent proofs for this run.

An HttpOnly cookie admits the static UI. It is intentionally insufficient for any private endpoint:
a browser can send it to other ports on the same host. The launcher passes the API key only in a URL
fragment. The page removes that fragment and sends the key in an explicit same-origin header.
"""
from __future__ import annotations

import hmac
import html
import secrets
from pathlib import Path

from . import config, safeio

COOKIE_DAYS = 30


def new_key() -> str:
    return secrets.token_urlsafe(32)


HEADER = "X-Tablerond-Key"


def proof(key: str, purpose: str) -> str:
    return hmac.digest(key.encode(), purpose.encode(), "sha256").hex()


def page_token(key: str) -> str:
    return proof(key, "static-ui")


def api_token(key: str) -> str:
    return proof(key, "private-api")


def launch_url(port: int, key: str) -> str:
    return f"http://127.0.0.1:{port}/?open={page_token(key)}#key={key}"


def cookie_name(port: int) -> str:
    return f"tablerond_{port}"


def has_key(cookie_header: str | None, port: int, key: str) -> bool:
    # Other local applications share this header. Parse only our exact name and unquoted hex value.
    prefix = cookie_name(port) + "="
    values = [part.strip()[len(prefix):] for part in (cookie_header or "").split(";")
              if part.strip().startswith(prefix)]
    return len(values) == 1 and matches(values[0], page_token(key))


def matches(value: str | None, key: str) -> bool:
    return bool(value) and hmac.compare_digest(str(value).encode(), key.encode())


def set_cookie(port: int, key: str) -> str:
    return f"{cookie_name(port)}={page_token(key)}; Path=/; HttpOnly; SameSite=Strict; Max-Age={COOKIE_DAYS * 86400}"


def _private_write(path: Path, text: str) -> None:
    safeio.directory(path.parent, create=True)
    safeio.write_bytes(path, text.encode("utf-8"))


def key_file(port: int) -> Path:
    return config.storage() / f"session-{port}.key"


def opener_file(port: int) -> Path:
    return config.storage() / f"open-{port}.html"


def save(port: int, key: str) -> Path:
    """Store the key and the forwarding page; returns the page to open in the browser."""
    _private_write(key_file(port), key)
    url = html.escape(launch_url(port, key))
    _private_write(opener_file(port), f'<!doctype html><meta charset="utf-8"><meta name="referrer" content="no-referrer">'
                                      f'<meta http-equiv="refresh" content="0;url={url}"><title>Tablerond</title>'
                                      f'<a href="{url}">Tablerond</a>')
    return opener_file(port)


def saved_key(port: int) -> str | None:
    try:
        return safeio.read_bytes(key_file(port), 256).decode().strip() or None
    except (OSError, ValueError):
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
