# Tablerond

**A round table for AI coding agents: they discuss your project, you moderate.** Claude Code, Codex CLI and
any other command-line AI you add sit at one table, read your code and documents, argue and agree — and you
step in, pause or stop at any time. Everything runs on your machine: a small Python server, a page in your
browser and the CLIs you already use.

[Русская версия](README.ru.md)

- **Read-only by design.** Claude and Codex can read the project folder and its Git history. They cannot edit,
  commit or push.
- **Optional work mode.** Turned on in the settings, it lets Claude or Codex make the agreed changes — only on a
  new branch in a separate copy of the project (`git worktree`). Your working folder is not touched and nothing
  is pushed: you keep the branch, apply the changes to the working folder or drop them.
- **Three ways to talk.** *Discussion* — turns, answering each other. *Blind round* — everyone first answers
  independently, then they discuss. *Ask all* — each of your messages is answered by every participant
  independently, side by side.
- **Live replies.** Watch an answer being written and what the participant is reading or running.
- **Summary and decisions.** A summary on request (`summary.md`); when everyone writes `AGREED`, the summary is
  written by itself. Lines `DECISION: …` collect in a bar above the chat; pin any message.
- **You stay in control.** `@codex …` asks one participant; **Answer now** gives someone the word;
  **Answer again** replaces a weak reply; quote any message into yours.
- **Attachments and web.** Attach text files, images, files of the project and web pages; let participants
  search the web per chat.
- **Discuss changes.** Pick uncommitted changes, a branch or a commit range: the diff goes to the table — a code
  review by several models. When a saved chat continues, the commits made since are shown to everyone.
- **Roles and templates.** Give each seat a role (critic, architect, tester, pragmatist, security or your own);
  seat the same CLI twice, e.g. Opus against Sonnet. Templates fill the topic, mode and roles.
- **Arbiter and tasks.** Ask any model — also one that did not take part — for a verdict on the disputed points.
  Turn the summary's order of work into `PLAN.md` or GitHub issues (after you confirm).
- **Fork, rename, delete.** Fork a chat from any message to try another direction; deleted chats go to a
  `.trash` folder.
- **Saves quota.** Auto-pause after N replies, a budget per chat in tokens or dollars (spend shown in the chat
  list), *Brief replies* mode, a daily call limit per participant, a pause when everyone passes. A participant
  whose context is nearly full starts a fresh session with the chat so far instead of failing.
- **Notifications.** Turn on the bell: a hidden tab tells you, with a notification and a sound, when a chat
  waits for you.
- **More participants.** Add any CLI that reads a prompt and prints an answer (a Gemini preset is included), test
  it with one button; if it can resume a session, Tablerond continues it like Claude's and Codex's.
- **Projects and history.** Chats live inside each project in `.tablerond/<chat>/`; search across them, continue
  any stopped chat, export it as Markdown, JSON or a single HTML page.
- **Models, effort, context and quota.** Per participant and per chat; context use and plan limits (5-hour,
  weekly) side by side. CLI discovery picks the newest installed version; sign-in can be started from the page.
- **Portable and cross-platform.** A small Python package, standard library only, settings in `data/` next to the
  program. Windows, macOS, Linux. English and Russian.

## Quick start

