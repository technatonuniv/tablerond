# Architecture

A Python package, `tablerond/` (standard library only), started by `run.py`, and a static page in `web/`
(vanilla JS, no build step, nothing loaded from the internet).

```
Browser ──HTTP 127.0.0.1──► server ──► Room ──► Chat (turn thread) ──► runners: claude -p / codex exec / other CLI
                              │          │          │                   (one or several at once, via procs.run)
                              │          │          └─► <project>/.tablerond/<chat>/chat.json, transcript.md,
                              │          │              summary.md, verdict.md, attachments/
                              │          └─► data/settings.json (projects, defaults, other CLIs, limits)
                              └─► clis (discovery, sign-in) · usage (context, plan limits, data/usage.json)
```

## Modules

Imports go one way, from the bottom of this table up; `chat` and `runners` meet through a type-only import.

| Module | What it holds |
| --- | --- |
| `config` | Version, paths, `DEFAULTS`, `CFG` (the live settings), portable settings file, atomic `write_json`. |
| `i18n` | Texts the server writes (`TEXT`), rules for participants (`RULES`), prompt notes (`EXTRA`), `ROLES`, marks (`AGREED`, `PASS`, `DECISION`, the user-question mark). |
| `registry` | Who can take part: built-ins and CLIs from settings (`custom_agents`), names, defaults, seats (`claude~2`). |
| `procs` | `run` (a CLI as a child process, live output, timeout, stop) and `kill_tree`; `SEAT`, the seat a call is made for. |
| `usage` | Context and plan limits (Claude stream, Codex session files), daily call counts. |
| `clis` | Finding the CLIs, their models and efforts, sign-in state and sign-in. |
| `repo` | Read-only Git and file access: changes to discuss, commits since a chat ran, project files. |
| `attachments` | Text, image, project-file and web-page attachments, with size and address checks. |
| `runners` | `ask_claude`, `ask_codex`, `ask_generic`, `demo_agent`, `test_agent`; `AGENTS` is the extension point. |
| `chat` | `Chat`: state, turn loop, prompts, owner controls, budget, context reset. |
| `work` | Optional work mode: worktree on a new branch, diff, keep / apply / drop. |
| `outputs` | Tasks from a summary (`PLAN.md`, GitHub issues), HTML export. |
| `room` | `Room`: projects, saved and running chats, search, fork, rename, delete. |
| `server` | HTTP: the page, `routes()` (tables of GET and POST handlers), security checks. |
| `access` | The run key: generated, stored for the launcher, checked on every request. |
| `__main__` | Command line. |

The page: `web/i18n.js` (texts), `web/app.js` (core views, polling), `web/features.js` (dialogs and the tools
added in 0.5), `web/app.css`. Classic deferred scripts sharing one global scope; `app.js` boots on
`DOMContentLoaded`, after all of them have run.

## Storage

- **Settings** — `data/settings.json` next to `run.py` (portable), or `$TABLEROND_HOME`, or `--data`.
  Keys: `port`, `max_run`, `turn_timeout_minutes`, `context_reset` (share of the context window, default 0.8), `work_mode` (default false), `chat_dir`, `first`, `mode`, `members`, `web`, `brief`,
  `projects` (paths), `claude`/`codex` (`exe`, `model`, `effort`), `custom_agents` (other CLIs),
  `custom_defaults` (their model/effort), `daily_limits` (`{agent: calls}`). Written atomically.
- **Usage** — `data/usage.json`: calls per participant for today only.
- **Chats** — inside each project: `<project>/<chat_dir>/<YYYYMMDD-HHMMSS[-n]>/`.
  - `chat.json` — the full state, written atomically after every change:

    | Field | Meaning |
    | --- | --- |
    | `format` | `3` (0.5); older files load with defaults for the new fields. |
