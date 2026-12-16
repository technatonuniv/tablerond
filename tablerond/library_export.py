"""Readable exports of a collected bundle: HTML, Markdown and JSON, saved safely (docs/CHAT_EXCHANGE.md §9).

HTML is static and self-contained (inline style, no remote assets, every text escaped, nothing executed).
Markdown keeps speaker names, code fences and branch notes. JSON is versioned with identifiers local to the
export, relative references, provenance and coverage. Several files go into a ZIP with an index, short
stable relative names and the original display names. Saving never overwrites: a new name is chosen, the
bytes are verified on disk and the receipt lists sizes and SHA-256.
"""
from __future__ import annotations

import hashlib
import html
import io
import json
from pathlib import Path
import re
import time
import unicodedata
import zipfile

from .config import VERSION

FORMATS = ("html", "markdown", "json")
JSON_FORMAT = "tablerond.chat-export"
JSON_VERSION = 1
NAME_LIMIT = 40


def slug(text: str, limit: int = NAME_LIMIT) -> str:
    """Short, portable file-name part (ASCII, no reserved characters); the display name lives in the index."""
    ascii_text = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode()
    cleaned = re.sub(r"[^A-Za-z0-9]+", "-", ascii_text).strip("-").lower()
    return (cleaned[:limit].rstrip("-") or "chat")


def _names(bundle: dict, ext: str) -> dict[str, str]:
    width = max(3, len(str(len(bundle["chats"]))))
    return {c["id"]: f"chats/{n + 1:0{width}d}-{slug(c['title'])}.{ext}" for n, c in enumerate(bundle["chats"])}


def _when(t) -> str:
    return time.strftime("%Y-%m-%d %H:%M UTC", time.gmtime(t)) if isinstance(t, (int, float)) else "unknown time"


# -- Markdown ------------------------------------------------------------------------------------------

def markdown(bundle: dict) -> dict[str, bytes]:
    names = _names(bundle, "md")
    files, index = {}, ["# Exported conversations\n"]
    for chat in bundle["chats"]:
        lines = [f"# {chat['title']}\n"]
        if bundle["preset"] == "private":
            lines.append(f"Source: {chat['origin']} · last activity {_when(chat['last_activity'])}\n")
        if not chat["complete"]:
            lines.append("> **Incomplete:** " + ("selected messages only." if chat["range"] else
                                                 "content could not be read; see the gaps in the index.") + "\n")
        for m in chat["messages"]:
            speaker = m.get("author") or m.get("role") or "unknown"
            head = f"### {speaker} · {_when(m.get('t'))}"
            if m.get("superseded"):
                head += " · replaced alternative (branch note)"
            if m.get("kind") not in (None, "message"):
                head += f" · {m['kind']}"
            lines.append(f"{head}\n\n{m.get('text') or ''}\n")
        files[names[chat["id"]]] = "\n".join(lines).encode("utf-8")
        index.append(f"- [{chat['title']}]({names[chat['id']]})")
    if bundle["gaps"]:
        index.append("\n## Gaps\n")
        index += [f"- {g['title']}: {g['reason']}" for g in bundle["gaps"]]
    files["index.md"] = ("\n".join(index) + "\n").encode("utf-8")
    return files


# -- HTML ----------------------------------------------------------------------------------------------

STYLE = ("body{font:15px/1.5 system-ui,sans-serif;margin:0;display:flex}nav{width:18rem;padding:1rem;"
         "border-right:1px solid #ccc;height:100vh;overflow:auto;position:sticky;top:0}main{padding:1rem 2rem;"
         "max-width:52rem}pre{background:#f4f4f4;padding:.6rem;overflow:auto}.m{border-top:1px solid #ddd;"
         "padding:.4rem 0}.who{font-weight:600}.old{opacity:.65}.gap{color:#a00}@media print{nav{display:none}}")


def _paragraphs(text: str) -> str:
    parts, out = re.split(r"(```[^\n]*\n.*?```)", text or "", flags=re.S), []
    for part in parts:
        if part.startswith("```"):
            body = part.split("\n", 1)[1][:-3] if "\n" in part else ""
            out.append(f"<pre><code>{html.escape(body)}</code></pre>")
        elif part.strip():
            out.append("<p>" + html.escape(part.strip()).replace("\n", "<br>") + "</p>")
    return "".join(out)


