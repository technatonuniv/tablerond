"""Owner-defined API participants. The registry contains settings, counters and optional OS-protected references."""
from __future__ import annotations

import json
import re
import secrets
import threading
import time
from contextlib import contextmanager, nullcontext
from decimal import Decimal

from . import api_access, config, key_store, safeio
from .config import CFG
from .catalog import ENDPOINTS

PROFILE_ID = re.compile(r"api-[a-f0-9]{18}")
_LOCK = threading.RLock()
# Bind a key to an immutable destination. It never goes into CFG, a child environment or the profile file.
_KEYS: dict[tuple, str] = {}
UNIT = 10**12  # USD in picodollars. A microdollar per million tokens is one unit per token.


def _integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValueError("invalid API limit")
    return value


def _price(value):
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,6}(?:\.[0-9]{1,6})?", value):
        raise ValueError("invalid API price")
    return value


def _profile(ident: str, data: dict) -> dict:
    provider, model = data.get("provider"), data.get("model")
    if not PROFILE_ID.fullmatch(ident) or not isinstance(provider, str) or provider not in ENDPOINTS:
        raise ValueError("invalid API provider")
    endpoint = ENDPOINTS[provider]
    resource = data.get("resource", "")
    endpoint.validate(resource, model)
    name = data.get("name") or endpoint.name.split(" · ")[0]
    if (not isinstance(name, str) or name.startswith(("sk-", "AIza"))
            or not re.fullmatch(r"[\w ·.()+-]{1,40}", name) or not name.strip()):
        raise ValueError("invalid API name")
    daily = _integer(data.get("daily", 20), 1, 10000)
    maximum = _integer(data.get("max_output", 2048), 64, 65536)
    rates = {k: _price(data.get(k, "0")) for k in ("input_price", "output_price", "cap")}
    a, b, cap = map(Decimal, rates.values())
    if bool(a) != bool(b) or (cap and not a) or (endpoint.local and (a or b or cap)):
        raise ValueError("invalid API rates")
    return dict(id=ident, provider=provider, resource=resource, name=name.strip(), model=model,
                max_output=maximum, daily=daily, **rates)


def _identity(p: dict) -> tuple:
    return config.storage(), p["id"], p["provider"], p["resource"], p["model"], p.get("vault")


def _read() -> dict:
    if CFG.get("demo"):
        return dict(CFG.get("_api", {}))
    try:
        data = json.loads(safeio.read_bytes(config.storage() / "api.json", 2_000_000))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict) or len(data) > 64:
        raise ValueError("invalid API registry")
    result = {}
    for ident, record in data.items():
        # A partial record is never an instruction to reset a spending limit.
        required = {"daily", "max_output", "cap", "input_price", "output_price"}
        if (not isinstance(record, dict) or not required <= record.keys() or record.get("id") != ident
                or not isinstance(record.get("date"), str)
                or not re.fullmatch(r"(?:[0-9]{4}-[0-9]{2}-[0-9]{2})?", record["date"])):
            raise ValueError("invalid API registry")
        result[ident] = dict(_profile(ident, record), date=record["date"],
                             calls=_integer(record.get("calls"), 0, 10000),
                             cost=_integer(record.get("cost"), 0, 10**26))
        if "access" in record:
            result[ident]["access"] = api_access.validate(record["access"])
        if "vault" in record:
            ticket = record["vault"]
            if not isinstance(ticket, str) or not 1 <= len(ticket) <= 24000 or ENDPOINTS[record["provider"]].local:
                raise ValueError("invalid credential record")
            result[ident]["vault"] = ticket
    return result


@contextmanager
def _transaction():
    # Always compare with the current file under the same lock as the update, even on a second port.
    with _LOCK, (nullcontext() if CFG.get("demo") else safeio.data_lock(config.storage() / "api.lock")):
        data = _read()
        yield data
        if not CFG.get("demo"):
            if len(json.dumps(data, ensure_ascii=False, indent=1).encode()) > 2_000_000:
                raise ValueError("API registry full")
            config.write_json(config.storage() / "api.json", data)
        _publish(data)


