"""Explicit, metered protocol checks on disposable data without project context."""
from __future__ import annotations

import json
import time

from . import config, providers, safeio, team_connections as connections, team_protocol as protocol, team_tools
from .team_policy import require
from .team_store import digest, uid, valid_id

STEPS = ("request", "result", "correct")


def identity(card):
    return digest([card["signature"], card["transport"], card["platform"], card.get("maximum"),
                   card.get("effort"), config.VERSION])


def evidence(teams, card):
    if card.get("transport") == "cli":
        return dict(isolation="unverified", protocol="unverified")
    path = teams.store.root / ("proof-" + identity(card) + ".json")
    try:
        value = safeio.load_json(safeio.read_bytes(path, 16384, root=teams.store.root))
        require(value["signature"] == identity(card) and value.pop("checksum") == digest(value), "teamIntegrity")
        return value
    except (ValueError, KeyError, TypeError, OSError):
        return dict(isolation="text", protocol="unverified")


def save(teams, card, checks):
    proof = dict(signature=identity(card), isolation="text", adapter=config.VERSION, checked=int(time.time()),
                 checks=checks, unit="request", protocol="failed" if not all(checks.values()) else
                 "verified" if len(checks) == len(STEPS) else "unverified")
    root = teams.store.directory()
    name = "proof-" + proof["signature"]
    with safeio.data_lock(root / (name + ".lock")):
        safeio.write_bytes(root / (name + ".json"), protocol.encode(dict(proof, checksum=digest(proof))).encode(), root=root)
    return proof


def test_context(teams, profile, key, checks, sample):
    card = connections.connection(profile, demo=teams.demo)
    connections.allowed(card, [])
    index = len(checks)
    task = dict(request_id=key, snapshot="V1")
    if index == 0:
        task.update(instruction="Request read_file with the path sample.txt.")
    elif index == 1:
        task.update(instruction="Read the previous result. Request search_code with its content as query.",
                    result=sample)
    else:
        task.update(instruction="Correct this error. Request read_file with the suggested offset and path.",
                    error="Invalid read offset", path="sample.txt", offset=1)
    prompt = ('Return exactly one JSON object with request_id, snapshot, tool, arguments. '
              'No other fields, Markdown or explanation. This is a disposable sample.\n' + protocol.encode(task))
    amount = 0 if teams.demo else connections.estimate(providers.profile(profile), prompt)
    return dict(card=card, step=STEPS[index], prompt=prompt, reserve=amount if teams.demo or amount else None)


def preview(teams, data):
    if "next" in data:
        protocol.fields(data, "next")
        profile, signature, checks, sample = teams._consume("probe-next", data["next"])
    else:
        protocol.fields(data, "profile")
        profile, signature, checks, sample = data["profile"], None, {}, None
    key = uid()
    ctx = test_context(teams, profile, key, checks, sample)
    require(not signature or signature == identity(ctx["card"]), "teamChanged")
    return dict(ctx, token=teams._ticket("probe", (profile, key, checks, sample, digest(ctx))))


def dispatch(teams, data):
    protocol.fields(data, "token")
    profile, key, checks, sample, fingerprint = teams._consume("probe", valid_id(data["token"]))
    ctx = test_context(teams, profile, key, checks, sample)
    require(fingerprint == digest(ctx), "teamChanged")
    card, step = ctx["card"], ctx["step"]
    content = sample["content"] if sample else uid()
    expected = {"request": ("read_file", dict(path="sample.txt")),
                "result": ("search_code", dict(query=content)),
                "correct": ("read_file", dict(path="sample.txt", offset=1))}
    name, args = expected[step]
    if teams.demo:
        raw = json.dumps(dict(request_id=key, snapshot="V1", tool=name, arguments=args))
        error, usage = "", dict(tokens=0, estimated=0, demo=True)
    else:
        raw, error, usage = connections.request(card, None, ctx["prompt"], teams.closing.is_set)
    if error:
        return dict(error=error, usage=usage)
    try:
        request, action, version, values = protocol.tool(raw)
        require((request, action, version, values) == (key, name, "V1", args), "teamReply")
        scope = team_tools.Scope(frozenset({"read_file", "search_code"}), ("sample.txt",), (), ("sample.txt",))
        result = team_tools.Copy({"sample.txt": content}).prepare(name, version, values, scope).result
        checks[step] = True
    except (ValueError, KeyError, TypeError):
        checks[step] = False
        return dict(error="teamReply", proposal=raw[:4096], usage=usage, evidence=save(teams, card, checks))
    value = dict(usage=usage, evidence=save(teams, card, checks))
    if len(checks) < len(STEPS):
        value["next"] = teams._ticket("probe-next", (profile, identity(card), checks, sample or result))
    return value
