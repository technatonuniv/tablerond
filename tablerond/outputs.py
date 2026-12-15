"""What a chat produces besides messages: tasks from its summary (a PLAN.md checklist or GitHub issues) and
an export as one self-contained HTML file.
"""
from __future__ import annotations

import html
import re
import shutil
import subprocess
import time
from typing import TYPE_CHECKING

from . import safeio
from .config import NO_WINDOW
from .clis import URL_RE
from .i18n import MARKS
from .languages import LANGUAGES, RTL, pack
from .procs import check_args

if TYPE_CHECKING:  # type hints only
    from .chat import Chat


_TASKS = {pack(code)["ui"]["tasksSection"] for code in MARKS}
TASKS_HEAD = re.compile(r"^#+\s*(" + "|".join(map(re.escape, _TASKS)) + r")(?:\s|[:：]|$)", re.I)
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s*)?")


def parse_tasks(text: str) -> list[str]:
    """List items of the 'Order of work' section of a summary; all list items when there is no such section."""
    lines = text.splitlines()
    start = next((i + 1 for i, line in enumerate(lines) if TASKS_HEAD.match(line.strip())), None)
    items = []
    for line in lines[start or 0:]:
        if start is not None and re.match(r"^#+\s", line.strip()):
            break
        m = LIST_ITEM.match(line)
        if m and (item := line[m.end():].replace("**", "").strip()):
            items.append(item)
            if len(items) == 50:
                break
    return items


def clean_tasks(raw) -> list[str]:
    if not isinstance(raw, list) or not raw:
        raise ValueError("no tasks")
    tasks = [" ".join(str(t).split())[:300] for t in raw[:50] if str(t).strip()]
    if not tasks:
        raise ValueError("no tasks")
    return tasks


def chat_tasks(chat: Chat) -> list[str]:
    for m in reversed(chat.state["messages"]):
        if m.get("kind") == "summary":
            return parse_tasks(m["text"])
    return []


def save_plan(chat: Chat, tasks, overwrite: bool = False) -> str:
    path = chat.project / "PLAN.md"
    if path.exists() and not overwrite:
        raise ValueError("PLAN.md already exists in the project")
    lines = [f"# {chat.state['title']}", "", f"_Tablerond: {chat.dir.name}_", ""] + [f"- [ ] {t}" for t in clean_tasks(tasks)]
    safeio.write_bytes(path, ("\n".join(lines) + "\n").encode("utf-8"), root=chat.project, replace=overwrite)
    return str(path)


def create_issues(chat: Chat, tasks) -> list[dict]:
    """One GitHub issue per task through the GitHub CLI, in the project's repository."""
    gh = shutil.which("gh")
    if not gh:
        raise ValueError("GitHub CLI (gh) is not installed")
    out = []
    for task in clean_tasks(tasks)[:20]:
        body = f"{task}\n\nFrom the Tablerond chat “{chat.state['title']}”."
        cmd = [gh, "issue", "create", "--title", task[:200], "--body", body]
        try:
            check_args(cmd)  # the task text comes from a model: never through cmd.exe unescaped
            done = subprocess.run(cmd, cwd=chat.project,
                                  capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=60,
                                  creationflags=NO_WINDOW, stdin=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError, RuntimeError) as error:
            out.append({"task": task, "error": str(error)[:300]})
            continue
        url = URL_RE.search(done.stdout or "")
        out.append({"task": task, "url": url.group(0)} if done.returncode == 0 and url
                   else {"task": task, "error": (done.stderr or done.stdout or "failed").strip()[-300:]})
    return out


def export_html(chat: Chat) -> str:
    """The chat as one self-contained HTML file, to share."""
    def body(text: str) -> str:
        out = []
        for chunk in re.split(r"(```.*?```)", text, flags=re.S):
            if chunk.startswith("```") and chunk.endswith("```"):
                code = chunk[3:-3]
                code = code.split("\n", 1)[1] if "\n" in code else code
                out.append(f"<pre>{html.escape(code)}</pre>")
            elif chunk.strip():
                out += [f"<p>{html.escape(p.strip()).replace(chr(10), '<br>')}</p>"
                        for p in re.split(r"\n\s*\n", chunk.strip())]
        return "".join(out)

    rows = []
    for m in chat.state["messages"]:
        stamp = time.strftime("%Y-%m-%d %H:%M", time.localtime(m["t"]))
        cls = m["who"] if m["who"] in ("owner", "system") else "agent"
        cls += " old" if m.get("superseded") else ""
        rows.append(f'<section class="{cls}"><h2>{html.escape(chat.name(m["who"]))} <time>{stamp}</time></h2>'
                    f'{body(m["text"])}</section>')
    title = html.escape(chat.state["title"])
    style = ("body{font:15px/1.55 system-ui,sans-serif;max-width:820px;margin:32px auto;padding:0 16px;color:#1b1a18;"
             "background:#f6f5f2}section{background:#fff;border:1px solid #e3e0d9;border-radius:10px;padding:10px 16px;"
             "margin:0 0 12px}section.owner{background:#e9eefb}section.system{background:none;border:0;color:#66625b;"
             "font-size:13px;text-align:center}section.old{opacity:.55}h2{font-size:14px;margin:0 0 4px}"
             "time{color:#96918a;font-weight:400;font-size:12px}pre{background:#efede8;padding:10px;border-radius:7px;"
             "overflow-x:auto;direction:ltr;text-align:left}p{margin:0 0 .6em}")
    language = html.escape(chat.lang if chat.lang in LANGUAGES else "en", quote=True)
    direction = ' dir="rtl"' if language in RTL else ""
    policy = "default-src 'none'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
    return (f'<!doctype html><html lang="{language}"{direction}><head><meta charset="utf-8">'
            f'<meta http-equiv="Content-Security-Policy" content="{policy}"><meta name="viewport" '
            f'content="width=device-width,initial-scale=1"><title>{title}</title><style>{style}</style></head><body>'
            f'<h1>{title}</h1><p>{html.escape(chat.project.name)} · Tablerond</p>{"".join(rows)}</body></html>')
