"""Built-in and custom CLIs and owner-defined API profiles. A chat may seat
the same CLI twice: the second seat is "<id>~2" and shares the CLI, not the session.
"""
from __future__ import annotations

import re

from . import providers
from .config import BUILTIN, CFG, SAFE_ID, save_settings
from .i18n import tr


GEMINI_PRESET = {"name": "Gemini", "command": "gemini --output-format json", "prompt": "stdin",
                 "output": "json:response", "model_flag": "-m"}


def split_command(command: str) -> list[str]:
    """Split a command line; double quotes group, backslashes stay (Windows paths)."""
    return [a or b for a, b in re.findall(r'"([^"]*)"|(\S+)', command or "")]


def custom_agents() -> list[dict]:
    out = []
    for a in CFG.get("custom_agents", []):
        if isinstance(a, dict) and SAFE_ID.match(str(a.get("id", ""))) and a["id"] not in BUILTIN and a.get("argv"):
            if providers.PROFILE_ID.fullmatch(a["id"]):
                continue
            out.append(a)
    return out


def custom_spec(who: str) -> dict | None:
    return next((a for a in custom_agents() if a["id"] == who), None)


def cli_ids() -> list[str]:
    return list(BUILTIN) + [a["id"] for a in custom_agents()]


def all_agent_ids() -> list[str]:
    return cli_ids() + list(providers.profiles())


def agent_name(who: str, lang: str = "en") -> str:
    """Display name; a second seat of the same CLI ('claude~2') is 'Claude 2'."""
    base, _, seat = str(who).partition("~")
    spec = providers.profile(base) or custom_spec(base)
    name = str(spec.get("name") or base) if spec else tr(lang, base)
    return f"{name} {seat}" if seat else name


def agent_defaults(who: str) -> dict:
    if who in BUILTIN:
        return {"model": CFG[who].get("model", ""), "effort": CFG[who].get("effort", "")}
    if providers.profile(who):
        return {}
    return dict(CFG.get("custom_defaults", {}).get(who) or {"model": "", "effort": ""})


def base_of(who: str) -> str:
    """'claude~2' → 'claude': a second seat of the same CLI."""
    return str(who).split("~", 1)[0]


def add_custom_agent(data: dict) -> dict:
    if data.get("prompt", "stdin") != "stdin":
        raise ValueError("use stdin for private prompts")
    name = str(data.get("name", "")).strip()[:30]
    argv = split_command(str(data.get("command", "")))
    if not name or not argv:
        raise ValueError("name and command are required")
    if argv[0].startswith("-"):
        raise ValueError("the command must start with a program")
    base = re.sub(r"[^a-z0-9-]+", "-", name.lower()).strip("-")[:20] or "cli"
    if not base[0].isalpha():
        base = "x" + base
    ident, n = base, 2
    while ident in all_agent_ids():
        ident, n = f"{base}-{n}", n + 1
    flags = {}
    for key in ("model_flag", "effort_flag"):
        value = str(data.get(key) or "").strip()
        if value and not re.fullmatch(r"-{1,2}[A-Za-z][\w-]{0,30}", value):
            raise ValueError(f"{key}: a flag like -m or --model")
        flags[key] = value
    output = str(data.get("output") or "text")
    if output != "text" and not re.fullmatch(r"json:[\w.]{1,60}", output):
        raise ValueError("output: text or json:<field>")
    resume = split_command(str(data.get("resume") or ""))
    field = str(data.get("session_field") or "").strip()
    if resume or field:
        if not (resume and field and output.startswith("json:")):
            raise ValueError("sessions need a JSON answer, the resume arguments and the session field")
        if "{session}" not in resume or not all(re.fullmatch(r"-{1,2}[A-Za-z][\w-]{0,30}|\{session\}", a) for a in resume):
            raise ValueError("resume: flags and {session}, e.g. --resume {session}")
        if not re.fullmatch(r"[\w.]{1,60}", field):
            raise ValueError("session field: a JSON field such as session_id")
    spec = {"id": ident, "name": name, "argv": argv, "prompt": "stdin",
            "output": output, **flags, "verified": False}
    if resume:
        spec.update(resume_args=resume, session_field=field)
    CFG.setdefault("custom_agents", []).append(spec)
    save_settings()
    return spec


def remove_custom_agent(ident: str) -> None:
    CFG["custom_agents"] = [a for a in CFG.get("custom_agents", []) if a.get("id") != ident]
    CFG.get("custom_defaults", {}).pop(ident, None)
    save_settings()
