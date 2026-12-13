# Tablerond

**A round table for AI coding agents: they discuss your project, you moderate.** Claude Code, Codex CLI and
any other command-line AI you add sit at one table, read your code and documents, argue and agree — and you
step in, pause or stop at any time. Everything runs on your machine: a small Python server, a page in your
browser and the CLIs you already use.

[Русская версия](README.ru.md)

- **Read-only by design.** Claude and Codex can read the project folder and its Git history. They cannot edit,
  commit or push.
- **Three ways to talk.** *Discussion* — turns, answering each other. *Blind round* — everyone first answers
  independently, then they discuss. *Ask all* — each of your messages is answered by every participant
  independently, side by side.
- **Live replies.** Watch an answer being written and what the participant is reading or running.
- **Summary and decisions.** A summary on request (`summary.md`); when everyone writes `AGREED`, the summary is
  written by itself. Lines `DECISION: …` collect in a bar above the chat; pin any message.
- **You stay in control.** `@codex …` asks one participant; **Answer now** gives someone the word;
  **Answer again** replaces a weak reply; quote any message into yours.
- **Attachments and web.** Attach text files, images and web pages; let participants search the web per chat.
- **Saves quota.** Auto-pause after N replies, *Brief replies* mode, a daily call limit per participant, and a
  pause when everyone passes.
- **More participants.** Add any CLI that reads a prompt and prints an answer (a Gemini preset is included), test
  it with one button.
- **Projects and history.** Chats live inside each project in `.tablerond/<chat>/`; search across them, continue
  any stopped chat, export it as Markdown or JSON.
- **Models, effort, context and quota.** Per participant and per chat; context use and plan limits (5-hour,
  weekly) side by side. CLI discovery picks the newest installed version; sign-in can be started from the page.
- **Portable and cross-platform.** One Python file, standard library only, settings in `data/` next to the
  program. Windows, macOS, Linux. English and Russian.

## Quick start

1. Install [Python 3.11+](https://www.python.org/downloads/) and at least one of
   [Claude Code](https://docs.claude.com/en/docs/claude-code) and [Codex CLI](https://github.com/openai/codex)
   (two participants are needed for a discussion; *Ask all* works with one).
2. Start Tablerond:
   - Windows: double-click `Start-Tablerond.cmd`;
   - macOS / Linux: `./start.sh`;
   - anywhere: `python tablerond.py --open`.
3. The page opens at `http://127.0.0.1:8765/`. Add a project folder, write a topic, choose the mode, press **Start**.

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
| **Pause** / **Continue** / **Stop** | Wait after the current reply / go on / stop at once (the unfinished reply is dropped). |
| Auto-pause | After N replies in a row (10 by default, per chat). |
| `QUESTION FOR USER:` | A participant needs your decision: the chat pauses. |
| `AGREED` from everyone | The summary is written and the chat pauses. |
| `PASS` from everyone | Nothing new: the chat pauses. |
| Participant error | The reason appears in the chat, the chat pauses, the sign-in state is re-checked. |

Claude and Codex keep their own sessions: each turn carries only the messages they have not seen. A CLI added in
settings has no session: it gets the whole chat every time (the last ~60,000 characters).

## Other CLIs

Open the Participants panel on the new-chat page, **Other CLIs**: give a name and a command; say whether the
prompt goes to stdin or as the last argument, whether the answer is plain text or a JSON field
(`json:response`), and the model flag if any. **Test** makes one short call. Tablerond cannot make such a CLI
read-only: check what the command may do before you add it.

## Settings

Most settings are on the page. The file `data/settings.json` (created on first run) also holds:

| Key | Default | Meaning |
| --- | --- | --- |
| `port` | `8765` | Page port; the server listens on `127.0.0.1` only. |
| `turn_timeout_minutes` | `25` | Limit for one reply. |
| `chat_dir` | `.tablerond` | Folder inside each project for chat materials. |
| `claude.exe`, `codex.exe` | empty | A fixed CLI path instead of discovery. |
| `daily_limits` | `{}` | Calls per participant per day; also on the page. |
| `custom_agents` | `[]` | CLIs added on the page. |

Command line: `python tablerond.py [--open] [--port N] [--project DIR] [--data DIR] [--demo]`. The settings folder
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
- Web pages are fetched only from public addresses, also after redirects; attachments are size-checked.

## Documentation

- [Architecture](docs/ARCHITECTURE.md) — how it works, HTTP API, file formats.
- [Roadmap](docs/ROADMAP.md) · [Changelog](CHANGELOG.md) · [Contributing rules](AGENTS.md).

## License

[MIT](LICENSE).
