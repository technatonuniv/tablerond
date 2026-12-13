# Architecture

One Python file, `tablerond.py` (standard library only), and a static page in `web/` (`index.html`, `app.css`,
`app.js`, `icon.svg`; vanilla JS, no build step, nothing loaded from the internet).

```
Browser ──HTTP 127.0.0.1──► serve ──► Room ──► Chat (turn thread) ──► claude -p / codex exec / other CLI
                              │         │          │                     (one or several at once)
                              │         │          └─► <project>/.tablerond/<chat>/chat.json, transcript.md,
                              │         │              summary.md, attachments/
                              │         └─► data/settings.json (projects, defaults, other CLIs, limits)
                              └─► AGENT_INFO / QUOTAS (discovery, sign-in, limits) · data/usage.json (calls today)
```

## Storage

- **Settings** — `data/settings.json` next to `tablerond.py` (portable), or `$TABLEROND_HOME`, or `--data`.
  Keys: `port`, `max_run`, `turn_timeout_minutes`, `chat_dir`, `first`, `mode`, `members`, `web`, `brief`,
  `projects` (paths), `claude`/`codex` (`exe`, `model`, `effort`), `custom_agents` (other CLIs),
  `custom_defaults` (their model/effort), `daily_limits` (`{agent: calls}`). Written atomically.
- **Usage** — `data/usage.json`: calls per participant for today only.
- **Chats** — inside each project: `<project>/<chat_dir>/<YYYYMMDD-HHMMSS[-n]>/`.
  - `chat.json` — the full state, written atomically after every change:

    | Field | Meaning |
    | --- | --- |
    | `format` | `2`. |
    | `id`, `title`, `created`, `updated` | Folder name, first line of the topic, epoch seconds. |
    | `lang` | Discussion language: `en` or `ru` (rules, system messages). |
    | `members` | Participant ids in speaking order. |
    | `mode`, `phase` | `discuss`, `blind` or `ask`; a blind chat is in phase `blind` until its first round ends. |
    | `first`, `next` | Who started, who speaks next in a discussion. |
    | `max_run` | Replies in a row before auto-pause. |
    | `web`, `brief` | Web search allowed; brief replies asked for. |
    | `agents` | `{id: {model, effort}}`; empty value = the CLI default. |
    | `sessions` | Claude `session_id`, Codex `thread_id` — the chat continues them. |
    | `seen` | How many messages each participant has already seen. |
    | `usage` | Last context use per participant: `{model, used, window, cost}`. |
    | `queue` | Turns asked for by the user: `{who, kind}` with kind `turn` or `redo`. |
    | `pins` | Pinned message ids. |
    | `messages` | `{id, who, text, t}`; `who` is `owner`, `system` or a participant id. Optional: `key`/`args` (system messages, shown in the page's language), `kind` (`summary`, `blind`, `answer`), `attachments` (`{name, kind, file, size, url?}`), `addressed` (ids from `@name`), `superseded` (replaced by **Answer again**). |

  - `transcript.md` — the same feed for reading; `summary.md` — the latest summary; `attachments/` — files.

## Chat — one discussion

In memory: `paused`, `stopped`, `busy` (who is answering — a list), `live` (`{who: {text, activity, t, kind}}`
while answering), `run` (replies in a row without the user), `passes`, `procs` (running CLIs by participant),
`summary_by`. Status for the page: `busy`, `running`, `paused`, or `idle` (stopped or not loaded).

Turn loop (`Chat.loop`, one thread per running chat; `has_work` and `plan` run under the chat lock):

1. Work exists when a summary is asked for or the queue is not empty — even while paused; otherwise when not
   paused: in *ask* mode only after a user message (`ask_round`); in the other modes until `run` reaches
   `max_run` (then `auto_pause` and pause).
2. `plan` picks the turns: a summary; else the first queued turn; else in *ask* mode or the blind phase every
   member at once (kind `independent`); else `next`. Participants over their daily limit are skipped with a
   `limit` message.
3. A turn's prompt: the rules (`RULES[lang]`) on a participant's first turn — every turn for a CLI without
   sessions — then the messages it has not seen (Claude, Codex) or the whole chat cut to the last 60,000
   characters (other CLIs). Independent turns never include other participants' answers. Notes are appended
   for the blind round, brief replies, web search, a redo and a summary. Text attachments are inlined; images
   are given as file paths (Claude reads them; Codex also gets `--image`).
4. Turns run in parallel (`ThreadPoolExecutor`); `apply` adds the replies, moves `seen`, passes the turn, then:
   a failure or `QUESTION FOR USER` / `ВОПРОС ВЛАДЕЛЬЦУ` pauses; all `PASS` / `ПАС` → `no_progress` and pause;
   every member's latest reply ending in `AGREED` / `СОГЛАСОВАНО` → `agreed`, a summary turn, then pause.
5. `stop` kills every running CLI's process tree at once (`taskkill /T /F` on Windows, process group `SIGKILL`
   elsewhere) and adds `stopped`. Unfinished replies never reach the transcript.

