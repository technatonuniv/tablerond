# Architecture

One Python file, `cc_chat.py` (standard library only), and a static page in `web/` (`index.html`, `app.css`,
`app.js`, `icon.svg`; vanilla JS, no build step, nothing loaded from the internet).

```
Browser ──HTTP 127.0.0.1──► serve ──► Room ──► Chat (turn thread) ──► claude -p / codex exec (read-only)
                              │         │          │
                              │         │          └─► <project>/.cc-chat/<chat>/chat.json + transcript.md
                              │         └─► data/settings.json (projects, defaults)
                              └─► AGENT_INFO / QUOTAS (CLI discovery, sign-in, limits)
```

## Storage

- **Settings** — `data/settings.json` next to `cc_chat.py` (portable), or `$CC_CHAT_HOME`, or `--data`.
  Keys: `port`, `max_run`, `turn_timeout_minutes`, `chat_dir`, `first`, `projects` (list of paths),
  `claude`/`codex` (`exe`, `model`, `effort` — defaults for new chats). Written atomically.
- **Chats** — inside each project: `<project>/<chat_dir>/<YYYYMMDD-HHMMSS[-n]>/`.
  - `chat.json` — the full state, written atomically after every message:

    | Field | Meaning |
    | --- | --- |
    | `format` | `1`. |
    | `id`, `title`, `created`, `updated` | Folder name, first line of the topic, epoch seconds. |
    | `lang` | Discussion language: `en` or `ru` (rules, names, system messages). |
    | `first`, `next` | Who started, who speaks next. |
    | `max_run` | Replies in a row before auto-pause. |
    | `agents` | `{claude: {model, effort}, codex: {...}}`; empty value = the CLI default. |
    | `sessions` | Claude `session_id`, Codex `thread_id` — the chat continues them. |
    | `seen` | How many messages each participant has already seen. |
    | `usage` | Last context use per participant: `{model, used, window, cost}`. |
    | `messages` | `{id, who, text, t}`; `who` is `owner`, `claude`, `codex` or `system`; system messages also carry `key` and `args` so the page can show them in its own language. |

  - `transcript.md` — the same feed for reading.

## Chat — one discussion

In memory: `paused`, `stopped`, `busy` (who is answering), `run` (replies in a row without the user), `proc`
(the running CLI). Status for the page: `busy`, `running`, `paused`, or `idle` (stopped or not loaded).

Turn loop (`Chat.loop`, one thread per running chat):

1. Wait while paused or `run >= max_run`; on reaching `max_run` add the `auto_pause` system message and pause.
2. Take `next`; build the prompt: the rules (`RULES[lang]`) on the participant's first turn, then every message
   from others after its previous turn (`seen`).
3. Call `AGENTS[who](chat, prompt)`. Success: add the reply, move `seen`, pass the turn, `run += 1`; a reply with
   `QUESTION FOR USER` / `ВОПРОС ВЛАДЕЛЬЦУ` pauses. Failure: `failed` system message, pause, re-check sign-in.
4. `stop` kills the CLI's process tree at once (`taskkill /T /F` on Windows, process group `SIGKILL` elsewhere)
   and adds `stopped`. The unfinished reply never reaches the transcript.

A user message (`owner_says`) is added at any moment, lifts the pause and resets `run`.

## Room — projects and chats

Keeps running chats in `Room.chats` (`"<project id>/<chat id>"`; the project id is a hash of its path). Saved
chats are read from disk on demand (`peek`, cached by file time). `active(key)` returns a running chat or loads
a saved/stopped one, starts its thread paused and adds `resumed`: this is how a chat continues, also after a
restart. `rev` grows on every change; the page reloads the tree only when it changes.

## Participants

Both run as child processes in the project folder; the prompt goes through stdin.

