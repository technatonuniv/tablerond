# Changelog

## 0.11.0 — 2026-12-17

- Add the 0.11.0 specification for the chat library, native desktop client and project memory
  (`docs/CHAT_EXCHANGE.md`). Development rules now allow a reviewed dependency allowlist and
  permit short live checks while building source connectors.
- Add the library catalogue for 0.11.0: a versioned SQLite schema, a single writer per catalogue
  with priorities, per-object order, reserved capacity, idempotent retries and a halt on storage
  failure, read-only views, migrations with a recovery copy and verified backups.
- Add the library source contract and the Tablerond connector. Discovery is read-only, preview
  changes nothing, selected projects are committed chat by chat, refreshes are stable, and missing,
  hidden and unresolved items stay explicit. Add the 0.10.0 action parity checklist (`docs/PARITY.md`).
- Add the Codex connector: projects, roots, sections, pins, archives and sub-agents from the state
  catalogue; plain and compressed sessions as one thread by recorded identity; visible messages and tool
  records without instructions or hidden reasoning; explicit reports when a decoder is missing.
- Add mirror retention with version history: a mirrored conversation follows its source, earlier versions
  stay readable, and a source deletion never removes the copy. Promote an indexed chat to a copy without a
  second identity, switch snapshot and mirror, or drop a copy explicitly while the source is still readable.
- Add explicit file copying into a content-addressed store; copied bytes follow their message into new
  versions, and unavailable files are reported by name.
- Add Continue in Tablerond: a reviewed, revision-bound packet of conversations, ranges, decisions, open
  issues and the next request becomes a new paused chat with a labelled history segment; historical
  speakers stay labels, nothing is sent before the owner writes, and the library links the new chat to
  its sources. The same packet can be snapshotted as derived Team input.
- Add Open in Codex, Claude Code, Antigravity, Gemini CLI and Gemini Apps: open the original, continue in a
  branch or start a new conversation with context, depending on what the installed client offers. The
  default is an unsent draft with the packet ready to paste; an approved first request is text-only, its
  conversation is verified before opening, and an uncertain send is reconciled, never repeated.
- Add export from the library: frozen and counted selections (messages, chats, branches, folders, projects,
  sources, search results, the whole library) with switches for archived items, sub-agents, ancestors and
  descendants; private, sharing and handoff presets; per-export text replacement; static HTML, Markdown and
  JSON; ZIP with an index; saves that never overwrite and receipts with SHA-256.
- Add the portable archive `tablerond.chat-library` v1 (ZIP64, manifest with checksums, optional knowledge
  and file bytes), inspection into private staging before anything is published, restore into new or
  mapped projects with keep local, keep both or add revision for changed copies, repeat-safe restores,
  rollback of untouched objects, and version history for retained copies.
- Add the protected archive container (scrypt and AES-256-GCM in authenticated blocks); it needs the
  reviewed encryption package and never falls back to plaintext.
- Add the native desktop window (Qt) as the main client, with every action of the page: chats with the
  composer, controls, attachments, search, export, tasks, Git and work-mode review; participants, sign-in,
  release checks and API providers with keys, access and consent; the Library; Teams with setup, live
  view, owner decisions, batches, amendments, policy, reports, inbox, memory, archives and encrypted
  backups readable by the page; working copies; and the demo team simulation. The window calls the same
  handlers in process and opens no port. It has documents in tabs, split view and separate windows,
  Ctrl+K search, zoom, light and dark themes, tray notifications (off by default) and a saved layout, and
  mirrors for Arabic and Hebrew. Its labels are translated into all 18 languages. `--browser` keeps the
  page, and the builds fall back to it when Qt cannot start.