A user message (`owner_says`) is added at any moment and resets `run`. With `@name` it queues only those
participants and keeps the chat paused afterwards; otherwise it lifts the pause.

## Room — projects and chats

Keeps running chats in `Room.chats` (`"<project id>/<chat id>"`; the project id is a hash of its path). Saved
chats are read from disk on demand (`peek`, cached by file time). `active(key)` returns a running chat or loads
a saved/stopped one, starts its thread paused and adds `resumed`. `search` scans the `chat.json` files of every
project for messages containing all the words. `rev` grows on every change; the page reloads the tree only then.

## Participants

Every participant runs as a child process in the project folder (`run`): the prompt goes through stdin, stdout
is read line by line and fed to a parser that updates `live`, a timer kills the tree after
`turn_timeout_minutes`.

**Claude** (`ask_claude`): `claude -p --output-format stream-json --verbose --include-partial-messages
--permission-mode dontAsk --allowedTools "Read Grep Glob Bash(git log:*) Bash(git show:*) Bash(git diff:*)
Bash(git status:*)[ WebSearch WebFetch]" --disallowedTools "Edit Write NotebookEdit" [--model M] [--effort E]
[--resume <session_id>]`. Live: `stream_event` text deltas, `tool_use` blocks as activity, `rate_limit_event`.
After the reply: `system/init` → the model; `result` → the answer, `session_id`, context use and window.

**Codex** (`ask_codex`): `codex [--search] exec --json --skip-git-repo-check -o <file> [-m M]
[-c model_reasoning_effort=E] [--image=<file>…] -s read-only -`; later turns `codex [--search] exec resume
<thread_id> … -c sandbox_mode="read-only" -`. Live: `item.started`/`item.completed` events (commands,
reasoning, web searches, the message). The answer is the `-o` file; context, model and limits come from the
session file `$CODEX_HOME/sessions/YYYY/MM/DD/rollout-*-<thread_id>.jsonl`.

**Other CLIs** (`ask_generic`), defined in `custom_agents`: `{id, name, argv, prompt: stdin|arg,
output: text|json:<field.path>, model_flag?, effort_flag?, verified}`. No session: the whole chat is sent each
time. Plain-text output is shown live. Tablerond cannot restrict what such a CLI does; the page says so.
`test_agent` makes one short call in an empty temporary folder and marks a custom CLI `verified`.

`AGENTS = {"claude": ask_claude, "codex": ask_codex}` is the extension point: tests and `--demo` replace it;
ids not in it go to `ask_generic`.

## Attachments

`save_attachments` stores them in `<chat>/attachments/`: text up to 300 KB; PNG, JPEG, GIF or WebP up to 5 MB
(checked by magic bytes); web pages fetched with `urllib` — http/https only, every address (also after each
redirect) must be public (`ipaddress.is_global`), 20 s timeout, 3 MB read, HTML reduced to text.

## Discovery and sign-in

