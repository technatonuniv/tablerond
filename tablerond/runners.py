"""How participants are called: built-ins, other CLIs, direct API profiles, the demo stand-in and a
one-call self-test. Each runner takes (chat, prompt), returns the reply text and records usage and spend.
"""
from __future__ import annotations

import json
import os
import re
import tempfile
import time
from pathlib import Path
from typing import TYPE_CHECKING

from . import providers, safeio
from .api_runner import ask_api
from .config import CFG, SAFE_VALUE, save_settings
from .registry import agent_defaults, all_agent_ids, base_of, custom_spec
from .procs import MAX_CLI_BYTES, SEAT, current_member, current_workdir, live_of, run
from .usage import QUOTAS, claude_context, claude_limits, codex_rollout, parse_claude_stream, parse_codex_rollout, reserve_call
from .clis import AGENT_INFO, STATE_LOCK, agent_exe

if TYPE_CHECKING:  # type hints only: importing chat at run time would be circular
    from .chat import Chat


def tool_label(name: str, args: dict) -> str:
    for key in ("file_path", "path", "pattern", "command", "url", "query", "glob"):
        if args.get(key):
            value = str(args[key]).replace("\\", "/")
            if key in ("file_path", "path"):
                value = "/".join(value.split("/")[-2:])
            return f"{name}: {value[:120]}"
    return name


def add_activity(live: dict, text: str) -> None:
    text = " ".join(str(text).split())[:140]
    if text:
        live["activity"] = (live.get("activity", []) + [text])[-6:]


def claude_line(live: dict, line: str) -> None:
    if not line.startswith("{"):
        return
    event = json.loads(line)
    kind = event.get("type")
    if kind == "stream_event":
        e = event.get("event") or {}
        if e.get("type") == "message_start":
            live["text"] = ""
        elif e.get("type") == "content_block_delta" and (e.get("delta") or {}).get("type") == "text_delta":
            live["text"] = live.get("text", "") + e["delta"].get("text", "")
    elif kind == "assistant":
        for c in (event.get("message") or {}).get("content") or []:
            if c.get("type") == "tool_use":
                add_activity(live, tool_label(c.get("name", "tool"), c.get("input") or {}))
    elif kind == "rate_limit_event":
        limits = claude_limits(event.get("rate_limit_info") or {})
        if limits:
            QUOTAS["claude"] = limits


def codex_line(live: dict, line: str) -> None:
    if '"item.' not in line:
        return
    event = json.loads(line)
    item = event.get("item") or {}
    kind, started = item.get("type"), event.get("type") == "item.started"
    if kind == "command_execution" and started:
        add_activity(live, "$ " + str(item.get("command", "")))
    elif kind == "reasoning" and not started and item.get("text"):
        add_activity(live, str(item["text"]).strip().splitlines()[0].strip("*"))
    elif kind == "web_search" and started:
        add_activity(live, "search: " + str(item.get("query", "")))
    elif kind == "agent_message" and not started:
        live["text"] = str(item.get("text") or "")


SESSION_ID = re.compile(r"\w[\w.:-]{0,199}")
# Grant only fixed invocations. Even nominally read-only Git subcommands accept file-writing options.
GIT_READS = ("git --no-optional-locks status --short", "git log --oneline -n 30",
             "git show --no-ext-diff --no-textconv HEAD", "git diff --no-ext-diff --no-textconv HEAD")


def _options(chat: Chat, who: str) -> dict:
    options = chat.state["agents"].get(who, {})
    for field in ("model", "effort"):
        if options.get(field) and not SAFE_VALUE.fullmatch(options[field]):
            raise ValueError("invalid CLI option")
    session = chat.state["sessions"].get(who)
    if session and not SESSION_ID.fullmatch(session):
        raise ValueError("invalid session id")
    return options