def _publish(data):
    CFG["_api"] = data
    active = {_identity(p) for p in data.values()}
    for k in list(_KEYS):
        if k not in active:
            del _KEYS[k]


def reload_profiles():
    with _LOCK:
        data = _read()
        _publish(data)
        if CFG.get("demo"):
            return
        for p in data.values():
            if p.get("vault") and _identity(p) not in _KEYS:
                try:
                    _KEYS[_identity(p)] = key_store.restore(p)
                except key_store.Unavailable:
                    # Keep the original record for recovery. Other participants can still be used.
                    continue


def profiles() -> dict:
    return CFG.get("_api", {})


def profile(ident: str) -> dict | None:
    return profiles().get(ident)


def ready(p: dict | None) -> bool:
    if not p:
        return False
    with _LOCK:
        return bool(CFG.get("demo") or ENDPOINTS[p["provider"]].local or _identity(p) in _KEYS)


def authorized(p: dict, key: str) -> bool:
    """A connection waiting on DNS or TLS may have been locked or removed meanwhile."""
    with _LOCK:
        current = profile(p["id"])
        return bool(current and _identity(p) == _identity(current) and not CFG.get("demo") and
                    (ENDPOINTS[p["provider"]].local or (key and _KEYS.get(_identity(p)) == key)))


def public_info(p: dict) -> dict:
    today = p["date"] == time.strftime("%Y-%m-%d")
    return dict(api=True, found=ready(p), remembered=bool(p.get("vault")), **_profile(p["id"], p), calls_today=p["calls"] if today else 0,
                cost_today=p["cost"] / UNIT if today else 0, local=ENDPOINTS[p["provider"]].local)


def usage_view() -> dict:
    today = time.strftime("%Y-%m-%d")
    return {ident: [p["calls"], p["cost"] / UNIT] if p["date"] == today else [0, 0]
            for ident, p in profiles().items()}


@contextmanager
def _edit_credentials(changes):
    # The OS store and the JSON registry have no shared transaction. Commit the new reference first.
    # Roll back a new external slot on failure, and retire the previous one only after commit.
    try:
        with _transaction() as records:
            yield records
    except Exception:
        if changes.get("created") and not key_store.discard(changes["created"]):
            raise ValueError("apiStoreRollback") from None
        raise


def configure(data: dict, *, warnings: list | None = None) -> str:
    op = data.get("op")
    ident = "api-" + secrets.token_hex(9) if op == "add" else data.get("id")
    if not isinstance(ident, str) or not PROFILE_ID.fullmatch(ident):
        raise ValueError("invalid API id")
    key = data.get("key", "")
    if not isinstance(key, str) or (key and (CFG.get("demo") or not re.fullmatch(r"[!-~]{8,8192}", key))):
        raise ValueError("invalid API key")
    if "remember" in data and type(data["remember"]) is not bool:
        raise ValueError("invalid API key preference")
    with _LOCK:
        cached = profile(ident)
        if op == "lock":
            if key or not cached:
                raise ValueError("invalid API action")
            _KEYS.pop(_identity(cached), None)
            if not cached.get("vault"):
                return ident
        changes = {}
        with _edit_credentials(changes) as records:
            old = records.get(ident)
            if old and (not cached or _identity(old) != _identity(cached)):
                raise ValueError("apiProfileChanged")
            if op == "add":
                if old or len(records) >= 64:
                    raise ValueError("API profile limit reached")
                p = dict(_profile(ident, data), date="", calls=0, cost=0)
                if not data.get("name"):
                    # Make default @mentions unambiguous when several models share a provider.
                    used = {r["name"].casefold() for r in records.values()}
                    base, n = p["name"], 2
                    while p["name"].casefold() in used:
                        p["name"] = f"{base}-{n}"
                        n += 1
            elif not old:
                raise ValueError("unknown API profile")
            elif op == "edit":
                if any(data.get(k, old[k]) != old[k] for k in ("provider", "model", "resource")):
                    raise ValueError("create a separate profile for another model")
                p = dict(old, **_profile(ident, {**old, **data}))
            elif op in ("lock", "remove"):
                p = dict(old)
            else:
                raise ValueError("invalid API action")
            if key and (ENDPOINTS[p["provider"]].local or op == "remove" or
                        any(key in str(value) for value in p.values())):
                raise ValueError("invalid API key")
            remember = data.get("remember", bool(p.get("vault"))) and op not in ("lock", "remove")
            active = (key or _KEYS.get(_identity(p))) if op not in ("lock", "remove") else None
            if remember and (key or not p.get("vault")):
                if not active or CFG.get("demo") or ENDPOINTS[p["provider"]].local:
                    raise key_store.Unavailable()
                p["vault"] = key_store.protect(p, active)
                changes["created"] = p
            if not remember:
                p.pop("vault", None)
            if op == "remove":
                del records[ident]
            else:
                records[ident] = p
        if active:
            _KEYS[_identity(p)] = active
        if old and old.get("vault") and old.get("vault") != p.get("vault"):
            if not key_store.discard(old) and warnings is not None:
                warnings.append("apiStoreCleanup")
    return ident


