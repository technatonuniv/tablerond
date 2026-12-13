# CC-CHAT

**Two AI coding agents discuss your project; you moderate.** Claude Code and Codex CLI take turns in one
chat, read your code and documents, argue and agree — and you step in, pause or stop at any time. Everything
runs on your machine: a small Python server, a page in your browser and the CLIs you already use.

[Русская версия](README.ru.md)

- **Read-only by design.** Participants can read the project folder and its Git history. They cannot edit,
  commit or push.
- **Portable.** One Python file, standard library only, no install and no dependencies. Settings live in
  `data/` next to the program; copy the folder and it works elsewhere.
- **Cross-platform.** Windows, macOS, Linux.
- **Projects and chats.** Pick a project folder; each chat keeps its materials inside the project, in
  `.cc-chat/<chat>/` (`transcript.md` to read, `chat.json` to continue).
- **History and continue.** Every chat is listed under its project. Open any one to read it; write a message
  to continue a stopped chat — participants resume their own sessions.
- **Models and effort.** Choose a model and effort for each participant, per chat; changes apply from the
  next reply.
- **CLI discovery.** Every copy of `claude` and `codex` found on the system is probed; the newest version wins.
- **Sign-in.** The page shows whether each CLI is signed in and can start the sign-in for you.
- **Context and quota.** Context window use and plan limits (5-hour, weekly) for both participants, side by side.
- **English and Russian.** The interface follows the system language (English when unknown); the discussion
  language is chosen per chat.

## Quick start

1. Install [Python 3.11+](https://www.python.org/downloads/),
   [Claude Code](https://docs.claude.com/en/docs/claude-code) and [Codex CLI](https://github.com/openai/codex).
2. Start CC-CHAT:
   - Windows: double-click `Start-CC-Chat.cmd`;
   - macOS / Linux: `./start.sh`;
   - anywhere: `python cc_chat.py --open`.
3. The page opens at `http://127.0.0.1:8765/`. Add a project folder, write a topic, press **Start discussion**.

Want to look around without spending quota? Start with `--demo` (`Start-CC-Chat.cmd -Demo`, `./start.sh --demo`):
participants are stand-ins that answer instantly.

## How a chat works

| Action | What happens |
| --- | --- |
| Message (Ctrl+Enter) | Goes into the chat; the next participant sees it. Lifts a pause. In a stopped chat it continues the chat. |
| **Pause** | The one answering finishes; then everyone waits for your message or **Continue**. |
| **Continue** | Lift the pause (or wake a stopped chat) without writing. |
| **Stop** | Stops at once: the unfinished reply is dropped, the transcript is kept. |
| Auto-pause | After N replies in a row (10 by default, set per chat) — so quota is not spent without you. |
| `QUESTION FOR USER:` | A participant that needs your decision writes this line and the chat pauses. |
| Participant error | The reason appears in the chat and the chat pauses; the sign-in state is re-checked. |

Participants speak in turns, starting with the one you chose. On its first turn a participant gets the rules:
the language, ground claims in the project's files, no agreement out of politeness, aim at an agreed list of
decisions. Later turns carry only the messages it has not seen yet.

## Settings

Most settings are on the page. The file `data/settings.json` (created on first run) also holds:

| Key | Default | Meaning |
| --- | --- | --- |
| `port` | `8765` | Page port; the server listens on `127.0.0.1` only. |
| `turn_timeout_minutes` | `25` | Limit for one reply. |
| `chat_dir` | `.cc-chat` | Folder inside each project for chat materials. |
| `claude.exe`, `codex.exe` | empty | A fixed CLI path instead of discovery. |

Command line: `python cc_chat.py [--open] [--port N] [--project DIR] [--data DIR] [--demo]`. The settings folder
can also be set with the `CC_CHAT_HOME` environment variable.

## Quota

Every reply is a separate model call with file reading: from tens of seconds to minutes, and a noticeable part
of the plan's quota. Auto-pause and **Stop** are the main ways to save it; the limits panel shows where you are.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| "The CC-CHAT server is not running" | Start it again (see Quick start). |
| A participant shows "Not signed in" | Press **Sign in** and finish in the browser, or run `claude auth login` / `codex login`. |
| "CLI not found" | Install it, then press the refresh button in the Participants panel. |
| Port is busy | `--port 8800` or change `port` in `data/settings.json`. |
| Folder dialog does not open | Type the path; on Linux install `python3-tk` for the dialog. |

## Security

- The server listens on `127.0.0.1` only and accepts requests only with its own `Host`; POST requests from
  another origin are refused. The page loads nothing from the internet.
- Claude runs with `--permission-mode dontAsk` and only `Read Grep Glob` plus `git log/show/diff/status`;
  Codex runs with `--sandbox read-only`.

## Documentation

- [Architecture](docs/ARCHITECTURE.md) — how it works, HTTP API, file formats.
- [Roadmap](docs/ROADMAP.md) · [Changelog](CHANGELOG.md) · [Contributing rules](AGENTS.md).

## License

[MIT](LICENSE).