**Claude** (`ask_claude`): `claude -p --output-format stream-json --verbose --permission-mode dontAsk
--allowedTools "Read Grep Glob Bash(git log:*) Bash(git show:*) Bash(git diff:*) Bash(git status:*)"
--disallowedTools "Edit Write NotebookEdit" [--model M] [--effort E] [--resume <session_id>]`.
From the stream: `system/init` → the actual model; `rate_limit_event` → 5-hour and weekly utilisation;
`result` → the answer, `session_id`, context use (last iteration's input + cache + output tokens) and
`modelUsage[model].contextWindow`.

**Codex** (`ask_codex`): `codex exec --json --skip-git-repo-check -o <file> [-m M] [-c model_reasoning_effort=E]
-s read-only -`; later turns `codex exec resume <thread_id> … -c sandbox_mode="read-only" -`. The answer is the
`-o` file; `thread_id` comes from `thread.started`. Context, model and limits are read from the session file
`$CODEX_HOME/sessions/YYYY/MM/DD/rollout-*-<thread_id>.jsonl` (last `token_count` and `turn_context` events).
Before the first reply the limits come from the newest session file.

`AGENTS = {"claude": ask_claude, "codex": ask_codex}` is the extension point: tests and `--demo` replace it.

## Discovery and sign-in

`detect_all` runs in the background at start and on **Rescan**. For each CLI: every copy in `PATH` plus the usual
install folders (`~/.local/bin`, npm, `%LOCALAPPDATA%\Programs\…`, Homebrew…) is run with `--version` in
parallel; the newest version wins (`pick_latest`); a fixed `exe` in settings skips the search.
Claude's effort levels are parsed from `claude --help`, its models are the aliases `opus`, `sonnet`, `haiku`
(any id can be typed). Codex's models and per-model efforts come from `$CODEX_HOME/models_cache.json`, its
defaults from `config.toml`.

Sign-in: `claude auth status --json`, `codex login status`. **Sign in** runs `claude auth login` / `codex login`
with piped output: the first `https://` link is shown on the page, a code can be sent to its stdin, it is killed
after 15 minutes; when it ends the status is checked again.

## HTTP

Listens on `127.0.0.1` only. Every request must carry `Host: 127.0.0.1:<port>` or `localhost:<port>` (defeats DNS
rebinding); POST with a foreign `Origin` → 403. The page has a strict Content-Security-Policy (`'self'` only).

| Request | Answer / action |
| --- | --- |
| `GET /`, `/app.js`, `/app.css`, `/icon.svg` | The page. |
| `GET /api/meta` | Version, system language, platform, CLI info (path, version, models, efforts, defaults), defaults. |
| `GET /api/tree` | `{rev, projects: [{id, path, name, exists, chats: [{key, title, updated, count, status, busy}]}]}`. |
| `GET /api/poll?chat=<key>&since=N` | `{rev, quotas, auth, logins, scanning, chat?}`; `chat` = state + `messages[N:]`. |
| `POST /api/projects/add {path}`, `/remove {id}` | The project list (removing keeps files). |
| `POST /api/pick-folder {title}` | Native folder dialog (tkinter in a child process) → `{path}`. |
| `POST /api/chats/new {project, topic, lang, first, max_run, agents}` | → `{chat: key}`. |
| `POST /api/chat/say {chat, text}` | User message; continues a stopped chat. |
| `POST /api/chat/pause`, `/resume`, `/stop {chat}` | Controls. |
| `POST /api/chat/settings {chat, agents?, max_run?}` | Model/effort/auto-pause of a chat. |
| `POST /api/defaults {agents?, first?, max_run?}` | Defaults for new chats. |
| `POST /api/rescan`; `/api/auth/login`, `/input`, `/cancel`, `/check {agent}` | Discovery and sign-in. |

Model and effort values must match `^[A-Za-z0-9][\w.\-\[\]:/@]{0,79}$`, so nothing can be passed as an extra CLI flag.

The page polls `/api/poll` every 1.2 s (5 s in a background tab), appends new messages, re-renders the
participants panel only when its data change and never while a field in it has focus.

## Tests

`python -m unittest discover -s tests -v` — stand-in participants, no model calls: turn order, auto-pause, rules
on the first turn only, discussion language, the user question mark, immediate stop with the process killed,
continuing a stopped and a saved chat with its sessions, safe settings, project tree, HTTP flow, Host/Origin
checks, bad input, CLI discovery (newest version, PATH search), parsing of Claude's stream and Codex's session file.
