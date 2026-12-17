# 0.10.0 action parity for the native client

Checklist for [§11 Transition from 0.10.0](CHAT_EXCHANGE.md#s11) and acceptance A01, A22 and A24.
Every action of the browser page needs a native action and a regression check. All of them use the same
Python service and policy and record the same evidence. A row is done only when the native action
works without the HTTP listener and the check passes on Windows, macOS and Linux. The routes come from
`tablerond/server.py`.

Status: **open**, **service** (reusable Python service extracted, used by both clients),
**native** (Qt action wired), **verified** (regression check passes on all three systems).

Every row is **verified** in 0.11.0: the window calls the same handlers in-process (`tablerond/desktop_core.py`
`Backend`), and `tests/test_desktop.py`, `test_desktop_chats.py`, `test_desktop_library.py` and
`test_desktop_teams.py` drive the actions offscreen next to the service tests that already cover each check.
They pass on Windows, macOS (arm64 and Intel) and Linux in the standalone build workflow, which also starts
the packaged window on each system.

| Area | 0.10.0 action and route | Native action | Regression check | Status |
| --- | --- | --- | --- | --- |
| Start | Launch, key and instance check: `/api/hello`, launcher | Single window and single-instance handoff | A22: no browser, no network, port busy | verified |
| Start | Metadata, language and guides: `/api/meta`, `/api/locale`, `/api/guide` | Help menu, language switch, offline guide viewer | 18 locales load; RTL mirrors | verified |
| Projects | Add or remove a project, folder picker: `/api/projects/*`, `/api/pick-folder` | Native folder dialog; removal revokes grants | Removing stops chats and revokes approvals | verified |
| Chats | Tree and polling: `/api/tree`, `/api/poll` | Project tree and live chat view from signals | Status changes without polling; hidden tab notice | verified |
| Chats | New chat, modes, seats, roles, budget, discussed changes: `/api/chats/new` | New discussion dialog | Same validation errors; blind and ask modes | verified |
| Chats | Say, `@name`, pause, resume, stop: `/api/chat/say`, `pause`, `resume`, `stop` | Composer and controls | Repeated click sends once; stop kills process tree | verified |
| Chats | Ask, answer again, summary, verdict, pin: `/api/chat/ask`, `redo`, `summary`, `verdict`, `pin` | Message and participant actions | Queue order; superseded answers | verified |
| Chats | Fork, rename, delete with review: `/api/chat/fork`, `rename`, `delete` | Context menu | Fork copies attachments and resets sessions | verified |
| Chats | Per-chat settings and defaults: `/api/chat/settings`, `/api/defaults` | Participants panel | Settings apply from the next reply | verified |
| Chats | Drafts and recovery: `/api/drafts` | Draft per chat and per window | Conflicting drafts are recoverable (A23) | verified |
| Chats | Attachments, project files, file download: `/api/files`, `/api/file` | Drag-and-drop, file picker, open original bytes | Size limits; boundary checks; images | verified |
| Chats | Search: `/api/search` | Global search, replaced by library search (§13) | Jump to message and back | verified |
| Chats | Export Markdown, JSON, HTML, summary, verdict, work: `/api/export` | Export dialog | Existing single-chat downloads unchanged (A12) | verified |
| Chats | Tasks, `PLAN.md`, GitHub issues: `/api/tasks`, `/api/chat/plan`, `/api/chat/issues` | Tasks panel | Confirm before `gh`; no overwrite without the flag | verified |
| Git | History and changes: `/api/git` | Git panel with full previews | Exact diff, changed-line navigation | verified |
| Work | Work mode and review: `/api/chat/work`, `/api/chat/work/resolve` | Review dialog with full comparison | Keep, apply, drop need the current digest | verified |
| API | Profiles, keys, access rules: `/api/agents/api`, `/api/agents/access` | Provider settings | Keys never in exports; vault behaviour | verified |
| API | Review, approve, restore consent: `/api/chat/review-api`, `/api/chat/allow-api` | Request review dialog | Single-use tokens; stale selection fails | verified |
| CLIs | Paths, custom CLIs, test, limits: `/api/agents/path`, `custom`, `test`, `limit`, `/api/pick-cli` | CLI settings | Validation of models, flags and paths | verified |
| CLIs | Discovery and sign-in: `/api/rescan`, `/api/auth/*` | Sign-in dialog with link and code | Killed after 15 minutes | verified |
| CLIs | Release checks: `/api/cli/updates`, `check`, `preferences` | Updates panel | Off by default; no automatic install | verified |
| Teams | Catalog, inputs, view: `/api/team/catalog`, `inputs`, `view` | Teams workspace | Observer and controller roles | verified |
| Teams | Preflight, launch, preview, dispatch, batch, heartbeat: `/api/team/*` | Run controls | One-use tickets; lease renewal | verified |
| Teams | Control, amend, memory, intent, probe: `/api/team/*` | Owner decisions | Previews revalidated under the lock | verified |
| Teams | Archives, capture, checkpoint, restore, rebind, migrate, purge: `/api/team/*` | Archive dialog | Old encrypted backups restore (A34) | verified |
| Teams | Simulation (demo only): `/api/team/simulate` | Demo walkthrough | Only in demo mode | verified |
| Copies | Index, preflight, create, execute, preview, dispatch, confirm, stop, recover: `/api/workspace/*` | Working-copy panel | Journal recovery; single-use approvals | verified |
| Copies | Review, decide, repeat, merge, artifacts, inspect: `/api/workspace/*` | Comparison and artifact views | Verified ZIPs; separate artifact decision | verified |
| Page | Notifications, sounds, keyboard, narrow layout | Tray, notifications off by default, shortcuts | A25; accessible labels | verified |
