"""Attachments: text files, images, project files and web pages. Everything is size-checked; web pages are
fetched from public addresses only, also after redirects, so a link cannot reach this computer or the LAN.
"""
from __future__ import annotations

import base64
import html.parser
import http.client
import ipaddress
import re
import socket
import ssl
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from .config import MAX_IMAGE, MAX_TEXT_ATTACHMENT, VERSION
from .repo import read_project_file


class _TextOnly(html.parser.HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "head", "template"}
    BLOCK = {"p", "div", "br", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article", "pre"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts, self.skip, self.title, self.in_title = [], 0, "", False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self.skip += 1
        if tag == "title":
            self.in_title = True
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self.skip:
            self.skip -= 1
        if tag == "title":
            self.in_title = False

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        elif not self.skip:
            self.parts.append(data)


def html_to_text(markup: str) -> tuple[str, str]:
    parser = _TextOnly()
    parser.feed(markup)
    text = re.sub(r"[ \t\r\f\v]+", " ", "".join(parser.parts))
    text = re.sub(r"\n\s*\n+", "\n\n", text).strip()
    return parser.title.strip(), text


def check_public_host(host: str | None) -> None:
    """Only public addresses: a page fetch must never reach this computer or the local network."""
    if not host:
        raise ValueError("bad URL")
    try:
        infos = socket.getaddrinfo(host, None)
    except OSError:
        raise ValueError(f"cannot resolve {host}")
    for info in infos:
        if not ipaddress.ip_address(info[4][0].split("%")[0]).is_global:
            raise ValueError("only public web addresses can be attached")


def _public_socket(host: str, port: int, timeout) -> socket.socket:
    """Connect only to an address that was checked: resolving once for the check and again for the connection
    would let a DNS name answer a public address first and 127.0.0.1 second (DNS rebinding)."""
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    for info in infos:
        if not ipaddress.ip_address(info[4][0].split("%")[0]).is_global:
            raise ValueError("only public web addresses can be attached")
    error: OSError | None = None
    for family, kind, proto, _, address in infos:
        sock = socket.socket(family, kind, proto)
        try:
            sock.settimeout(timeout if isinstance(timeout, (int, float)) else 20)
            sock.connect(address)
            return sock
        except OSError as e:
            sock.close()
            error = e
    raise error or OSError(f"cannot connect to {host}")


class _PublicHTTP(http.client.HTTPConnection):
    def connect(self):
        self.sock = _public_socket(self.host, self.port, self.timeout)


class _PublicHTTPS(http.client.HTTPSConnection):
    def connect(self):
        self.sock = self._context.wrap_socket(_public_socket(self.host, self.port, self.timeout),
                                              server_hostname=self.host)


class _PublicHTTPHandler(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_PublicHTTP, req)


class _PublicHTTPSHandler(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_PublicHTTPS, req, context=ssl.create_default_context())


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        target = urlparse(newurl)
        if target.scheme not in ("http", "https"):
            raise ValueError("bad redirect")
        check_public_host(target.hostname)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_page(url: str) -> tuple[str, str]:
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https"):
        raise ValueError("only http and https links can be attached")
    check_public_host(parsed.hostname)
    # no proxies (a proxy on this computer would be a way around the check); every connection is checked
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _PublicHTTPHandler, _PublicHTTPSHandler,
                                         _SafeRedirect)
    req = urllib.request.Request(url.strip(), headers={"User-Agent": f"Tablerond/{VERSION}", "Accept": "text/html,text/plain,*/*"})
    try:
        with opener.open(req, timeout=20) as r:
            kind = r.headers.get("Content-Type", "")
            data = r.read(3_000_000)
            charset = r.headers.get_content_charset() or "utf-8"
    except (OSError, ValueError) as error:
        raise ValueError(f"cannot fetch the page: {error}")
    try:
        text = data.decode(charset, "replace")
    except LookupError:  # an unknown charset named by the server
        text = data.decode("utf-8", "replace")
    title = ""
    if "html" in kind or text.lstrip()[:15].lower().startswith(("<!doctype", "<html")):
        title, text = html_to_text(text)
    return title or parsed.hostname or "page", text[:MAX_TEXT_ATTACHMENT]


def safe_name(name: str, default: str = "file") -> str:
    name = re.sub(r"[^\w.\- ]+", "_", Path(str(name)).name).strip(" ._")[:60]
    return name or default


IMAGE_MAGIC = {b"\x89PNG": ".png", b"\xff\xd8\xff": ".jpg", b"GIF8": ".gif", b"RIFF": ".webp"}


def save_attachments(folder: Path, raw, project: Path | None = None) -> list[dict]:
    """Validate and store attachments in <chat>/attachments/; returns their records for the message."""
    if not raw:
        return []
    if not isinstance(raw, list) or len(raw) > 8:
        raise ValueError("at most 8 attachments")
    target = folder / "attachments"
    target.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%H%M%S")
    out = []
    for i, a in enumerate(raw):
        if not isinstance(a, dict):
            raise ValueError("bad attachment")
        kind = a.get("kind")
        if kind == "text":
            data = str(a.get("content", "")).encode("utf-8")
            if len(data) > MAX_TEXT_ATTACHMENT:
                raise ValueError(f"{a.get('name')}: text attachments are limited to 300 KB")
            name, record = safe_name(a.get("name"), "note.txt"), {}
        elif kind == "image":
            try:
                data = base64.b64decode(str(a.get("data", "")).split(",")[-1], validate=True)
            except ValueError:
                raise ValueError("bad image data")
            ext = next((e for magic, e in IMAGE_MAGIC.items() if data.startswith(magic)), None)
            if not ext or len(data) > MAX_IMAGE:
                raise ValueError(f"{a.get('name')}: PNG, JPEG, GIF or WebP up to 5 MB")
            name, record = safe_name(Path(str(a.get("name") or "image")).stem, "image") + ext, {}
        elif kind == "file":  # a file of the project, picked on the page
            if not project:
                raise ValueError("no project")
            rel = str(a.get("path", "")).replace("\\", "/")
            data = read_project_file(project, rel)
            name, record = safe_name(rel.replace("/", "__"), "file.txt"), {"path": rel}
        elif kind == "url":
            url = str(a.get("url", ""))
            title, text = fetch_page(url)
            data = f"{url}\n\n{text}".encode("utf-8")
            name, kind, record = safe_name(title, "page")[:50] + ".txt", "page", {"url": url}
        else:
            raise ValueError("bad attachment kind")
        path = target / f"{stamp}-{i + 1}-{name}"
        path.write_bytes(data)
        out.append(dict(record, name=name, kind=kind, file=f"attachments/{path.name}", size=len(data)))
    return out