def ask_claude(chat: Chat, prompt: str) -> str:
    me = current_member("claude")
    agent = _options(chat, me)
    workdir = current_workdir()
    tools = ["Read", "Grep", "Glob"]
    if chat.state.get("web"):
        tools.extend(["WebSearch", "WebFetch"])
    if workdir:
        tools.extend(["Edit", "Write", "MultiEdit"])
    allowed = tools + [f"Bash({command})" for command in GIT_READS]
    deny = ["NotebookEdit", "PowerShell"] + ([] if workdir else ["Edit", "Write", "MultiEdit"])
    cmd = [agent_exe("claude"), "-p", "--output-format", "stream-json", "--verbose", "--include-partial-messages",
           "--setting-sources", "user", "--strict-mcp-config", "--permission-mode", "dontAsk",
           "--tools", ",".join(tools + ["Bash"]), "--allowedTools", *allowed, "--disallowedTools", *deny]
    if agent.get("model"):
        cmd += ["--model", agent["model"]]
    if agent.get("effort"):
        cmd += ["--effort", agent["effort"]]
    # A work turn runs in another folder: Claude keeps sessions per folder, so it starts a fresh one there
    # and the seat's discussion session is left untouched.
    if chat.state["sessions"].get(me) and not workdir:
        cmd += ["--resume", chat.state["sessions"][me]]
    done = run(chat, cmd, prompt, me, lambda line: claude_line(live_of(chat, me), line), cwd=workdir)
    result, model, limits = parse_claude_stream(done.stdout)
    if limits:
        QUOTAS["claude"] = limits
    if result is None:
        raise RuntimeError((done.stderr or done.stdout or f"exit code {done.returncode}")[-800:])
    if result.get("is_error"):
        raise RuntimeError(str(result.get("result") or result.get("subtype"))[:800])
    session = str(result.get("session_id") or "")
    if not workdir and SESSION_ID.fullmatch(session):  # it goes back on a command line: keep only a plain id
        chat.state["sessions"][me] = session
    chat.set_usage(me, claude_context(result, model))
    usage = result.get("usage") or {}
    chat.add_spend(me, sum(int(usage.get(k) or 0) for k in ("input_tokens", "cache_creation_input_tokens", "output_tokens")),
                   float(result.get("total_cost_usd") or 0))
    return str(result.get("result") or "")


def ask_codex(chat: Chat, prompt: str) -> str:
    me = current_member("codex")
    handle, name = tempfile.mkstemp(prefix="tablerond-codex-", suffix=".txt")
    os.close(handle)  # Windows: Codex must be able to write it and we must be able to delete it
    out = Path(name)
    try:
        agent = _options(chat, me)
        common = ["--json", "--skip-git-repo-check", "-o", str(out)]
        if agent.get("model"):
            common += ["-m", agent["model"]]
        if agent.get("effort"):
            common += ["-c", f"model_reasoning_effort={agent['effort']}"]
        for image in (chat.extras.get(me) or {}).get("images", [])[:8]:
            common.append(f"--image={image}")  # one value per flag: the option takes several
        workdir = current_workdir()
        thread = None if workdir else chat.state["sessions"].get(me)
        exe = agent_exe("codex")
        top = [exe] + (["--search"] if chat.state.get("web") else [])
        if thread:
            cmd = [*top, "exec", "resume", thread, *common, "-c", 'sandbox_mode="read-only"', "-"]
        else:
            # work mode: the sandbox lets it write in its worktree (the current folder) only, without network
            cmd = [*top, "exec", *common, "-s", "workspace-write" if workdir else "read-only", "-"]
        done = run(chat, cmd, prompt, me, lambda line: codex_line(live_of(chat, me), line), cwd=workdir)
        turn = {}
        for line in done.stdout.splitlines():
            if '"thread.started"' in line:
                thread = str(json.loads(line).get("thread_id") or "")
                if not SESSION_ID.fullmatch(thread):  # used on the command line and in a file search
                    thread = None
                    continue
                if not workdir:
                    chat.state["sessions"][me] = thread
            elif '"turn.completed"' in line:
                turn = (json.loads(line).get("usage") or {})
        text = safeio.read_bytes(out, MAX_CLI_BYTES).decode("utf-8", "replace").strip() if out.exists() else ""
        if not text:
            raise RuntimeError((done.stderr or done.stdout or f"exit code {done.returncode}")[-800:])
        usage = {"model": agent.get("model") or None}
        rollout = codex_rollout(thread) if thread else None
        info = parse_codex_rollout(rollout) if rollout else {}
        usage.update({k: info[k] for k in ("used", "window", "model") if info.get(k)})
        if "used" not in usage and turn:
            usage["used"] = int(turn.get("input_tokens", 0)) + int(turn.get("output_tokens", 0))
        if info.get("limits"):
            QUOTAS["codex"] = info["limits"]
        chat.set_usage(me, usage)
        if turn:
            fresh_in = int(turn.get("input_tokens", 0)) - int(turn.get("cached_input_tokens", 0))
            chat.add_spend(me, max(0, fresh_in) + int(turn.get("output_tokens", 0)))
        return text
    finally:
        out.unlink(missing_ok=True)


