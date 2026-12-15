"""Read-only Team inputs and adapter evidence. No free-form endpoint, command or project root."""
from __future__ import annotations

import platform
import time
from decimal import Decimal

from . import api_access, api_client, api_tools, config, providers, repo, safeio
from .catalog import ENDPOINTS
from .clis import AGENT_INFO, STATE_LOCK
from .registry import cli_ids
from .team_policy import require
from .team_store import digest

MAX_INPUT = 256_000
DEMO = ("demo-local", "demo-review")
PLATFORM = platform.system()


def project_path(room, project, scope=None):
    if not project:
        require(not scope, "teamProject")
        return None
    try:
        path = room.project(project)
        if scope:
            require(api_access.scope(path) == scope, "teamProject")
        return path
    except (OSError, KeyError, ValueError):
        raise ValueError("teamProject") from None


def materials(project, paths):
    require(type(paths) is list and len(paths) <= 32 and (project or not paths), "teamFiles")
    result, total = [], 0
    for name in paths:
        require(isinstance(name, str) and name and len(name) <= 512 and "\\" not in name, "teamFiles")
        parts = [safeio.component(p) for p in name.split("/")]
        try:
            target = project.joinpath(*parts)
            safeio.directory(target.parent, root=project)
            safeio.regular(target)
            real = target.resolve(strict=True)
            relative = real.relative_to(project.resolve(strict=True))
            require(not real.is_relative_to(config.storage().resolve()) and
                    not any(p.startswith(".") for p in (*parts, *relative.parts)), "teamFiles")
            raw = repo.read_project_file(project, name)
            total += len(raw)
            require(total <= MAX_INPUT, "teamFiles")
            kind = "git" if name.casefold().endswith((".diff", ".patch")) else "attachments"
            require(kind == ("git" if real.suffix.lower() in (".diff", ".patch") else "attachments"), "teamFiles")
            result.append(dict(name=name, category=kind, text=raw.decode("utf-8-sig"), version=digest(raw.hex())))
        except (OSError, RuntimeError, ValueError):
            raise ValueError("teamFiles") from None
    require(len(set(paths)) == len(paths), "teamFiles")
    return result


def connection(ident, project=None, *, demo=False):
    """Only allow stateless text adapters. CLI auth success alone cannot establish isolation."""
    if demo:
        require(ident in DEMO, "teamProfile")
        return dict(id=ident, name=ident, model="stand-in", provider=ident, destination="demo",
                    transport="demo", status="ready", remaining=None, platform=PLATFORM,
                    rule=dict(level="ask", git=True, attachments=True), signature=digest(ident))
    p = providers.profile(ident)
    require(p, "teamProfile")
    endpoint = ENDPOINTS[p["provider"]]
    rule = providers.rule(project, ident) if project else dict(api_access.DEFAULT)
    info = providers.public_info(p)
    signature = digest([PLATFORM, endpoint.address(p), endpoint.protocol, p["id"], p["model"], p["provider"]])
    remaining = max(0, p["daily"] - info["calls_today"])
    status = "locked" if not info["found"] else "limit" if not remaining else "confirm"
    return dict(id=ident, name=p["name"], model=p["model"], provider=p["provider"],
                destination=endpoint.address(p), transport=endpoint.protocol, platform=PLATFORM,
                status=status, remaining=remaining, signature=signature, rule=rule, maximum=p["max_output"],
                local=endpoint.local, cost_today=info["cost_today"], cap=p["cap"], adapter=config.VERSION,
                rates=[p["input_price"], p["output_price"]])


def cards(updates, project=None):
    demo = updates.demo
    result = [connection(k, project, demo=demo) for k in (DEMO if demo else list(providers.profiles()))]
    try:
        rows = updates.status()["rows"]
    except (ValueError, OSError, TypeError):
        rows = []
    with STATE_LOCK:
        for ident in cli_ids():
            info = AGENT_INFO.get(ident, {})
            release = next((r for r in rows if r["agent"] == ident and r["selected"]), None)
            result.append(dict(id=ident, name=info.get("name", ident), transport="cli", platform=PLATFORM,
                               status="unverified" if info.get("found") else "unavailable",
                               installed=info.get("version"), destination=info.get("exe", ""), update=release,
                               auth=(info.get("auth") or {}).get("ok")))
    return result


def allowed(card, sources):
    require(card["status"] in ("ready", "confirm"), "teamLocked" if card["status"] == "locked" else "teamLimit")
    rule = card["rule"]
    for source in sources:
        category = source["category"]
        allowed = rule["git"] and rule["attachments"] if category == "derived" else (
            category in ("git", "attachments") and rule[category])
        require(allowed is True, "teamDisclosure")


def configured(card, run):
    effort = run.get("mandate", {}).get("efforts", {}).get(card["id"])
    if effort:
        require(card["provider"] == "openai" or card["transport"] == "demo", "teamProfile")
        card["effort"] = effort
    return card


def estimate(p, prompt, overhead=0):
    amount = providers.cost(p, len(prompt.encode()) + 256 + overhead, p["max_output"])
    today = time.strftime("%Y-%m-%d")
    spent = p["cost"] if p["date"] == today else 0
    require(not Decimal(p["cap"]) or spent + amount <= int(Decimal(p["cap"]) * providers.UNIT), "teamLimit")
    return amount


def request(card, project, prompt, stopped, *, native=None):
    """Use the ordinary chat ledger. An uncertain transfer retains its provider reservation."""
    try:
        p = providers.profile(card["id"])
        current = connection(card["id"], project)
        options = dict(structured=True)
        if card.get("effort"):
            require(current["provider"] == "openai", "teamProfile")
            current["effort"] = options["effort"] = card["effort"]
        overhead = 0
        if native:
            options["native"] = list(native)
            overhead = api_tools.overhead(api_tools.definition(card["transport"], native))
        require(p and current["status"] == "confirm" and all(
            current[k] == v for k, v in card.items() if k not in ("remaining", "cost_today")), "teamChanged")
        access = card["rule"] if project else None
        amount = estimate(p, prompt, overhead)
        require(not stopped(), "teamCancelled")
        date, key = providers.reserve(p, amount, project=project, access=access)
    except (ValueError, OSError, KeyError, RecursionError) as exc:
        error = "teamLimit" if str(exc) in ("teamLimit", "apiLimit") else "teamChanged"
        return "", error, dict(sent=False, unknown=False, estimated=0, tokens=0)
    actual = amount
    ledger = dict(reserved=amount, tokens=None, estimated=None, unknown=True, sent=None)

    def cancelled():
        return (stopped() or not providers.authorized(p, key) or
                (project and providers.rule(project, p["id"]) != access))

    def before():
        return not cancelled() and providers.confirm_dispatch(p, project, access)

    try:
        answer = api_client.request(p, key, prompt, p["max_output"], cancelled, before,
                                    options=options)
        ledger.update(sent=True, unknown=False)
        if answer.counts is not None:
            actual = providers.cost(p, *answer.counts)
            ledger.update(tokens=sum(answer.counts), estimated=actual if amount else None)
        if answer.truncated:
            return "", "teamTruncated", ledger
        return answer.text, "", ledger
    except api_client.RequestError as exc:
        if exc.unbilled:
            actual = 0
            ledger.update(unknown=False, estimated=0, sent=bool(exc.status))
        return "", exc.code, ledger
    finally:
        providers.settle(p["id"], date, amount, actual)
