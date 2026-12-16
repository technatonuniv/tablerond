# Development rules

For people and AI agents (Claude, Codex) working on Tablerond.

- **Language.** Talk to the maintainer in the language they write in. Code identifiers, commit messages and
  developer docs (`docs/`, `CHANGELOG.md`, this file) are in English. User docs exist in two languages:
  `README.md` and `README.ru.md` — change both. Interface strings exist in all 18 languages: the locale packs
  `web/locales/*.json` (groups `ui`, `text`, `marks`, `library`, `team`, `teamDemo`, shared by the
  page and the desktop client, and `desktop` for the window alone) and `tablerond/i18n.py` `TEXT`, `RULES`,
  `EXTRA`, `ROLES` — add every language; the tests require the same keys and placeholders everywhere.
- **Dependencies.** Use the standard library where it is sufficient. From 0.11.0 the maintainer allows a
  reviewed allowlist (`docs/CHAT_EXCHANGE.md` §15): Qt (PySide6) for the desktop client, archive
  interoperability and the optional local inference and index stack, with justified transitives only.
  Pin every entry by version and hash per platform; document its purpose, license, redistribution,
  offline installation, update and rollback. The base application runs without the optional
  components. The maintainer decided that the application downloads them itself, so the owner never
  fetches files by hand: only on the owner's click (Install, or the offer where a feature needs it), over
  HTTPS from the URLs in `tablerond/optional_lock.py`, resumable, with progress and Stop, and every file
  verified by size and SHA-256 before it is unpacked into the data folder. Nothing else is downloaded or
  loaded from the internet at run time, nothing is fetched in the background, and an offline machine can
  install from a folder with the same files. Standalone builds work without system Python or a network
  installation. Adding anything outside the allowlist needs a separate decision of the maintainer.
- **Python 3.14+** everywhere: source, launchers, standalone builds and CI (standard-library
  `compression.zstd` is needed for compressed Codex sessions). `run.py` and the launchers refuse older interpreters.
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
  the `claude`/`codex` invocation changes, or while working on a source connector or an Open in destination
  (Codex, Claude Code, Antigravity, Gemini). Live checks use synthetic content and never read the
  maintainer's real histories into the repository.
- **Before a commit:** `python -m unittest discover -s tests -v`; `node --check web/app.js` if Node is at hand;
  for `.ps1` — parses without errors in PowerShell 7 and 5.1 (UTF-8 with BOM, CRLF); `.cmd` — ASCII only;
  `.sh` — LF.
- **Docs are part of the change:** README (both languages), `docs/ARCHITECTURE.md`, `docs/ROADMAP.md` (remove
  or mark what is done), `CHANGELOG.md`. Specifications (`docs/TEAM_MODE.md`, `docs/CHAT_EXCHANGE.md`) stay in
  the repository but out of distribution packages: only the files listed in `tools/package.py` ship.
- **Git:** branch `main`. Pushing, creating remotes or releases — only with the maintainer's permission.