def _page(title: str, nav: str, body: str) -> bytes:
    return (f"<!DOCTYPE html><html><head><meta charset=\"utf-8\"><title>{html.escape(title)}</title>"
            f"<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; style-src 'unsafe-inline'; "
            f"img-src 'self'\"><style>{STYLE}</style></head><body><nav>{nav}</nav><main>{body}</main></body></html>"
            ).encode("utf-8")


def _nav(bundle: dict, names: dict, prefix: str) -> str:
    groups: dict = {}
    for chat in bundle["chats"]:
        project = bundle["projects"].get(chat["project"], {}).get("name") if chat["project"] else "Unassigned"
        groups.setdefault(project or "Unassigned", []).append(chat)
    out = [f"<p><a href=\"{prefix}index.html\">Index</a></p>"]
    for project, chats in groups.items():
        out.append(f"<h3>{html.escape(project)}</h3><ul>")
        out += [f"<li><a href=\"{prefix}{names[c['id']]}\">{html.escape(c['title'])}</a></li>" for c in chats]
        out.append("</ul>")
    return "".join(out)


def html_export(bundle: dict) -> dict[str, bytes]:
    names = _names(bundle, "html")
    files = {}
    attachments = {}
    for a in bundle["attachments"]:
        attachments.setdefault((a["chat"], a["message"]), []).append(a)
    for chat in bundle["chats"]:
        body = [f"<h1>{html.escape(chat['title'])}</h1>"]
        if not chat["complete"]:
            body.append("<p class=\"gap\">Incomplete: " + ("selected messages only" if chat["range"] else
                                                           "content could not be read") + "</p>")
        for m in chat["messages"]:
            cls = "m old" if m.get("superseded") else "m"
            note = " · replaced alternative" if m.get("superseded") else ""
            files_html = "".join(
                f"<li>{html.escape(a['name'])} ({html.escape(a['status'])})</li>"
                for a in attachments.get((chat["id"], m.get("id")), []))
            body.append(f"<div class=\"{cls}\" id=\"m{m['seq']}\"><div class=\"who\">"
                        f"<a href=\"#m{m['seq']}\">#</a> {html.escape(str(m.get('author') or m.get('role') or 'unknown'))}"
                        f" · {_when(m.get('t'))}{note}</div>{_paragraphs(m.get('text') or '')}"
                        f"{'<ul>' + files_html + '</ul>' if files_html else ''}</div>")
        files[names[chat["id"]]] = _page(chat["title"], _nav(bundle, names, "../"), "".join(body))
    gaps = "".join(f"<li>{html.escape(g['title'])}: {html.escape(g['reason'])}</li>" for g in bundle["gaps"])
    index = (f"<h1>Exported conversations</h1><p>{len(bundle['chats'])} conversations · Tablerond {VERSION}</p>"
             + (f"<h2>Gaps</h2><ul>{gaps}</ul>" if gaps else ""))
    files["index.html"] = _page("Exported conversations", _nav(bundle, names, ""), index)
    return files


# -- JSON ----------------------------------------------------------------------------------------------

def json_export(bundle: dict) -> dict[str, bytes]:
    """Structured records with identifiers local to this export; local paths appear only in private mode."""
    local = {}

    def ref(kind, ident):
        if ident is None:
            return None
        key = (kind, ident)
        if key not in local:
            local[key] = f"{kind[0]}{sum(1 for k in local if k[0] == kind) + 1}"
        return local[key]
    record = {
        "format": JSON_FORMAT, "version": JSON_VERSION, "writer": f"Tablerond {VERSION}",
        "created": time.time(), "preset": bundle["preset"],
        "projects": [{"id": ref("project", p["id"]), "name": p["name"], "roots": p["roots"]}
                     for p in bundle["projects"].values()],
        "folders": [{"id": ref("folder", f["id"]), "project": ref("project", f["project"]),
                     "parent": ref("folder", f["parent"]), "name": f["name"], "order": f["order"]}
                    for f in bundle["folders"].values()],
        "chats": [{"id": ref("chat", c["id"]), "source": c["origin"], "title": c["title"],
                   "project": ref("project", c["project"]), "folder": ref("folder", c["folder"]),
                   "created": c["created"], "last_activity": c["last_activity"], "complete": c["complete"],
                   "messages": [{k: m.get(k) for k in ("seq", "author", "role", "kind", "t", "text", "state",
                                                      "superseded") if k in m} | (
                       {"usage": m["usage"]} if m.get("usage") and bundle["preset"] == "private" else {})
                       for m in c["messages"]]} for c in bundle["chats"]],
        "relations": [{"source": ref("chat", r["source"]), "target": ref("chat", r["target"]), "kind": r["kind"],
                       "unresolved": r["unresolved"]} for r in bundle["relations"]],
        "attachments": [{"chat": ref("chat", a["chat"]), "name": a["name"], "media": a["media"], "size": a["size"],
                         "digest": a["digest"], "status": a["status"]} for a in bundle["attachments"]],
        "coverage": {"gaps": bundle["gaps"], "skipped": bundle["skipped"]},
    }
    return {"export.json": json.dumps(record, ensure_ascii=False, indent=1).encode("utf-8")}