1. Install [Python 3.11+](https://www.python.org/downloads/) and at least one of
   [Claude Code](https://docs.claude.com/en/docs/claude-code) and [Codex CLI](https://github.com/openai/codex)
   (two participants are needed for a discussion; *Ask all* works with one).
2. Start Tablerond:
   - Windows: double-click `Start-Tablerond.cmd`;
   - macOS / Linux: `./start.sh`;
   - anywhere: `python run.py --open`.
3. The page opens at `http://127.0.0.1:8765/`. Add a project folder, write a topic, choose the mode, press **Start**.
   Open it from the launcher (or the link `python run.py` prints): each run has its own key, and the page does
   not open by typing the address.

Want to look around without spending quota? Start with `--demo` (`Start-Tablerond.cmd -Demo`, `./start.sh --demo`):
participants are stand-ins that answer instantly.

## How a chat works

| Action | What happens |
| --- | --- |
| Message (Ctrl+Enter) | Goes into the chat and lifts a pause. In a stopped chat it continues the chat. |
| `@name` in a message | Only the named participants answer; then the chat waits for you. |
| **Answer now** (panel) | That participant speaks next, out of turn. |
| **Answer again** (on a reply) | The reply is marked replaced and its author answers again. |
| **Summary** | One participant writes the summary: decisions, disagreements, open questions, order of work. |
| **Tasks** (panel, after a summary) | The order of work as `PLAN.md` in the project, or as GitHub issues (`gh`). |
| **Verdict** | An arbiter of your choice decides the disputed points (`verdict.md`); the chat pauses. |
| **Fork from here** (on a message) | A new chat with the history up to that message. |
| Budget spent | The chat pauses; raise the budget in the panel to go on. |
| **Implement** (work mode on) | The chosen Claude or Codex makes the agreed changes on branch `tablerond/<chat>`; then **Keep branch** (commit on it), **Apply to working folder** (uncommitted edits) or **Drop**. |
| **Pause** / **Continue** / **Stop** | Wait after the current reply / go on / stop at once (the unfinished reply is dropped). |
| Auto-pause | After N replies in a row (10 by default, per chat). |
| `QUESTION FOR USER:` | A participant needs your decision: the chat pauses. |
| `AGREED` from everyone | The summary is written and the chat pauses. |
| `PASS` from everyone | Nothing new: the chat pauses. |
| Participant error | The reason appears in the chat, the chat pauses, the sign-in state is re-checked. |

Claude and Codex keep their own sessions (one per seat): each turn carries only the messages they have not seen.
A CLI added in settings without session support gets the whole chat every time (the last ~60,000 characters).
When a participant's context passes 80 % of its window, its next turn starts a fresh session with the chat so far.

## Other CLIs

Open the Participants panel on the new-chat page, **Other CLIs**: give a name and a command; say whether the
prompt goes to stdin or as the last argument, whether the answer is plain text or a JSON field
(`json:response`), and the model flag if any. If the CLI can continue a session, give its resume arguments
(`--resume {session}`) and the JSON field with the session id. **Test** makes one short call. Tablerond cannot make such a CLI
read-only: check what the command may do before you add it.

## Settings

Most settings are on the page. The file `data/settings.json` (created on first run) also holds:

| Key | Default | Meaning |
| --- | --- | --- |
| `port` | `8765` | Page port; the server listens on `127.0.0.1` only. |
| `turn_timeout_minutes` | `25` | Limit for one reply. |
| `work_mode` | `false` | Work mode (also a switch on the page). |
| `context_reset` | `0.8` | Share of the context window after which a participant starts a fresh session; `0` turns it off. |
| `chat_dir` | `.tablerond` | Folder inside each project for chat materials. |
| `claude.exe`, `codex.exe` | empty | A fixed CLI path instead of discovery. |
| `daily_limits` | `{}` | Calls per participant per day; also on the page. |
| `custom_agents` | `[]` | CLIs added on the page. |

Command line: `python run.py [--open] [--port N] [--project DIR] [--data DIR] [--demo]`. The settings folder
can also be set with the `TABLEROND_HOME` environment variable.

## Quota

Every reply is a separate model call with file reading: from tens of seconds to minutes, and a noticeable part
of the plan's quota. Blind round and Ask all call everyone at once. Auto-pause, brief replies, daily limits and
**Stop** are the ways to save it; the panel shows where you are.

## Privacy

Your prompts, attachments and the project files the participants read go to the providers of the CLIs you use.
Web pages you attach are fetched by Tablerond (public addresses only). Chats are saved in the project folder,
in `.tablerond/`; add it to the project's `.gitignore` if you do not want it committed.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| "The Tablerond server is not running" | Start it again (see Quick start). |
| A participant shows "Not signed in" | Press **Sign in** and finish in the browser, or run `claude auth login` / `codex login`. |
| "CLI not found" | Install it, then press the refresh button in the Participants panel. |
| Port is busy | `--port 8800` or change `port` in `data/settings.json`. |
| Folder dialog does not open | Type the path; on Linux install `python3-tk` for the dialog. |

## Security

- The server listens on `127.0.0.1` only and accepts requests only with its own `Host`; POST requests from
  another origin are refused. The page loads nothing from the internet.
- Claude runs with `--permission-mode dontAsk` and only `Read Grep Glob` plus `git log/show/diff/status`
  (plus `WebSearch WebFetch` when web search is on); Codex runs with `--sandbox read-only`.
- Work mode is off by default. When on, an implementer runs in its own worktree outside the project: Claude
  gets `Edit Write MultiEdit` there but still no shell beyond `git` reads; Codex runs with
  `--sandbox workspace-write` (writes in that folder only, no network). Neither commits or pushes; applying to
  your working folder uses `git apply`, which changes nothing if any part does not fit.
- Web pages are fetched only from public addresses — the address actually connected to is checked, also after
  redirects; attachments are size-checked; project files must lie inside the project and outside `.git`.
- On Windows, arguments to a CLI installed as a `.cmd`/`.bat` file are refused if `cmd.exe` could read part of
  them as another command; send prompts of such CLIs through stdin.
- Each run makes a random key. The launcher opens the page through a small file in the data folder, which hands
  the key to the browser; the browser keeps it in a cookie (HttpOnly, SameSite=Strict) and the key leaves the
  address bar. Every request without it is refused, so other users of the same computer, who can also reach
  `127.0.0.1`, cannot use your Tablerond. After a restart, open the page from the launcher again. On a shared
  computer keep the program's folder (with `data/`) where only you can read it.
- Git runs read-only commands; revisions are checked so they cannot pass as options. `PLAN.md` and GitHub issues are written only when you press the button and confirm.

## Documentation

- [Architecture](docs/ARCHITECTURE.md) — how it works, HTTP API, file formats.
- [Roadmap](docs/ROADMAP.md) · [Changelog](CHANGELOG.md) · [Contributing rules](AGENTS.md).

## License

[MIT](LICENSE).
