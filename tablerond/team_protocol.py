"""Strict, bounded participant requests. The caller supplies the authenticated turn type."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass

from . import safeio
from .team_policy import TOOLS, number, require

MAX_BYTES = 64 * 1024
MAX_BATCH = 12
ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}")
MANAGEMENT = {
    "hire": ("grade profile model purpose staffing_reason expected_benefit selection_reason", "effort"),
    "appoint": ("seat perform assign delegate", ""),
    "assign": ("seat tools", "objective"),
    "skill": ("seat name version", ""),
    "meet": ("mode question participants inputs calls decider output", ""),
    "freeze": ("seat", ""),
    "resume": ("hold", ""),
    "submit": ("result evidence", ""),
    "escalate": ("instruction impact evidence alternative", ""),
    "configure": ("seat profile model reason", "effort"),
    "replace": ("seat profile model reason", "effort"),
    "split": ("seat objective reason", ""),
    "transfer": ("seat parent reason", ""),
    "retire": ("seat parent reason", ""),
    "return": ("seat reason", ""),
    "review": ("seat result evidence", ""),
    "ready": ("seat result evidence", ""),
    "takeover": ("seat result reason", ""),
    "handback": ("seat result reason", ""),
    "reallocate": ("seat destination metric amount", ""),
    "consult": ("seat question output", ""),
    "deliver": ("result evidence", ""),
}


def identifier(value):
    require(isinstance(value, str) and ID.fullmatch(value), "invalid reference")
    return value


def fields(obj, required, optional=""):
    require(type(obj) is dict and set(required.split()) <= obj.keys() <= set((required + " " + optional).split()),
            "unexpected or missing fields")


def unique(pairs):
    require(len(pairs) == len(dict(pairs)), "duplicate field")
    return dict(pairs)


def encode(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":"))


def decode(raw, *, native):
    try:
        if native:
            require(type(raw) is dict, "native object required")
            raw = encode(raw)
        require(type(raw) is str and len(raw) <= MAX_BYTES and len(raw.encode()) <= MAX_BYTES, "invalid response size")
        data = json.loads(raw, object_pairs_hook=unique)
        safeio.load_json(encode(data).encode())
        return data
    except (RecursionError, TypeError, ValueError, OverflowError) as exc:
        raise ValueError("invalid structured response") from exc


@dataclass(frozen=True)
class Request:
    key: str
    revision: int
    action: str
    task: str
    arguments: dict
    after: tuple[str, ...] = ()


def management(raw):
    data = decode(raw, native=False)
    fields(data, "report requests")
    require(type(data["report"]) is str and data["report"].strip(), "missing report")
    batch = data["requests"]
    require(type(batch) is list and len(batch) <= MAX_BATCH, "batch limit")
    requests, seen = [], set()
    for item in batch:
        fields(item, "request_id expected_revision action task arguments", "after")
        key, task, action = map(identifier, (item["request_id"], item["task"], item["action"]))
        after, args = item.get("after", []), item["arguments"]
        require(key not in seen and type(after) is list and all(identifier(k) in seen for k in after), "dependency")
        require(number(item["expected_revision"], 0) and action in MANAGEMENT, "invalid action or revision")
        fields(args, *MANAGEMENT[action])
        for name, value in args.items():
            if name in ("perform", "assign", "delegate", "tools", "participants", "inputs"):
                require(type(value) is list and all(identifier(v) for v in value), "reference list")
            elif name in ("version", "calls", "amount"):
                require(number(value), "invalid count")
            elif name in ("seat", "profile", "decider", "hold", "name", "grade", "mode", "parent", "destination", "metric"):
                identifier(value)
            else:
                require(type(value) is str and (value.strip() or name == "effort") and len(value) <= 8192, "text")
        requests.append(Request(key, item["expected_revision"], action, task, args, tuple(after)))
        seen.add(key)
    return data["report"], requests


def tool(raw, *, native=False):
    data = decode(raw, native=native)
    fields(data, "request_id tool snapshot arguments")
    key, name, snapshot = map(identifier, (data["request_id"], data["tool"], data["snapshot"]))
    require(name in TOOLS and type(data["arguments"]) is dict, "unsupported tool")
    return key, name, snapshot, data["arguments"]