RENDER = {"html": html_export, "markdown": markdown, "json": json_export}


def render(bundle: dict, fmt: str) -> dict[str, bytes]:
    if fmt not in RENDER:
        raise ValueError("unknown export format")
    return RENDER[fmt](bundle)


# -- saving --------------------------------------------------------------------------------------------

def zip_bytes(files: dict[str, bytes], display: dict[str, str] | None = None) -> bytes:
    """A ZIP with stable relative names and a manifest of display names and digests."""
    buffer = io.BytesIO()
    entries = [{"name": n, "bytes": len(b), "sha256": hashlib.sha256(b).hexdigest(),
                "display": (display or {}).get(n)} for n, b in sorted(files.items())]
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED, allowZip64=True) as archive:
        for name, data in sorted(files.items()):
            archive.writestr(zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0)), data, zipfile.ZIP_DEFLATED)
        archive.writestr(zipfile.ZipInfo("export-index.json", date_time=(1980, 1, 1, 0, 0, 0)),
                         json.dumps({"files": entries}, ensure_ascii=False, indent=1))
    return buffer.getvalue()


def _unique(folder: Path, name: str) -> Path:
    stem, dot, ext = name.rpartition(".") if "." in name else (name, "", "")
    for n in range(1, 10_000):
        candidate = folder / (name if n == 1 else f"{stem} ({n}){dot}{ext}")
        if not candidate.exists():
            return candidate
    raise FileExistsError("no free export name")


def save(data: bytes, folder: Path, name: str) -> dict:
    """Write to a new file (never overwriting), then verify it on disk."""
    folder.mkdir(parents=True, exist_ok=True)
    while True:
        target = _unique(folder, name)
        try:
            with open(target, "xb") as handle:  # exclusive: another export of the same name is never replaced
                handle.write(data)
            break
        except FileExistsError:
            continue
        except BaseException:
            target.unlink(missing_ok=True)
            raise
    on_disk = hashlib.sha256(target.read_bytes()).hexdigest()
    expected = hashlib.sha256(data).hexdigest()
    if on_disk != expected:
        target.unlink(missing_ok=True)
        raise OSError("the saved file does not match what was written")
    return {"path": str(target), "name": target.name, "bytes": len(data), "sha256": on_disk, "state": "verified"}


def export(bundle: dict, fmt: str, folder: Path, base: str = "tablerond-export") -> dict:
    """Render and save; a single file stays a plain download, several go into one ZIP. Returns the receipt."""
    files = render(bundle, fmt)
    if len(files) == 1:
        name, data = next(iter(files.items()))
        saved = save(data, folder, f"{base}.{name.rsplit('.', 1)[-1]}")
    else:
        display = {n: c["title"] for c in bundle["chats"] for n in [_names(bundle, {"markdown": "md"}.get(fmt, fmt))[c["id"]]]}
        saved = save(zip_bytes(files, display), folder, f"{base}.zip")
    return {"format": fmt, "files": [saved], "exported": {"conversations": len(bundle["chats"]),
                                                          "messages": sum(len(c["messages"]) for c in bundle["chats"])},
            "skipped": bundle["skipped"], "gaps": bundle["gaps"], "total_bytes": saved["bytes"],
            "complete": not bundle["gaps"] and all(c["complete"] for c in bundle["chats"])}
