# Development rules

For people and AI agents (Claude, Codex) working on Tablerond.

- **Language.** Talk to the maintainer in the language they write in. Code identifiers, commit messages and
  developer docs (`docs/`, `CHANGELOG.md`, this file) are in English. User docs exist in two languages:
  `README.md` and `README.ru.md` — change both. Interface strings exist in both languages (`web/i18n.js`;
  `tablerond/i18n.py` `TEXT`, `RULES`, `EXTRA`, `ROLES`) — add both.
- **Standard library only.** No dependencies, no build step, nothing loaded from the internet by the page.
- **Structure.** The server is the package `tablerond/` (one module per concern, imports go one way; see the
  module table in `docs/ARCHITECTURE.md`), started by `run.py`. The page is `web/i18n.js`, `web/app.js` (core),
  `web/features.js` (tools). Put new code in the module it belongs to; split a module that stops reading as a
  whole, and update the table.
- **Comments.** In English, where the code is not obvious: why, not what — security checks, cross-platform
  workarounds, thread and lock rules, formats of CLI output.
- **Portable and cross-platform.** Settings stay in `data/` next to the program (or `TABLEROND_HOME`); never
  write to the user profile. Every change must work on Windows, macOS and Linux: paths through `pathlib`,
  child processes as argument lists (never `shell=True`), no platform-only tools without a fallback.
- **Security.** The server listens on `127.0.0.1` only; `Host` must be our own; POST with a foreign `Origin` → 403;
  every request needs this run's key (`tablerond/access.py`); participants run with read-only tools; values passed
  to a CLI are validated. Optional **work mode** is off by default. Direct CLI editing (`tablerond/work.py`)
  remains limited to Claude and Codex in a separate external Git worktree on a new branch. The maintainer
  also permits any profile with verified isolation to use Tablerond-mediated tools in a registered external
  Git or non-Git copy in chats and Teams. No participant can commit, push or transfer to the project.
  Only the owner decides whether to keep, apply, export or drop the result. Weakening any of this needs a
  separate decision of the maintainer.
- **Privacy.** Nothing personal goes into the repository: no real paths, names, e-mails, account data or
  transcripts. `data/`, `discussions/` and `.tablerond/` are ignored; keep it that way.
- **Quota.** Tests never call models: they use stand-in participants (`tablerond.AGENTS`). Try the page with
  `--demo`. A live check with real models — short (one or two replies, "answer in one sentence") and only when
  the `claude`/`codex` invocation changes.
- **Before a commit:** `python -m unittest discover -s tests -v`; `node --check web/app.js` if Node is at hand;
  for `.ps1` — parses without errors in PowerShell 7 and 5.1 (UTF-8 with BOM, CRLF); `.cmd` — ASCII only;
  `.sh` — LF.
- **Docs are part of the change:** README (both languages), `docs/ARCHITECTURE.md`, `docs/ROADMAP.md` (remove
  or mark what is done), `CHANGELOG.md`.
- **Git:** branch `main`. Pushing, creating remotes or releases — only with the maintainer's permission.