def set_access(project, data: dict):
    scope = api_access.scope(project)
    with _transaction() as records:
        p = records.get(data.get("id"))
        if not p or not profile(p["id"]) or _identity(p) != _identity(profile(p["id"])):
            raise ValueError("apiProfileChanged")
        api_access.change(p, scope, data)


def forget_project(project):
    if not profiles():
        return
    try:
        scope = api_access.scope(project)
    except (ValueError, OSError):
        return
    with _transaction() as records:
        for p in records.values():
            p.get("access", {}).pop(scope, None)


def rule(project, ident):
    return api_access.lookup(profile(ident), api_access.scope(project))


def cost(p: dict, inputs: int, outputs: int) -> int:
    return sum(int(Decimal(p[k]) * 1_000_000) * n for k, n in
               (("input_price", inputs), ("output_price", outputs)))


def _checked_profile(records, p, project, access):
    ident = p["id"]
    current = records.get(ident)
    if (not current or _identity(current) != _identity(p) or _profile(ident, current) != _profile(ident, p)
            or CFG.get("demo") or not ready(p)):
        raise ValueError("apiLocked")
    if access is not None and api_access.lookup(current, api_access.scope(project)) != access:
        raise ValueError("apiChanged")
    return current


def confirm_dispatch(p, project, access) -> bool:
    # Another instance can change the registry during DNS or TLS. Never hold a lock over network I/O.
    with _LOCK, safeio.data_lock(config.storage() / "api.lock"):
        _checked_profile(_read(), p, project, access)
    return True


def reserve(p: dict, amount: int, *, project=None, access=None) -> tuple[str, str]:
    """Reserve both limits before a single network attempt. Ambiguous failures keep their reservation."""
    with _transaction() as records:
        current = _checked_profile(records, p, project, access)
        date = time.strftime("%Y-%m-%d")
        if current["date"] != date:
            current.update(date=date, calls=0, cost=0)
        cap = int(Decimal(p["cap"]) * UNIT)
        if current["calls"] >= p["daily"] or (cap and current["cost"] + amount > cap):
            raise ValueError("apiLimit")
        current["calls"] += 1
        current["cost"] += amount
        return date, _KEYS.get(_identity(p), "")


def settle(ident: str, date: str, reserved: int, actual: int) -> None:
    if actual == reserved:
        return
    with _transaction() as records:
        current = records.get(ident)
        if current and current["date"] == date:
            if current["cost"] < reserved:
                raise ValueError("invalid API balance")
            current["cost"] += actual - reserved