ANSI_RE = re.compile(r"\x1b\[[0-9;?]*[A-Za-z]")


def dig(data, path: str):
    for part in path.split("."):
        data = data.get(part) if isinstance(data, dict) else None
    return data


def ask_generic(chat: Chat, prompt: str, who: str) -> str:
    """A CLI added in settings: one prompt in, one answer out; a session only if the CLI can resume one."""
    spec = custom_spec(base_of(who))
    if not spec:
        raise RuntimeError(f"{who}: unknown participant")
    if spec.get("prompt", "stdin") != "stdin":
        raise RuntimeError("private prompts require stdin")
    agent = _options(chat, who)
    cmd = [agent_exe(base_of(who))] + list(spec["argv"][1:])
    if spec.get("model_flag") and agent.get("model"):
        cmd += [spec["model_flag"], agent["model"]]
    if spec.get("effort_flag") and agent.get("effort"):
        cmd += [spec["effort_flag"], agent["effort"]]
    session = chat.state["sessions"].get(who)
    if session and spec.get("resume_args") and spec.get("session_field"):
        cmd += [a.replace("{session}", session) for a in spec["resume_args"]]
    output = str(spec.get("output") or "text")

    def on_line(line: str) -> None:
        live = live_of(chat, who)
        if output == "text":
            live["text"] = (live.get("text", "") + ANSI_RE.sub("", line) + "\n")[-20000:]

    done = run(chat, cmd, prompt, who, on_line)
    text = ANSI_RE.sub("", done.stdout).strip()
    if output.startswith("json:") and text:
        try:
            data = json.loads(text[text.index("{"):])
        except ValueError:
            data = {}
        text = str(dig(data, output[5:]) or "").strip()
        new = dig(data, spec["session_field"]) if spec.get("session_field") else None
        if new is not None and SESSION_ID.fullmatch(str(new)):
            chat.state["sessions"][who] = str(new)
    if not text:
        raise RuntimeError((done.stderr or f"no answer, exit code {done.returncode}")[-800:])
    return text


AGENTS = {"claude": ask_claude, "codex": ask_codex}


def participant(who: str):
    base = base_of(who)
    if CFG.get("demo"):
        return demo_agent(base)
    if providers.PROFILE_ID.fullmatch(base):
        return lambda chat, prompt: ask_api(chat, prompt, who)
    return AGENTS.get(base) or (lambda chat, prompt: ask_generic(chat, prompt, who))


