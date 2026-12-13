# Changelog

## 0.3.0 — 2026-12-13

- Projects: add folders on the page (native dialog or path); chats are grouped under their project.
- Chat materials are stored inside the project, in `.cc-chat/<chat>/` (`chat.json`, `transcript.md`).
- History: open any saved chat; a message or **Continue** resumes a stopped chat with the same sessions,
  also after a restart. Several chats can run at once.
- Model and effort for each participant, per chat and as defaults; changes apply from the next reply.
- CLI discovery: every copy of `claude` and `codex` is probed, the newest version is used.
- Sign-in state of both CLIs on the page; sign-in can be started from the page.
- Context window use and plan limits (5-hour, weekly) of both participants, side by side.
- New responsive interface (desktop, tablet, phone; light and dark), Markdown in the feed.
- English and Russian: the interface follows the system language; the discussion language is set per chat.
- Portable: settings in `data/` next to the program; no personal paths in the repository.
- Cross-platform: Windows, macOS, Linux (`start.sh`); process-tree stop on every system.
- Safer server: `Host` check against DNS rebinding, strict Content-Security-Policy, validated CLI arguments.
- `--demo`: stand-in participants to try the page without using quota.
- Removed: `config.json` in the repository, `--resume` and `--topic` options (replaced by the page).

## 0.2.0 — 2026-12-13

- Standalone project; settings file; the page runs permanently, the first message starts a discussion, **Stop**
  stops at once; tests with stand-in participants.

## 0.1.0 — 2026-12-13

- First version: Claude and Codex take turns, the user writes, pauses, continues or stops; auto-pause; the
  user-question mark; `.md` and `.json` transcripts.