`detect_all` runs in the background at start, on **Rescan** and when other CLIs change. For Claude and Codex:
every copy in `PATH` plus the usual install folders is run with `--version` in parallel; the newest version
wins; a fixed `exe` in settings skips the search. Claude's effort levels come from `claude --help`; Codex's
models and efforts from `$CODEX_HOME/models_cache.json`, its defaults from `config.toml`. Other CLIs: the first
word of the command is looked up on `PATH`.

Sign-in: `claude auth status --json`, `codex login status`. **Sign in** runs `claude auth login` / `codex login`
with piped output: the first `https://` link is shown on the page, a code can be sent to its stdin, it is killed
after 15 minutes; when it ends the status is checked again.

## HTTP

Listens on `127.0.0.1` only. Every request must carry `Host: 127.0.0.1:<port>` or `localhost:<port>` (defeats DNS
rebinding); POST with a foreign `Origin` → 403; bodies over 48 MB are refused. The page has a strict
Content-Security-Policy (`'self'` only; images also `data:`).

| Request | Answer / action |
| --- | --- |
| `GET /`, `/app.js`, `/app.css`, `/icon.svg` | The page. |
| `GET /api/meta` | Version, language, platform, participants (`order`, info, limits, calls today), defaults, Gemini preset. |
| `GET /api/tree` | `{rev, projects: [{id, path, name, exists, chats: [{key, title, updated, count, mode, status, busy}]}]}`. |
| `GET /api/poll?chat=<key>&since=N` | `{rev, agents_rev, quotas, auth, logins, scanning, chat?}`; `chat` = state, `live`, `messages[N:]`. |
| `GET /api/search?q=…[&project=id]` | `{hits: [{key, title, project, id, who, t, snippet}]}`. |
| `GET /api/export?chat=<key>&fmt=md\|json\|summary` | The file as a download. |
| `GET /api/file?chat=<key>&f=attachments/…` | An attachment of the chat. |
| `POST /api/projects/add {path}`, `/remove {id}` | The project list (removing keeps files). |
| `POST /api/pick-folder {title}` | Native folder dialog (tkinter in a child process) → `{path}`. |
| `POST /api/chats/new {project, topic, lang, mode, members, first, max_run, web, brief, agents, attachments}` | → `{chat: key}`. |
| `POST /api/chat/say {chat, text, attachments}` | User message; continues a stopped chat. |
| `POST /api/chat/pause`, `/resume`, `/stop {chat}` | Controls. |
| `POST /api/chat/ask {chat, agent}`, `/redo {chat, id}`, `/summary {chat, agent?}`, `/pin {chat, id}` | Queue a turn, answer again, summary, pin/unpin. |
| `POST /api/chat/settings {chat, agents?, max_run?, mode?, web?, brief?}` | Chat settings, from the next reply. |
| `POST /api/defaults {agents?, first?, max_run?, mode?, members?, web?, brief?}` | Defaults for new chats. |
| `POST /api/agents/custom {name, command, prompt, output, model_flag}` or `{op: "remove", id}` | Other CLIs. |
| `POST /api/agents/test {agent}`, `/api/agents/limit {agent, limit}` | One short test call; daily limit. |
| `POST /api/rescan`; `/api/auth/login`, `/input`, `/cancel`, `/check {agent}` | Discovery and sign-in. |

Model and effort values must match `^[A-Za-z0-9][\w.\-\[\]:/@]{0,79}$`; flags of other CLIs must look like `-m`
or `--model`, so nothing else can be smuggled into a command line.

The page polls `/api/poll` every 1.2 s (0.7 s while someone is answering, 5 s in a background tab), appends new
messages, re-renders the participants panel only when its data change and never while one of its fields has
focus. Drafts and small preferences live in `localStorage`.

## Tests

`python -m unittest discover -s tests -v` — stand-in participants, no model calls: turn order, auto-pause, rules
on the first turn only, language, the user question mark, immediate stop, continuing a stopped and a saved
chat, safe settings, project tree, the three modes, `@name`, answer again, consensus summary, pass, summary on
request, daily limit, attachments (and refused local/`file:` URLs), a custom CLI end to end, search, pins,
HTML to text, HTTP flow with export and search, Host/Origin checks, bad input, CLI discovery, parsing of
Claude's stream and Codex's session file.