def demo_agent(who: str):
    """Stand-in participant for --demo: tries the page without calling models or spending quota."""
    def answer(chat: Chat, prompt: str) -> str:
        me = current_member(who)
        n = sum(1 for m in chat.state["messages"] if m["who"] == me) + 1
        live = live_of(chat, me)
        api = providers.profile(who)
        steps = (api["model"],) if api else ("Read: README.md", "Grep: TODO", "$ git log --oneline -5")
        for step in steps:
            add_activity(live, step)
            with chat.lock:
                if chat.lock.wait_for(lambda: chat.stopped, timeout=0.6):
                    raise RuntimeError("stopped")
        workdir = current_workdir()
        if workdir:  # work mode: really change a file, so the page can show a diff
            note = workdir / "TABLEROND_DEMO.md"
            safeio.write_bytes(note, f"# Demo change\n\nWritten by {me} in work mode.\n".encode(),
                               root=workdir, replace=False)
            reply = "Changed `TABLEROND_DEMO.md`: added a demo note. Nothing left undone."
        elif "final summary" in prompt or "итог всего чата" in prompt:
            reply = ("## Agreed decisions\n- Keep the page dependency-free\n\n## Disagreements\n- None\n\n"
                     "## Open questions\n- Release date\n\n## Order of work\n1. Write the tests\n2. Update the README\n"
                     "3. Publish a release")
        elif "arbiter" in prompt or "арбитр" in prompt:
            reply = "## Verdict\nBoth positions agree.\n\n## Recommendation\nShip it."
        elif api:
            reply = f"**{chat.name(me)} — demo reply {n}.**"
        else:
            reply = (f"**{me} — demo reply {n}.**\n\n- Read `README.md`, lines 1-20\n- Proposal: keep it simple\n\n"
                     f"DECISION: keep the page dependency-free\n\n| Point | Status |\n| --- | --- |\n| Scope | agreed |\n\n"
                     f"```python\nprint('demo')\n```")
        for i in range(0, len(reply), 40):
            live["text"] = reply[:i]
            time.sleep(0.05)
        chat.set_usage(me, {"model": "demo", "used": 12000 * n, "window": 200000 if who == "claude" else 272000})
        chat.add_spend(me, 1500 * n, 0.01 * n if who == "claude" else 0)
        QUOTAS[who] = {"windows": [{"name": "five_hour", "minutes": 300, "used": 10.0 + n, "resets_at": time.time() + 7200},
                                   {"name": "seven_day", "minutes": 10080, "used": 40.0 + n, "resets_at": time.time() + 400000}],
                       "updated": time.time()}
        return reply
    return answer


def test_agent(who: str, lang: str = "en") -> dict:
    """One short request without project data. Real calls count against daily limits."""
    from .chat import Chat  # here, not at the top: chat imports this module
    if who not in all_agent_ids():
        raise ValueError("unknown participant")
    if CFG.get("demo"):
        return {"ok": True, "reply": "OK (demo)", "seconds": 0}
    if (custom_spec(who) or {}).get("prompt", "stdin") != "stdin":
        raise ValueError("private prompts require stdin")
    api = providers.profile(who)
    test_info = AGENT_INFO.get(who)
    if not api and not reserve_call(who):
        raise ValueError("daily limit reached")
    with tempfile.TemporaryDirectory(prefix="tablerond-test-") as tmp:
        folder = Path(tmp)
        cheap = {"claude": {"model": "haiku", "effort": "low"}, "codex": {"model": "", "effort": "low"}}
        state = {"title": "test", "lang": lang, "members": [who], "agents": {who: cheap.get(who, agent_defaults(who))},
                 "sessions": {}, "messages": [], "seen": {who: 0}}
        chat = Chat(folder, folder, state)
        chat.live[who] = {"text": "", "activity": []}
        started = time.time()
        fn = participant(who)
        SEAT.who = who
        try:
            prompt = "Reply with exactly one word: OK"
            reply = ask_api(chat, prompt, who, test=True) if api else fn(chat, prompt)
        except Exception as error:
            return {"ok": False, "error": str(error)[:500], "seconds": round(time.time() - started, 1)}
        finally:
            SEAT.who = None
    if api:
        return {"ok": bool(reply), "seconds": round(time.time() - started, 1)}
    ok = "ok" in reply.lower()
    spec = custom_spec(who)
    if spec and ok and test_info and test_info is AGENT_INFO.get(who) and test_info.get("stamp"):
        spec["verified"] = True
        spec["verified_stamp"] = test_info["stamp"]
        save_settings()
        with STATE_LOCK:
            AGENT_INFO.setdefault(who, {})["verified"] = True
    return {"ok": ok, "reply": reply[:200], "seconds": round(time.time() - started, 1)}
