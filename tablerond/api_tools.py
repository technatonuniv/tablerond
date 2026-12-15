"""Optional single mediated function. Provider tool output never executes here."""
from __future__ import annotations

import json

from . import team_protocol
from .team_policy import TOOLS, require

SUPPORTED = ("chat", "completion", "ollama", "messages", "responses")


def definition(protocol, names):
    require(protocol in SUPPORTED and names and set(names) <= TOOLS, "wsDenied")
    schema = dict(type="object", required=["request_id", "snapshot", "tool", "arguments"],
                  additionalProperties=False, properties=dict(request_id=dict(type="string"),
                  snapshot=dict(type="string"), tool=dict(type="string", enum=sorted(names)),
                  arguments=dict(type="object")))
    spec = dict(name="tablerond", description="Propose one local operation for validation and authorization.")
    if protocol == "messages":
        return [dict(spec, input_schema=schema)]
    if protocol == "responses":
        return [dict(spec, type="function", parameters=schema, strict=False)]
    return [dict(type="function", function=dict(spec, parameters=schema))]


def check_text(protocol, data):
    """Structured requests accept a single completed text response and no second channel."""
    if protocol == "messages":
        parts = data["content"]
        require(data.get("stop_reason") == "end_turn" and len(parts) == 1 and
                parts[0]["type"] == "text" and data.get("role", "assistant") == "assistant", "apiBadReply")
    elif protocol == "responses":
        payload = [x for x in data["output"] if x.get("type") != "reasoning"]
        require(data.get("status") == "completed" and len(payload) == 1 and payload[0]["type"] == "message"
                and payload[0].get("status", "completed") == "completed"
                and payload[0].get("role", "assistant") == "assistant" and len(payload[0]["content"]) == 1
                and payload[0]["content"][0].get("type") == "output_text", "apiBadReply")
    elif protocol == "gemini":
        items = data["candidates"]
        require(len(items) == 1 and items[0]["finishReason"] == "STOP", "apiBadReply")
        content = items[0]["content"]
        require(content.get("role") == "model" and all("functionCall" not in p for p in content["parts"]), "apiBadReply")
        parts = [p for p in content["parts"] if not p.get("thought")]
        require(len(parts) == 1 and "text" in parts[0] and "functionCall" not in parts[0], "apiBadReply")
    else:
        if protocol == "ollama":
            message = data["message"]
            require(data.get("done") is True and data.get("done_reason") in ("stop", None), "apiBadReply")
        else:
            require(len(data["choices"]) == 1 and data["choices"][0]["finish_reason"] == "stop", "apiBadReply")
            message = data["choices"][0]["message"]
        require(message.get("role", "assistant") == "assistant" and not message.get("tool_calls")
                and not message.get("function_call") and not message.get("refusal"), "apiBadReply")


def extract(protocol, data, names):
    """Allow a final report or exactly one call. Reject mixed text, extra and unfinished actions."""
    calls = []
    if protocol == "messages":
        calls = [x for x in data["content"] if x.get("type") == "tool_use"]
        if calls:
            require(data.get("stop_reason") == "tool_use" and len(data["content"]) == 1
                    and data.get("role", "assistant") == "assistant", "apiBadReply")
            raw = calls[0]["input"]
    elif protocol == "responses":
        payload = [x for x in data["output"] if x.get("type") != "reasoning"]
        calls = [x for x in payload if x.get("type") == "function_call"]
        if calls:
            require(len(payload) == 1 and data.get("status") == "completed" and
                    calls[0].get("status", "completed") == "completed", "apiBadReply")
            raw = calls[0]["arguments"]
    else:
        if protocol == "ollama":
            message = data["message"]
            complete = data.get("done") is True and data.get("done_reason") in ("stop", None)
        else:
            require(len(data["choices"]) == 1, "apiBadReply")
            first = data["choices"][0]
            message, complete = first["message"], first.get("finish_reason") == "tool_calls"
        entries = message.get("tool_calls", [])
        if entries:
            require(message.get("role", "assistant") == "assistant" and not message.get("function_call")
                    and not message.get("refusal"), "apiBadReply")
            require(complete and not message.get("content") and len(entries) == 1 and
                    entries[0].get("type", "function") == "function", "apiBadReply")
            calls = [entries[0]["function"]]
            raw = calls[0]["arguments"]
    if calls:
        require(len(calls) == 1 and calls[0]["name"] == "tablerond", "apiBadReply")
        value = team_protocol.decode(raw, native=isinstance(raw, dict))
        _, operation, _, _ = team_protocol.tool(value, native=True)
        require(operation in names, "apiBadReply")
        return team_protocol.encode(value)
    return None


def overhead(options):
    return len(json.dumps(options, ensure_ascii=False).encode()) if options else 0