| `work` | Work mode state, see *Work mode*. |
    | `id`, `title`, `created`, `updated` | Folder name, first line of the topic, epoch seconds. |
    | `lang` | Discussion language: `en` or `ru` (rules, system messages). |
    | `members` | Seat ids in speaking order: a CLI id, or `<id>~2`…`~9` for another seat of the same CLI. |
| `roles` | `{seat: preset id or own text}`; presets: `critic`, `architect`, `tester`, `pragmatist`, `security`. |
    | `mode`, `phase` | `discuss`, `blind` or `ask`; a blind chat is in phase `blind` until its first round ends. |
    | `first`, `next` | Who started, who speaks next in a discussion. |
    | `max_run` | Replies in a row before auto-pause. |
    | `web`, `brief` | Web search allowed; brief replies asked for. |
    | `agents` | `{id: {model, effort}}`; empty value = the CLI default. |
    | `sessions` | Per seat: Claude `session_id`, Codex `thread_id`, or the session of another CLI — the chat continues them. |
    | `seen` | How many messages each participant has already seen. |
    | `usage` | Last context use per participant: `{model, used, window, cost}`. |
    | `queue` | Turns asked for by the user: `{who, kind}` with kind `turn` or `redo`. |
    | `pins` | Pinned message ids. |
| `budget`, `spent` | `{tokens, usd}` (0 = no limit); spent so far, also `by` seat. |
| `reset` | Seats whose next turn starts a fresh session (context nearly full). |
| `git_head` | Project commit when the chat last ran: commits since then are announced. |
| `forked_from` | `{chat, id}` for a fork. |
    | `messages` | `{id, who, text, t}`; `who` is `owner`, `system` or a participant id. Optional: `key`/`args` (system messages, shown in the page's language), `kind` (`summary`, `verdict`, `blind`, `answer`), `attachments` (`{name, kind, file, size, url?, path?}`), `addressed` (ids from `@name`), `superseded` (replaced by **Answer again**). |

  - `transcript.md` — the same feed for reading; `summary.md`, `verdict.md` — the latest ones; `attachments/`.
  - Deleted chats move to `<chat_dir>/.trash/`; folders starting with a dot are never listed.

## Chat — one discussion

In memory: `paused`, `stopped`, `busy` (who is answering — a list), `live` (`{who: {text, activity, t, kind}}`
while answering), `run` (replies in a row without the user), `passes`, `procs` (running CLIs by participant),
`summary_by`, `verdict_by`. Status for the page: `busy`, `running`, `paused`, or `idle` (stopped or not loaded).

Turn loop (`Chat.loop`, one thread per running chat; `has_work` and `plan` run under the chat lock):

1. Work exists when a verdict or a summary is asked for or the queue is not empty — even while paused;
   otherwise when not paused and the budget is not spent (else `budget` and pause): in *ask* mode only after a
   user message (`ask_round`); in the other modes until `run` reaches `max_run` (then `auto_pause` and pause).
2. `plan` picks the turns: a verdict; a summary; else the first queued turn; else in *ask* mode or the blind phase every
   member at once (kind `independent`); else `next`. Participants over their daily limit are skipped with a
   `limit` message.
3. A turn's prompt: the rules (`RULES[lang]`) and the seat's role on its first turn — every turn for a CLI
   without sessions — then the messages it has not seen, or the whole chat cut to the last 60,000 characters
   when the turn is stateless: a CLI without sessions, an arbiter from outside, or a seat whose context reached
   `context_reset` (its session is dropped and it is told why). Independent turns never include other participants' answers. Notes are appended
   for the blind round, brief replies, web search, a context reset, a redo, a summary and a verdict. Text attachments are inlined; images
   are given as file paths (Claude reads them; Codex also gets `--image`).
4. Turns run in parallel (`ThreadPoolExecutor`); `apply` adds the replies, moves `seen`, passes the turn, then:
   a failure or `QUESTION FOR USER` / `ВОПРОС ВЛАДЕЛЬЦУ` pauses; all `PASS` / `ПАС` → `no_progress` and pause;
   every member's latest reply ending in `AGREED` / `СОГЛАСОВАНО` → `agreed`, a summary turn, then pause; a
   verdict pauses. Each runner records usage (`set_usage`) and spend (`add_spend`); a seat over `context_reset`
   gets a `context_reset` message and joins `reset`.
5. `stop` kills every running CLI's process tree at once (`taskkill /T /F` on Windows, process group `SIGKILL`
   elsewhere) and adds `stopped`. Unfinished replies never reach the transcript.