- Redesign library storage after a performance run (`docs/PERFORMANCE.md`, `tools/bench_library.py`). The
  text of a retained copy is stored once: search passages point into their messages instead of keeping two
  more copies, long messages are compressed, the full-text tables are contentless, and the substring index
  keeps no positions (candidates are confirmed on the passage itself). A catalogue went from several times
  the size of its sources to about 1.85 times, while also holding a full copy and both search indexes. The
  write-ahead log returns to 64 MiB after an import instead of growing to gigabytes. Search on common
  words ranks inside SQLite before filtering and no longer recomputes the rank per match (from tens of
  seconds to under one), and a retained copy opens one page at a time instead of reading a whole
  transcript. Builds of SQLite older than 3.43 keep working, with periodic compaction of the index.
- Stream large transcripts. Codex rollouts are decoded as they are read; a chat is read, digested and
  packed before its write into a spool that spills to a temporary file in the library folder, and indexing
  reads a copy in pages. Importing a 350 MiB transcript took about 900 MiB of memory and indexing it about
  2 GB; both now stay under 100 MiB. A large transcript's index is replaced in short batches, so the
  owner's own changes are not queued behind it, and the conversation leaves search until the new index
  is complete.
- Fix a chat whose save failed outside a reply, such as while writing its automatic pause: its thread
  ended. Every step of a chat now pauses it with the reason. A link in place of a data folder is refused
  with the same message on every system. A standalone build's guide names its own launcher in every
  command.
- Fix the desktop window found by its tests on macOS and Linux: an export is written beside the chosen file
  and replaces it in one step, and a library tree reply finds its node again after a redraw instead of
  touching a deleted item. The packaged window check reports why the window cannot start instead of
  waiting on the page, and fractional display scaling now also applies in standalone builds. The window's
  tests pass on Windows, macOS and Linux, so every parity row is verified (`docs/PARITY.md`). On Linux the
  window needs the system's `libEGL` and `libxcb-cursor`; without them the page opens.
- Fix a refused request losing its answer on Windows: a POST refused before its body was read closed the
  socket with unread data, which resets the connection; the server now reads a small body before refusing.
- Fix Stop for library jobs: a sync, a refresh and indexing received the service-wide stop flag instead of
  their own, so Stop did nothing and the job ran to its end. Every job now stops at its next item. A source
  scan runs as a job with a count and Stop in both clients, and a stopped job ends as stopped, not failed.
- Rank the most common words among their most recent matches when they occur in most of the library, and
  say so with a hint to narrow the search; search excerpts are built in linear time and source coverage
  is cached until the catalogue changes.
- Fix a chat that stopped on Windows when its file was read at the moment of a save (the window's poll
  or an antivirus scan): the save now waits briefly for the reader, and a save that still fails pauses
  the chat with the reason instead of leaving it silently idle.
- Fix friction found in a walk through both clients: a source preview offers every project found on the
  first connection and keeps Add selected unavailable while nothing is chosen (it used to add nothing and
  report success); a CLI card names its update check instead of a bare "Unknown" before the first check;
  window dialogs keep their fields together at the top when made taller.
- Harden both clients after a security review: a repeated Answer now no longer queues a second paid turn;
  the desktop window shows chat titles, paths and file names in tooltips and fallback labels as plain text,
  opens only http and https addresses from messages, CLI sign-in and release notes, escapes tray
  notifications on Linux, marks search words without touching escaped text, and disables Approve and send
  while the request runs; the text approved for Send as the first request shows invisible and
  direction-changing characters on the page and in the window.
- Rewrite the offline guide in all 18 languages for the desktop window: fifteen chapters cover the window,
  connections, access, discussions, materials, costs, plans and export, proposed changes, Teams, team records,
  the Library, optional components, where data lives and troubleshooting. Every label it names is checked
  against the interface. The window shows the guide with a chapter list, and the API profile and project
  access dialogs open their chapter, as on the page.
- Translate the Library, Teams and the team simulation into all 18 interface languages. Their labels moved
  from en/ru tables in the scripts into the shared locale packs, and a team now accepts any interface language
  for its reports (demo answers included).
- Add optional components that Tablerond downloads and installs itself when you click Install: password
  protection for archives (cryptography), the Qt desktop runtime (PySide6) and search by meaning
  (multilingual-e5-small on ONNX Runtime). Files come from pinned HTTPS sources, resume after an
  interruption, can be stopped, and are checked by SHA-256 before use; an offline computer can install the
  same files from a folder. Each component can be removed or rolled back to the previous version.
