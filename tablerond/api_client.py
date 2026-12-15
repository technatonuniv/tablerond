"""Stateless API adapters. One request per call. No redirects, provider sessions or retries."""
from __future__ import annotations

import http.client
import json
import re
import threading
import time
from concurrent.futures import Future
from contextlib import closing
from dataclasses import dataclass
from urllib.parse import urlsplit

from . import api_tools, network, team_protocol
from .catalog import ENDPOINTS
from .config import CFG, VERSION

MAX_RESPONSE = 4_000_000
_SLOTS = threading.BoundedSemaphore(16)


class RequestError(Exception):
    """Only fixed local error codes may reach the chat. A remote error body can echo secrets."""

    def __init__(self, code: str, *, unbilled=False, status=0):
        self.code, self.unbilled, self.status = code, unbilled, status
        super().__init__(code)


@dataclass(frozen=True)
class Answer:
    text: str
    counts: tuple[int, int] | None
    truncated: bool


def encode(p: dict, prompt: str, maximum: int, options=None):
    body = _encode(p, prompt, maximum)
    if options:
        team_protocol.fields(options, "", "effort native structured")
        if options.get("effort"):
            if p["provider"] != "openai" or options["effort"] not in ("low", "medium", "high"):
                raise RequestError("apiUnavailable", unbilled=True)
            body["reasoning"] = dict(effort=options["effort"])
        if options.get("native"):
            body["tools"] = api_tools.definition(ENDPOINTS[p["provider"]].protocol, options["native"])
    return body


def _encode(p: dict, prompt: str, maximum: int):
    provider, model = p["provider"], p["model"]
    protocol = ENDPOINTS[provider].protocol
    if protocol == "gemini":
        return {"contents": [{"role": "user", "parts": [{"text": prompt}]}],
                "generationConfig": {"maxOutputTokens": maximum}}
    if protocol == "responses":
        body = dict(model=model, input=prompt, max_output_tokens=maximum, store=False)
        if provider == "perplexity":
            body.update(tools=[], max_steps=1)
        return body
    body = dict(model=model, messages=[{"role": "user", "content": prompt}], stream=False)
    if protocol == "ollama":
        body["options"] = {"num_predict": maximum}
    else:
        body["max_completion_tokens" if protocol == "completion" else "max_tokens"] = maximum
    return body


def _headers(provider: str, key: str):
    headers = {"Content-Type": "application/json", "Accept": "application/json", "Connection": "close",
               "User-Agent": f"Tablerond/{VERSION}"}
    if ENDPOINTS[provider].local:
        return headers
    if not key:
        raise RequestError("apiLocked", unbilled=True)
    if provider == "anthropic":
        headers.update({"x-api-key": key, "anthropic-version": "2023-06-01"})
    elif ENDPOINTS[provider].protocol == "gemini":
        headers["x-goog-api-key"] = key
    elif provider == "azure":
        headers["api-key"] = key
    else:
        headers["Authorization"] = ("Api-Key " if provider == "yandex" else "Bearer ") + key
    return headers


def _counts(usage, a, b, total=None):
    if not isinstance(usage, dict):
        return None
    x, y = usage.get(a), usage.get(b)
    if any(type(n) is not int or not 0 <= n <= 100_000_000 for n in (x, y)) or not x + y:
        return None
    # Some models include reasoning only in the total.
    n = usage.get(total) if total else None
    if type(n) is int and x + y < n <= 100_000_000:
        y = n - x
    return x, y


def decode(protocol: str, data: dict, native=(), *, structured=False) -> Answer:
    if data.get("error"):
        raise RequestError("apiBadReply")
    usage = data.get("usage")
    tool = api_tools.extract(protocol, data, native) if native else None
    if protocol == "responses":
        if data.get("status") not in ("completed", "incomplete", None):
            raise RequestError("apiBadReply")
        text = "\n".join(part["text"] for item in data["output"] if item.get("type") == "message"
                         for part in item["content"] if part.get("type") == "output_text")
        counts = _counts(usage, "input_tokens", "output_tokens", "total_tokens")
        truncated = data.get("status") == "incomplete"
    elif protocol == "messages":
        text = "\n".join(part["text"] for part in data["content"] if part.get("type") == "text")
        counts = _counts(usage, "input_tokens", "output_tokens")
        truncated = data.get("stop_reason") == "max_tokens"
    elif protocol == "gemini":
        item = data["candidates"][0]
        text = "\n".join(part["text"] for part in item["content"]["parts"]
                         if "text" in part and not part.get("thought"))
        counts = _counts(data.get("usageMetadata"), "promptTokenCount", "candidatesTokenCount", "totalTokenCount")
        truncated = item.get("finishReason") == "MAX_TOKENS"
    elif protocol == "ollama":
        text = tool or data["message"]["content"]
        counts = _counts(data, "prompt_eval_count", "eval_count")
        truncated = data.get("done_reason") == "length"
    else:
        item = data["choices"][0]
        text = tool or item["message"]["content"]
        counts = _counts(usage, "prompt_tokens", "completion_tokens", "total_tokens")
        truncated = item.get("finish_reason") == "length"
    if native and not tool:
        try:
            team_protocol.fields(team_protocol.decode(text, native=False), "report")
        except (ValueError, TypeError):
            raise RequestError("apiBadReply") from None
    text = tool or text
    if not isinstance(text, str) or not text.strip():
        raise RequestError("apiBadReply")
    # Some compatible services put a reasoning block in front of the final message.
    if structured or native:
        if not tool and not truncated:
            api_tools.check_text(protocol, data)
        text = text.strip()
    else:
        text = re.sub(r"^\s*<think>.*?</think>", "", text, flags=re.S).strip()
    if not text or text.startswith("<think>") or len(text.encode("utf-8")) > 1_000_000:
        raise RequestError("apiBadReply")
    return Answer(text, counts, truncated)