A user message (`owner_says`) is added at any moment and resets `run`. With `@name` it queues only those
participants and keeps the chat paused afterwards; otherwise it lifts the pause. Before it, `note_changes`
compares the project's `HEAD` with `git_head` and adds `changes_since` (commits and changed files) if they differ.

## Room — projects and chats

Keeps running chats in `Room.chats` (`"<project id>/<chat id>"`; the project id is a hash of its path). Saved
chats are read from disk on demand (`peek`, cached by file time). `active(key)` returns a running chat or loads
a saved/stopped one, starts its thread paused and adds `resumed`. `fork(key, id)` copies messages up to `id` and
their attachments into a new chat without sessions, spend or queue; `rename`; `delete` stops the chat and moves its
folder to `.trash`. `search` scans the `chat.json` files of every
project for messages containing all the words. `rev` grows on every change; the page reloads the tree only then.

## Participants

Every participant runs as a child process in the project folder (`run`). On Windows a `.cmd`/`.bat` executable
goes through `cmd.exe`, so `procs.check_args` refuses arguments it could split into other commands
(`% ! ^ & | < > "` and line breaks; a plain `key="value"` is allowed). Session ids from CLI output must match
`^[\w.:-]{1,200}$` before they are stored. the prompt goes through stdin, stdout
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
output: text|json:<field.path>, model_flag?, effort_flag?, resume_args?, session_field?, verified}`. With
`resume_args` (flags and `{session}`) and `session_field` (a field of the JSON answer, value checked against
`^[\w.:-]{1,200}$`) the CLI continues its session like Claude and Codex; otherwise the whole chat is sent each
time. Plain-text output is shown live. Tablerond cannot restrict what such a CLI does; the page says so.
`test_agent` makes one short call in an empty temporary folder and marks a custom CLI `verified`.

`AGENTS = {"claude": ask_claude, "codex": ask_codex}` is the extension point: tests and `--demo` replace it;
ids not in it go to `ask_generic`. Runners keep the plain `(chat, prompt)` signature; the seat they answer for
(`claude~2`) is `procs.current_member()`, set by `Chat.call` in the calling thread. Sessions, settings, usage,
live output and processes are keyed by seat; discovery, sign-in, quotas and daily limits by CLI.

Spend: Claude — `input + cache_creation + output` tokens and `total_cost_usd` of the `result` event; Codex —
fresh input (`input − cached`) plus output tokens of `turn.completed`, no price.

## Attachments

`save_attachments` stores them in `<chat>/attachments/`: text up to 300 KB; project files (`{kind: "file",
path}`) — inside the project, not in the chat folder, up to 300 KB, no NUL bytes; PNG, JPEG, GIF or WebP up to 5 MB
(checked by magic bytes); web pages fetched with `urllib` — http/https only, no proxies, and the connection
itself is made by `_public_socket`, which resolves the name once, refuses unless every address is public
(`ipaddress.is_global`) and connects only to those addresses (no DNS rebinding between check and connect), also
after each redirect; 20 s timeout, 3 MB read, HTML reduced to text.

## Git

`repo.git` runs read-only commands (`git -C <project> …`, no shell). **Discuss changes**: `git_changes(base,
head)` — no base: uncommitted changes against `HEAD`; a base: `base..HEAD` plus the working tree; both:
`base...head` — commits, `--stat` and the diff, cut at 290 KB, without the chat folder; it becomes the
attachment `changes.diff` of the new chat. Revisions must match `^(?!-)[\w./@^~{}+-]{1,100}$`, so they cannot be
read as options. `project_files` lists `git ls-files -co --exclude-standard` (or walks the folder without
dot-folders and build output).

## Work mode

Off unless `work_mode` is true in the settings (a switch on the page, with a confirmation). **Implement** →
`Chat.start_work(seat, note)`: only a Claude or Codex seat of the chat, one change set at a time. `work.create`
adds a worktree on a new branch `tablerond/<chat>[-n]` from the project's `HEAD`, in `data/worktrees/` (outside the
project, so it never shows in its `git status`). The next turn (kind `work`) is stateless — the whole chat, the
`work` note and the user's instructions — and runs with `procs.current_workdir()` set:

- Claude: `--allowedTools` gains `Edit Write MultiEdit`, still `--permission-mode dontAsk` and no Bash beyond git
  reads; `cwd` is the worktree; no `--resume` (Claude keeps sessions per folder) and the session is not stored.
- Codex: `-s workspace-write` (writes in `cwd` only, no network), `cwd` is the worktree, a fresh thread not stored.

After the turn `work.diff` stages everything in the worktree (`git add -A`) and diffs against the base; the diff
becomes `work.diff` on the reply (kind `work`), `state.work` turns `ready` and the chat pauses. No change →
`empty`, the branch is removed. A stop or a restart in the middle also leaves `ready`. `resolve_work`:

- `keep` — commit on the branch (the user's Git identity, or a neutral one if none is set), remove the worktree;
- `apply` — `git apply` the binary diff to the working folder (atomic), remove worktree and branch;
- `drop` — remove worktree and branch. Deleting a chat drops its changes; a fork does not take them.

`state.work`: `{branch, path, base, by, note, status: running|ready|empty|kept|applied|dropped, stat, t}`.

## Tasks

`outputs.parse_tasks` takes the list items of the summary's *Order of work* section (all list items when there is
none). `save_plan` writes `PLAN.md` to the project root as a checklist and never overwrites without the flag;
`create_issues` runs `gh issue create` in the project once per task (at most 20), only after the user confirms on
the page.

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
rebinding); POST with a foreign `Origin` → 403; bodies over 48 MB are refused.

**Run key** (`access.py`): `__main__` makes a random key per run and stores it, with a forwarding page
`open-<port>.html`, in the data folder (mode 0600 on POSIX). `--open` opens that file, which redirects to
`/?k=<key>` — so the key is never on a process command line; the server answers `303 → /` with the cookie
`tablerond_<port>` (HttpOnly, SameSite=Strict, 30 days). Every other request needs that cookie (compared in
constant time), except `/icon.svg` and `/api/hello` (`{"app": "tablerond"}`, used by a second launcher to find a
running server, which then opens the same forwarding file). Without it: `/` gets a short lock page, everything
else `403 {"error": "locked"}`; the page then says it was restarted. The files are removed on a normal exit. The page has a strict
Content-Security-Policy (`'self'` only; images also `data:`).

| Request | Answer / action |
| --- | --- |
| `GET /?k=<key>` | Sets the run cookie, `303 → /`. |
| `GET /api/hello` | `{"app": "tablerond"}`, no key needed. |
| `GET /`, `/i18n.js`, `/app.js`, `/features.js`, `/app.css`, `/icon.svg` | The page. |
| `GET /api/meta` | Version, language, platform, participants (`order`, info, limits, calls today), defaults, Gemini preset. |
| `GET /api/tree` | `{rev, projects: [{id, path, name, exists, chats: [{key, title, updated, count, mode, usd, tokens, forked, status, busy}]}]}`. |
| `GET /api/poll?chat=<key>&since=N` | `{rev, agents_rev, quotas, auth, logins, scanning, chat?}`; `chat` = state, `live`, `messages[N:]`. |
| `GET /api/search?q=…[&project=id]` | `{hits: [{key, title, project, id, who, t, snippet}]}`. |
| `GET /api/export?chat=<key>&fmt=md\|json\|html\|summary\|verdict` | The file as a download (`html`: one self-contained page). |
| `GET /api/git?project=id` | `{repo, current, branches, commits, dirty}`. |
| `GET /api/files?project=id&q=…` | `{files}`: up to 200 paths. |
| `GET /api/tasks?chat=<key>` | `{tasks, plan_exists, gh}` from the latest summary. |
| `GET /api/file?chat=<key>&f=attachments/…` | An attachment of the chat. |
| `POST /api/projects/add {path}`, `/remove {id}` | The project list (removing keeps files). |
| `POST /api/pick-folder {title}` | Native folder dialog (tkinter in a child process) → `{path}`. |
| `POST /api/chats/new {project, topic, lang, mode, members, first, max_run, web, brief, agents, attachments, roles?, budget?, changes?: {base, head}}` | → `{chat: key}`. |
| `POST /api/chat/say {chat, text, attachments}` | User message; continues a stopped chat. |
| `POST /api/chat/pause`, `/resume`, `/stop {chat}` | Controls. |
| `POST /api/chat/ask {chat, agent}`, `/redo {chat, id}`, `/summary {chat, agent?}`, `/verdict {chat, agent}`, `/pin {chat, id}` | Queue a turn, answer again, summary, arbiter verdict, pin/unpin. |
| `POST /api/chat/fork {chat, id}`, `/rename {chat, title}`, `/delete {chat}` | Fork → `{chat}`; rename; move to `.trash`. |
| `POST /api/chat/work {chat, agent, note?}`, `/work/resolve {chat, action: keep\|apply\|drop}` | Work mode. |
| `POST /api/chat/plan {chat, tasks, overwrite?}`, `/issues {chat, tasks}` | `PLAN.md` → `{path}`; GitHub issues → `{issues}`. |
| `POST /api/chat/settings {chat, agents?, max_run?, mode?, web?, brief?, budget?, roles?}` | Chat settings, from the next reply. |
| `POST /api/defaults {agents?, first?, max_run?, mode?, members?, web?, brief?}` | Defaults for new chats. |
| `POST /api/agents/custom {name, command, prompt, output, model_flag, resume?, session_field?}` or `{op: "remove", id}` | Other CLIs. |
| `POST /api/agents/test {agent}`, `/api/agents/limit {agent, limit}` | One short test call; daily limit. |
| `POST /api/rescan`; `/api/auth/login`, `/input`, `/cancel`, `/check {agent}` | Discovery and sign-in. |

Model and effort values must match `^[A-Za-z0-9][\w.\-\[\]:/@]{0,79}$`; flags of other CLIs must look like `-m`
or `--model`, so nothing else can be smuggled into a command line.

The page polls `/api/poll` every 1.2 s (0.7 s while someone is answering, 5 s in a background tab), appends new
messages, re-renders the participants panel only when its data change and never while one of its fields has
focus. Drafts and small preferences live in `localStorage`. Notifications: on every tree refresh a chat that went
from running to paused or stopped is announced while the tab is hidden (Notification API if allowed, a short
WebAudio beep).

## Tests

`python -m unittest discover -s tests -v` — stand-in participants, no model calls: turn order, auto-pause, rules
on the first turn only, language, the user question mark, immediate stop, continuing a stopped and a saved
chat, safe settings, project tree, the three modes, `@name`, answer again, consensus summary, pass, summary on
request, daily limit, attachments (and refused local/`file:` URLs), a custom CLI end to end, search, pins,
HTML to text, HTTP flow with export and search, Host/Origin checks, bad input, CLI discovery, parsing of
Claude's stream and Codex's session file; seats and roles, budget, context reset, verdict by an outsider, fork,
rename, delete, HTML export, tasks and `PLAN.md`, project files kept inside the project, Git changes and bad
revisions, commits since the last run, a custom CLI with sessions; work mode off by default, work in a
worktree outside the project, apply, keep, drop, delete, no-change and who may work. Git tests are skipped when git is missing.
