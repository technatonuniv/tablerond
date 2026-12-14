"""Attachments: text files, images, project files and web pages. Everything is size-checked; web pages are
fetched from public addresses only, also after redirects, so a link cannot reach this computer or the LAN.
"""
from __future__ import annotations

import base64
import html.parser
import http.client
import re
import secrets
import tempfile
import threading
import time
from contextlib import closing, contextmanager
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

from . import safeio
from .network import public_addresses, public_connection, remaining, interrupt
from .config import MAX_IMAGE, MAX_TEXT_ATTACHMENT, VERSION, storage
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


PAGE_TIMEOUT = 20
PAGE_BYTES = 3_000_000
MAX_REDIRECTS = 5


def _download(url: str, deadline: float):
    for _ in range(MAX_REDIRECTS + 1):
        parsed = urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.hostname or parsed.username is not None:
            raise ValueError("only http and https links without credentials can be attached")
        public_addresses(parsed.hostname, None, deadline)
        with closing(public_connection(parsed, deadline)) as conn:
            # One deadline for DNS, connection, headers, bodies and all redirects, including slow trickles.
            timer = threading.Timer(remaining(deadline), interrupt, args=(conn.sock,))
            timer.daemon = True
            timer.start()
            try:
                target = parsed.path or "/"
                if parsed.query:
                    target += "?" + parsed.query
                conn.request("GET", quote(target, safe="/%?=&;:+,@!$'()*~-"),
                             headers={"User-Agent": f"Tablerond/{VERSION}", "Accept": "text/html,text/plain,*/*",
                                      "Connection": "close"})
                with conn.getresponse() as response:
                    if response.status in (301, 302, 303, 307, 308):
                        location = response.headers.get("Location")
                        if not location:
                            raise ValueError("missing redirect URL")
                        url = urljoin(url, location)
                        # Close without draining a potentially unbounded intermediate response.
                        continue
                    if not 200 <= response.status < 300:
                        raise ValueError(f"HTTP {response.status}")
                    data = response.read(PAGE_BYTES + 1)
                    remaining(deadline)
                    if len(data) > PAGE_BYTES:
                        raise ValueError("page too large")
                    return parsed.hostname, response.headers, data
            finally:
                timer.cancel()
    raise ValueError("too many redirects")


def fetch_page(url: str, *, deadline: float | None = None) -> tuple[str, str]:
    try:
        host, headers, data = _download(url.strip(), deadline if deadline is not None else time.monotonic() + PAGE_TIMEOUT)
    except (OSError, ValueError, http.client.HTTPException) as error:
        raise ValueError(f"cannot fetch the page: {error}") from error
    try:
        text = data.decode(headers.get_content_charset() or "utf-8", "replace")
    except (LookupError, UnicodeError):
        text = data.decode("utf-8", "replace")
    title = ""
    if "html" in headers.get_content_type() or text.lstrip()[:15].lower().startswith(("<!doctype", "<html")):
        title, text = html_to_text(text)
    return title or host, text[:MAX_TEXT_ATTACHMENT]


def safe_name(name: str, default: str = "file") -> str:
    name = re.sub(r"[^\w.\- ]+", "_", Path(str(name)).name).lstrip(" ").rstrip(" .")
    if len(name) <= 60:
        return name or default
    # Keep the actual extension. A cut through the stem must never turn a .txt into a .diff.
    suffix = Path(name).suffix
    if len(suffix) > 16:
        suffix = ""
    return name[:59 - len(suffix)] + "-" + suffix


IMAGE_MAGIC = {b"\x89PNG": ".png", b"\xff\xd8\xff": ".jpg", b"GIF8": ".gif", b"RIFF": ".webp"}


def prepare_attachments(raw, project: Path | None = None) -> list[tuple[dict, bytes]]:
    """Only materialize files after all inputs have passed validation, outside the room lock."""
    if not raw:
        return []
    if not isinstance(raw, list) or len(raw) > 8:
        raise ValueError("at most 8 attachments")
    deadline = time.monotonic() + PAGE_TIMEOUT
    stamp = time.strftime("%H%M%S") + "-" + secrets.token_hex(6)
    out = []
    for i, a in enumerate(raw):
        if not isinstance(a, dict):
            raise ValueError("bad attachment")
        kind = a.get("kind")
        if kind == "text":
            data = str(a.get("content", "")).encode("utf-8")
            if len(data) > MAX_TEXT_ATTACHMENT:
                raise ValueError(f"{a.get('name')}: text attachments are limited to 300 KB")
            name = safe_name(a.get("name"), "note.txt")
            record = {"extension_preserved": True}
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
            title, text = fetch_page(url, deadline=deadline)
            data = f"{url}\n\n{text}".encode("utf-8")[:MAX_TEXT_ATTACHMENT].decode("utf-8", "ignore").encode("utf-8")
            name, kind, record = safe_name(title, "page")[:50] + ".txt", "page", {"url": url}
        else:
            raise ValueError("bad attachment kind")
        file = f"attachments/{stamp}-{i + 1}-{name}"
        out.append((dict(record, name=name, kind=kind, file=file, size=len(data)), data))
    return out


def attachment_path(folder: Path, rel: str) -> Path:
    if not isinstance(rel, str) or not rel.startswith("attachments/"):
        raise ValueError("bad attachment path")
    return folder / "attachments" / safeio.component(rel[len("attachments/"):])


def read_attachment(folder: Path, project: Path, record: dict) -> tuple[Path, bytes]:
    """The same boundary applies to restored messages, forks, downloads and prompts."""
    path = attachment_path(folder, record.get("file"))
    image = record.get("kind") == "image"
    data = safeio.read_bytes(path, MAX_IMAGE if image else MAX_TEXT_ATTACHMENT, root=project)
    if image and not any(data.startswith(magic) and path.suffix.lower() == ext for magic, ext in IMAGE_MAGIC.items()):
        raise ValueError("invalid image attachment")
    return path, data


@contextmanager
def prompt_images(folder: Path, project: Path, images: list[str], prompt: str):
    """CLI image arguments are opened later by a different process. Hand it private, checked copies."""
    if not images:
        yield prompt, []
        return
    with tempfile.TemporaryDirectory(prefix="images-", dir=safeio.directory(storage(), create=True)) as tmp:
        copies = []
        for original in dict.fromkeys(images):
            rel = Path(original).relative_to(folder).as_posix()
            path, data = read_attachment(folder, project, {"file": rel, "kind": "image"})
            dest = Path(tmp) / path.name
            safeio.write_bytes(dest, data, root=Path(tmp), replace=False)
            copies.append(str(dest))
            prompt = prompt.replace(original, str(dest))
        yield prompt, copies


def store_attachments(folder: Path, prepared: list[tuple[dict, bytes]], project: Path | None = None) -> list[dict]:
    if prepared:
        root = project if project is not None else folder
        safeio.directory(folder / "attachments", root=root, create=True)
        for record, data in prepared:
            path = attachment_path(folder, record["file"])
            safeio.write_bytes(path, data, root=root, replace=False)
    return [record for record, _ in prepared]


def save_attachments(folder: Path, raw, project: Path | None = None) -> list[dict]:
    return store_attachments(folder, prepare_attachments(raw, project), project)