- Add search by meaning with the local model: vectors are built after text indexing, Both (hybrid) is the
  default once the model is installed, and the page offers the install where it is needed.
- Improve the Library tab: indexing starts by itself after adding chats or allowing a text index; search
  results show compact passages with the matches marked and open the chat at the matching message; search
  notes are shown; export counts the selection before saving, remembers the folder, can export a project,
  folder, source, search results or the whole library, and reports the hash of the protected file itself;
  restore asks for the password clearly, maps archive projects to local ones and labels every count; Trash
  has Restore, Restore all and Empty Trash with a confirmation, and moving to Trash can be undone; chats can
  be moved to a project or folder and folders created from the tree; Details show project, source, dates,
  versions (each one can be opened) and related chats; disconnecting asks first and a source can be
  connected again, with a new choice of how chats are kept; project suggestions and suggested links can be
  reviewed; participants for Continue in Tablerond are chosen from the installed ones.
- Add the Library tab and its local HTTP API: connect and preview sources, browse By project and By
  source with the special lists, read a chat with its actions, search, keep an opt-in local text index of a
  source read in place (without it such chats are still found by title), export, restore, Continue in Tablerond and Open in. Team input can take a library
  packet. Quoted library history is labelled History and its author in the chat view.
- Add the knowledge graph: catalogue facts, owner-confirmed decisions, tasks, files, commits, releases and
  verification results with history, AI suggestions that need evidence and a review, decision states kept
  apart from link origin, bounded neighbourhoods, path explanations and a decision report that names gaps.
- Add context selection for a new discussion, a team or an export: grouped and quoted with origins,
  superseded guidance kept historical, conflicts visible, per-recipient packets with size estimates, an
  approval bound to the exact content and source revisions, a recheck before disclosure and a receipt.
- Add library search: exact words and quoted phrases, substrings for paths, code and scripts without
  spaces, a plain Unicode scan when SQLite has no FTS5, an optional meaning search through a local embedder
  with versioned vector spaces, hybrid ranking by reciprocal rank fusion, filters (project, source, folder,
  participant, model, dates, archive, pin, attachments, tools), immediate removal of stale or trashed hits,
  a reversible local text index for sources indexed in place, and coverage per source.
- Add logical projects across sources (owner mapping, same source project, or a root confirmed by path and
  volume/file identity; unverified folders, Git worktrees and same-named repositories become suggestions),
  merging with undo, revalidation and bulk remapping of roots on portable drives.
- Add local organization of the library: folders with unlimited nesting, move and reorder, local names,
  pin, archive (kept apart from the source archive state), Trash with restore, Empty Trash that suppresses
  source keys, removing a folder by lifting its children or trashing its subtree, Reset to source layout,
  owner links, and undo. Add paged By project and By source trees, Recent, Pinned, Archived, Unassigned,
  Needs attention and Trash lists, locating a selection across views, and Details.
- Add the Gemini CLI connector (sessions rebuilt with patches, rewinds and metadata updates; sub-agent
  sessions; projects named only when a known folder matches the recorded hash), the Gemini Apps import
  from a selected Takeout export (JSON or HTML, no account access) and the Antigravity connector
  (conversation listing per profile, metadata for formats without a tested reader, linked transcripts
  with an owner-confirmed speaker mapping).
- Add the Claude Code connector: projects from the recorded working directory, edited prompts as
  superseded branches, compaction boundaries, sub-agent and inline side-chain timelines, and fork and
  continuation links from session lineage records.
- Require Python 3.14 or later. `run.py`, `Start-Tablerond.ps1` and `start.sh` skip or refuse older
  interpreters with a readable message. CI and standalone builds use 3.14.
- Keep private storage out of attachments and Git summaries. Scope history to the selected folder,
  print only the local opener path and exclude local errors from participant prompts.