def _connect(endpoint, url, deadline):
    if endpoint.local:
        conn = http.client.HTTPConnection("127.0.0.1", url.port, timeout=network.remaining(deadline))
        conn.connect()
        conn.auto_open = False
        return conn
    if url.scheme != "https" or url.username or url.port is not None:
        raise RequestError("apiLocked", unbilled=True)
    return network.public_connection(url, deadline)


def request(p: dict, key: str, prompt: str, maximum: int, stopped, before_send=None, *, options=None) -> Answer:
    deadline = time.monotonic() + min(600, max(1, int(CFG.get("turn_timeout_minutes", 25)) * 60))
    if CFG.get("demo") or stopped() or not _SLOTS.acquire(blocking=False):
        raise RequestError("apiUnavailable", unbilled=True)
    # A shutdown from another thread does not reliably wake a blocked socket read on Windows.
    # Return control to the chat promptly, but keep the slot occupied until the worker really exits.
    result = Future()
    cancelled = threading.Event()
    active = []

    def exchange():
        try:
            result.set_result(_exchange(p, key, prompt, maximum, deadline, active,
                                        lambda: cancelled.is_set() or stopped(), before_send, options))
        except RequestError as error:
            result.set_exception(error)
        except Exception:
            result.set_exception(RequestError("apiNetwork"))
        finally:
            _SLOTS.release()

    try:
        threading.Thread(target=exchange, daemon=True).start()
    except RuntimeError:
        _SLOTS.release()
        raise RequestError("apiUnavailable", unbilled=True) from None
    while True:
        try:
            return result.result(timeout=0.1)
        except TimeoutError:
            if stopped() or time.monotonic() >= deadline:
                cancelled.set()
                if active:
                    network.interrupt(active[0])
                raise RequestError("apiNetwork", unbilled=not active) from None


def _exchange(p, key, prompt, maximum, deadline, active, cancelled, before_send, options=None):
    sent = False
    try:
        endpoint = ENDPOINTS[p["provider"]]
        url = urlsplit(endpoint.address(p))
        payload = json.dumps(encode(p, prompt, maximum, options), ensure_ascii=False).encode("utf-8")
        headers = _headers(p["provider"], key)
        with closing(_connect(endpoint, url, min(deadline, time.monotonic() + 10))) as conn:
            sock = conn.sock
            sock.settimeout(network.remaining(deadline))

            if before_send is not None and not before_send():
                raise RequestError("apiChanged", unbilled=True)
            active.append(sock)
            if cancelled() or time.monotonic() >= deadline:
                raise RequestError("apiUnavailable", unbilled=True)
            sent = True
            conn.request("POST", url.path, payload, headers)
            with conn.getresponse() as response:
                status = response.status
                if status != 200:
                    raise RequestError("apiHttp", status=status, unbilled=status in (400, 401, 403, 404, 413, 422, 429))
                if response.headers.get("Content-Encoding", "identity") != "identity":
                    raise RequestError("apiBadReply")
                raw = response.read(MAX_RESPONSE + 1)
                if len(raw) > MAX_RESPONSE or response.length:
                    raise RequestError("apiBadReply")
        data = json.loads(raw.decode("utf-8"), object_pairs_hook=team_protocol.unique)
        answer = decode(endpoint.protocol, data, (options or {}).get("native"),
                        structured=bool(options and options.get("structured")))
        if key and key in answer.text:
            raise RequestError("apiBadReply")
        return answer
    except RequestError:
        raise
    except (OSError, http.client.HTTPException):
        raise RequestError("apiNetwork", unbilled=not sent) from None
    except (TypeError, ValueError, KeyError, IndexError, AttributeError, RecursionError, OverflowError):
        raise RequestError("apiBadReply" if sent else "apiNetwork", unbilled=not sent) from None
