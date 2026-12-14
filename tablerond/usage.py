"""What a participant has used: context window per chat, plan limits per account (read from Claude's stream
and Codex's session files) and the daily call counts for the user's own limits.
"""
from __future__ import annotations

import json
import os
import threading
import time
from contextlib import nullcontext
from pathlib import Path

from . import config, safeio
from .config import BUILTIN, CFG, write_json


QUOTAS: dict = {a: None for a in BUILTIN}


def codex_home() -> Path:
    return Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")


USAGE_LOCK = threading.Lock()


def usage_path() -> Path | None:
    return config.SETTINGS_PATH.parent / "usage.json" if config.SETTINGS_PATH else None


def calls_today(who: str) -> int:
    path = usage_path()
    with USAGE_LOCK:
        return _counts(path, time.strftime("%Y-%m-%d")).get(who, 0)


def _counts(path: Path | None, today: str) -> dict:
    if path is None or CFG.get("demo"):
        return CFG.setdefault("_simulated_calls", {}).setdefault(today, {})
    try:
        data = json.loads(safeio.read_bytes(path, 1_000_000))
    except FileNotFoundError:
        return {}
    if not isinstance(data, dict) or not isinstance(data.get(today, {}), dict):
        raise ValueError("invalid daily call counts")
    counts = data.get(today, {})
    if any(type(n) is not int or n < 0 for n in counts.values()):
        raise ValueError("invalid daily call counts")
    return counts


def reserve_call(who: str) -> bool:
    """All seats and all chats reserve against one CLI counter before dispatch."""
    path = usage_path()
    lock = safeio.data_lock(path.with_suffix(".lock")) if path is not None and not CFG.get("demo") else nullcontext()
    with USAGE_LOCK, lock:
        today = time.strftime("%Y-%m-%d")
        counts = _counts(path, today)
        used, limit = counts.get(who, 0), limit_of(who)
        if limit and used >= limit:
            return False
        counts[who] = used + 1
        if path is not None and not CFG.get("demo"):
            write_json(path, {today: counts})
        return True


def limit_of(who: str) -> int:
    try:
        return max(0, int((CFG.get("daily_limits") or {}).get(who) or 0))
    except (TypeError, ValueError):
        return 0


def limited(who: str) -> bool:
    n = limit_of(who)
    return bool(n) and calls_today(who) >= n


WINDOW_MINUTES = {"five_hour": 300, "seven_day": 10080, "seven_day_opus": 10080, "seven_day_sonnet": 10080}


def claude_limits(info: dict) -> dict | None:
    windows = info.get("unifiedWindows") or ({info["rateLimitType"]: info} if info.get("rateLimitType") else {})
    out = []
    for name, w in windows.items():
        if not isinstance(w, dict) or w.get("utilization") is None:
            continue
        out.append({"name": name, "minutes": WINDOW_MINUTES.get(name), "used": round(float(w["utilization"]) * 100, 1),
                    "resets_at": w.get("resetsAt"), "status": w.get("status")})
    return {"windows": sorted(out, key=lambda w: w["minutes"] or 0), "updated": time.time()} if out else None


def codex_limits(rate: dict | None) -> dict | None:
    if not isinstance(rate, dict):
        return None
    out = []
    for key in ("primary", "secondary"):
        w = rate.get(key)
        if isinstance(w, dict) and w.get("used_percent") is not None:
            out.append({"name": key, "minutes": w.get("window_minutes"), "used": float(w["used_percent"]),
                        "resets_at": w.get("resets_at")})
    if not out:
        return None
    return {"windows": sorted(out, key=lambda w: w["minutes"] or 0), "plan": rate.get("plan_type"), "updated": time.time()}


def claude_context(result: dict, model: str | None) -> dict:
    usage = result.get("usage") or {}
    last = (usage.get("iterations") or [usage])[-1] or {}
    used = sum(int(last.get(k) or 0) for k in ("input_tokens", "cache_read_input_tokens",
                                                 "cache_creation_input_tokens", "output_tokens"))
    per_model = result.get("modelUsage") or {}
    info = per_model.get(model or "") or max(per_model.values(), key=lambda m: m.get("contextWindow") or 0, default={})
    return {"model": model, "used": used, "window": info.get("contextWindow"), "cost": result.get("total_cost_usd")}


def parse_claude_stream(stdout: str) -> tuple[dict | None, str | None, dict | None]:
    """(result event, model, quota) from `claude -p --output-format stream-json` output."""
    result = model = limits = None
    for line in stdout.splitlines():
        if not line.startswith("{"):
            continue
        try:
            event = json.loads(line)
        except ValueError:
            continue
        kind = event.get("type")
        if kind == "system" and event.get("subtype") == "init":
            model = event.get("model")
        elif kind == "rate_limit_event":
            limits = claude_limits(event.get("rate_limit_info") or {}) or limits
        elif kind == "result":
            result = event
    return result, model, limits


def tail_lines(path: Path, size: int = 512 * 1024) -> list[str]:
    with path.open("rb") as f:
        f.seek(0, 2)
        end = f.tell()
        f.seek(max(0, end - size))
        return f.read().decode("utf-8", "replace").splitlines()


def parse_codex_rollout(path: Path) -> dict:
    """Last context size, window, model and quota from a Codex session file."""
    out: dict = {}
    for line in reversed(tail_lines(path)):
        if '"token_count"' not in line and '"turn_context"' not in line:
            continue
        try:
            payload = json.loads(line).get("payload") or {}
        except ValueError:
            continue
        if payload.get("type") == "token_count":
            info = payload.get("info") or {}
            last = info.get("last_token_usage") or {}
            if "used" not in out and last:
                out["used"] = int(last.get("total_tokens") or (last.get("input_tokens", 0) + last.get("output_tokens", 0)))
                out["window"] = info.get("model_context_window")
            if "limits" not in out and payload.get("rate_limits"):
                out["limits"] = codex_limits(payload["rate_limits"])
        elif "model" not in out and payload.get("model") and ("cwd" in payload or "approval_policy" in payload):
            out["model"] = payload["model"]
        if {"used", "limits", "model"} <= out.keys():
            break
    return out


ROLLOUTS: dict[str, Path] = {}


def _session_days(root: Path) -> list[Path]:
    return sorted((d for y in root.iterdir() if y.is_dir() for m in y.iterdir() if m.is_dir()
                   for d in m.iterdir() if d.is_dir()), reverse=True)


def codex_rollout(thread_id: str) -> Path | None:
    if thread_id in ROLLOUTS and ROLLOUTS[thread_id].exists():
        return ROLLOUTS[thread_id]
    root = codex_home() / "sessions"
    if not root.is_dir():
        return None
    for day in _session_days(root)[:60]:
        for f in day.glob(f"*{thread_id}.jsonl"):
            ROLLOUTS[thread_id] = f
            return f
    hits = list(root.rglob(f"*{thread_id}.jsonl"))
    if hits:
        ROLLOUTS[thread_id] = hits[0]
    return hits[0] if hits else None


def codex_latest_limits() -> dict | None:
    """Quota known before the first reply: the newest Codex session file of this account."""
    root = codex_home() / "sessions"
    try:
        files = sorted((f for d in _session_days(root)[:3] for f in d.glob("*.jsonl")),
                       key=lambda f: f.stat().st_mtime, reverse=True)
        for f in files[:5]:
            limits = parse_codex_rollout(f).get("limits")
            if limits:
                limits["updated"] = f.stat().st_mtime
                return limits
    except OSError:
        pass
    return None