- Bind CLI continuations and web permission to a verified local chat revision. Stop active chats
  when removing a project. Preserve new recipient choices across delayed requests.
- Require owner approval for budget transfers and staffing outside approved grades. Preserve
  disclosure restrictions and check context expiry before dispatch and on receipt.
- Bound child output and history processing, pin parent directories during file operations,
  and display formatting controls in review dialogs. Invalid UTF-8 patches require manual review.

## 0.10.0 — 2026-12-15

- Apply staffing, delegation and review policies to Team assignments. Add scoped temporary
  permissions, versioned skills, plan approval, owner questions and directions, and a separate
  management channel with replay protection.
- Reserve run and branch budgets before work. Track parallel requests, protected completion
  reserves, independent writer leases and repeated failures. Compare similar assignments by
  requested profile and effort. Keep automatic choices inside the approved pool.
- Support optional native function proposals alongside structured text. Add a three-step
  protocol check with separate consent for each request. Require complete, unmixed responses.
- Compare submitted copies and resolve conflicts in a new copy. Record test changes and
  review coverage, retain verified ZIPs and keep artifact decisions separate from source transfer.
- Save automatic checkpoints, split large milestones into verified parts, preview archived
  rosters, record conflicting notes and enforce local deletion decisions on import.
- Update the English and Russian controls and all 18 offline guides. Extend desktop smoke tests
  to cover protocol checks, capped dispatch, acceptance, checkpoints and retained artifacts.

## 0.9.0 — 2026-12-15

- Add working copies for chats and Teams with a shared tool executor, verified Git and directory
  baselines, recovery, protected text checks, retained source ZIPs and owner-controlled transfers.
- Add supervised Teams with reusable rosters, separate run history, exact per-request
  consent, selected project and discussion inputs, delivery and audit branches, meetings, objections,
  versioned findings and a downloadable local report. Share API reservations with ordinary chats.
  Keep demo state separate and require explicit recovery after a controller exits.
- Add opt-in parallel batches, bounded repeat grants, controlled handoff, integration previews,
  owner amendments, scoped notes, observer and usage views, forecasts and scheduling suggestions.
- Add portable checkpoints, encrypted backup downloads and isolated reconstruction.
  Update the offline guide and work-mode consent in all 18 languages.
- Add manual and opt-in daily CLI update checks. Distinguish newer local copies, stable and preview
  metadata, bundled Codex and unsupported installations. Preserve manual choices and cached results
  on network failure. Require a rescan if the selected executable changes.
- Add a demo-only Team simulation with a solo report and an in-memory edit. Preview staffing,
  per-turn and job approvals, dispatch limits and independent review. Exercise ties, critical
  findings and separate final acceptance. The simulation cannot call models or change projects.
- Exercise all 486 base policy combinations in offline tests, including a complete simulated
  walkthrough for each combination. Cover both request formats and all twelve virtual tools.

## 0.8.2 — 2026-12-14

- Find Codex Desktop and standalone installations even when the Windows launcher inherited an outdated PATH.
- Pick a trusted program or paste its path for Claude Code, Codex, Gemini and custom CLIs.
  One choice covers every seat, role and chat. Switch back to automatic discovery at any time.
- See every listed CLI model in a dropdown, choose different models for extra seats before a chat,
  or type an exact model ID. Claude lists Opus, Sonnet and Haiku.
- Test CLI discovery and switching outside demo mode in the actual installed and portable apps.

## 0.8.1 — 2026-12-14

- Launch Tablerond without installing Python. Get the Windows installer, a Mac disk image or the
  Linux AppImage. The portable ZIP includes Windows, Intel and Apple silicon Macs, and Linux.
- Reopen the browser or quit from the small launcher window. The Windows installer offers a desktop
  shortcut. The portable copy keeps its data beside the launchers.
- Give the launcher, installer and browser tab a matching pair of speech bubbles.

## 0.8.0 — 2026-12-14

- Optionally remember API keys with Windows DPAPI, macOS Keychain or Linux Secret Service. Session-only
  entry remains the default. Clearing a key also removes its saved reference.
- Give each API profile separate project permissions. Choose per-request review, confirmation per active
  chat or free discussion. Direct attachment and Git sharing are separate options, both off by default.
- Provide 18 locale packs for 17 languages, separate discussion and interface choices, right-to-left layouts
  and an offline guide in every language.
- Group advanced controls, simplify the new-chat form, label icon buttons and restore access to the
  participant drawer on small screens.
- Keep patch permissions intact when shortening filenames. Check the current access rules again after
  connecting. Limit memory use when reading long discussions and isolate damaged chat files.
- Refuse dangling file links when saving a plan or creating a lock file, including on Windows with Python 3.11.
- Ship portable Python packages for Windows, macOS and Linux with SHA-256 checksums.

### API connections (0.7.0 development work included in 0.8.0)

- Add [direct API participants](docs/API_PROVIDERS.md) alongside CLI seats, with 38 connection presets
  including regional endpoints, Kimi, GLM, Qwen, hosted model gateways, Ollama and LM Studio.
- Add a bilingual profile editor, per-run key entry and clearing, explicit sharing prompts, text-only turns
  and a short test. Restored chats and forks require fresh permission. Demo mode never calls a model.
- Reserve daily calls and estimated costs across chats and processes. Include API turns in chat budgets
  and display sub-cent amounts. Stop waiting on cancelled API requests even during blocked socket reads.

### Security and recovery (0.6.2 development work included in 0.8.0)

- Require separate per-run proofs for static assets and private API requests. Verify the running instance
  and mode before reopening it. Bound HTTP handlers and input time, and reject ambiguous request lengths.
- Validate project-supplied histories, reset saved queues, enforce attachment boundaries across prompts,
  forks and downloads, reject linked files, and harden standalone HTML exports.
- Bind work permissions to a private Git worktree record. Show the complete comparison before acceptance,
  reject stale decisions and retain unfinished work on errors. Remove only registered worktrees through Git.
- Simulate all participants in demo mode. Use stdin for prompts and pause legacy argument-based commands
  until the owner switches them. Narrow Claude's tool permissions and Git rules.
- Reserve calls across seats and chats, including summaries and test calls. Enforce the budget before a
  new round and preserve pending decisions when work cannot start.
- Keep web downloads outside room locks. Enforce a common deadline and skip intermediate redirect bodies.
- Move drafts to authenticated portable storage, keep pending files separate per chat or project and
  prevent late file reads or network responses from crossing those boundaries.

## 0.6.1 — 2026-12-13

Security review fixes:

- **Run key.** Other users of the same computer can reach `127.0.0.1` too, and the API can add a CLI command —
  i.e. run programs as you. Each run now makes a random key; the launcher hands it to the browser through a
  local file (never on a command line), the browser keeps it in an HttpOnly, SameSite=Strict cookie, and every
  request without it is refused. After a restart the page asks to be opened from the launcher again.
- **Windows batch files.** A CLI installed as a `.cmd`/`.bat` shim (as npm does) is started through `cmd.exe`,
  which could run commands hidden in an argument (`&`, `|`, `%VAR%`, quotes) — e.g. a prompt passed as an
  argument to another CLI, or a GitHub issue title written by a model. Arguments to batch files are now checked
  and refused if cmd.exe could split them; prompts sent through stdin are unaffected.
- **DNS rebinding in web-page attachments.** The address was checked, then resolved again to connect. Now every
  connection (also after redirects) goes only to an address that passed the check; proxies are not used.
- Files inside `.git` (where remote URLs may hold credentials) cannot be attached.
- Session ids read from CLI output are checked before they are used on a command line.
- An unknown charset of a fetched page no longer fails the request.
- Work mode: changes become ready for keep / apply / drop only after the reply with the diff is in the chat
  (before, there was a short moment when they could be applied unseen).

## 0.6.0 — 2026-12-13

- **Work mode** (optional, off by default): Claude or Codex make the agreed changes on a new branch in a separate
  `git worktree` outside the project (Claude: `Edit Write` without a shell; Codex: `workspace-write` sandbox). The
  user keeps the branch, applies the changes to the working folder (`git apply`, all or nothing) or drops them.
  Nothing is pushed. Settings key `work_mode`; `chat.json` field `work`; message kind `work`.
- Summary, verdict and work turns in *Ask all* now see every participant's answer.

## 0.5.0 — 2026-12-13

- **Discuss changes**: pick uncommitted changes, a branch or a commit range; commits, changed files and the diff
  go to the participants as `changes.diff`. The chat folder is left out of diffs.
- **What changed since**: when a chat continues, the commits made since it last ran are shown to everyone.
- **Roles and templates**: a role per seat (critic, architect, tester, pragmatist, security or your own text); the
  same CLI can sit twice (`claude~2`) with its own session, model and role. Topic templates set topic, mode and
  roles.
- **Arbiter verdict** by any available model, also one outside the chat (`verdict.md`).
- **Tasks from the summary**: the order of work as `PLAN.md` (never overwritten without asking) or GitHub issues
  through `gh`, after confirmation.
- **Budget per chat** in tokens and/or dollars; spend shown in the chat list and the panel; the chat pauses when
  it is spent.
- **Context reset**: past `context_reset` (80 %) of a participant's window, its next turn starts a fresh session
  with the whole chat.
- **Fork** a chat from any message; **rename**; **delete** moves the chat to `.tablerond/.trash/`; **HTML export**.
- **Project files** as attachments, from a filterable list of the project.
- **Notifications**: a notification and a beep when a chat waits for you while the tab is hidden.
- **Sessions for other CLIs**: resume arguments with `{session}` and the JSON field holding the session id.
- Architecture: the server is the package `tablerond/` (config, i18n, registry, procs, usage, clis, repo,
  attachments, runners, chat, outputs, room, server), started by `run.py`; HTTP routes are tables; the page is
  split into `i18n.js`, `app.js` and `features.js`.
- `chat.json` format 3: `roles`, `budget`, `spent`, `reset`, `git_head`, `forked_from`; message kind `verdict`,
  attachment `path`. Format 2 files load as before.

## 0.4.0 — 2026-12-13

- Renamed to **Tablerond** (a round table for AI agents): `tablerond.py`, `Start-Tablerond.*`, chat folder
  `.tablerond/`, `TABLEROND_HOME`.
- Modes: *discussion*, *blind round* (independent answers first, then discussion), *ask all* (every message
  answered by each participant independently). Independent answers run in parallel.
- Live replies: the text as it is written and what the participant reads or runs (Claude partial messages,
  Codex `--json` events).
- Summary on request or when everyone writes `AGREED`; saved to `summary.md`. Pause when everyone writes `PASS`.
- Decisions bar (lines `DECISION:`), pinned messages, quote into the reply, `@name` addressing, **Answer now**,
  **Answer again** (the old reply is marked replaced).
- Economy: brief replies, daily call limit per participant (`data/usage.json`).
- Attachments: text files, images (Claude reads the file, Codex gets `--image`), web pages fetched from public
  addresses only. Web search per chat (Claude `WebSearch WebFetch`, Codex `--search`).
- Search across chats, export as Markdown or JSON, drafts kept in the browser.
- Other CLIs as participants (command, stdin or argument, text or JSON answer, model flag), a Gemini preset and
  a **Test** button; a chat can have one to many participants.
- First-run privacy notice.
- `chat.json` format 2: `members`, `mode`, `phase`, `web`, `brief`, `queue`, `pins`; messages may carry `kind`,
  `attachments`, `addressed`, `superseded`. Chats saved by 0.3 in `.cc-chat/` are no longer listed.

## 0.3.0 — 2026-12-13

- Projects: add folders on the page (native dialog or path); chats are grouped under their project.
- Chat materials are stored inside the project, in `.tablerond/<chat>/` (`chat.json`, `transcript.md`).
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
