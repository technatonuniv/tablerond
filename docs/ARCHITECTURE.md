# Architecture

A Python package, `tablerond/` (standard library only), started by `run.py`, and a static page in `web/`
(vanilla JS, no build step, nothing loaded from the internet).

```
Browser ──HTTP 127.0.0.1──► server ──► Room ──► Chat (turn thread) ──► runners → CLI processes or direct API requests
                              │          │          │                   (one or several at once)
                              │          │          └─► <project>/.tablerond/<chat>/chat.json, transcript.md,
                              │          │              summary.md, verdict.md, attachments/
                              │          └─► data/settings.json (projects, defaults, other CLIs, limits)
                              └─► clis (discovery, sign-in) · usage (context, plan limits, data/usage.json)
```

## Modules

Lower-level modules do not import the application layer. The runner imports Chat only for type checking or a self-test.

| Module | What it holds |
| --- | --- |
| `safeio` | Portable path checks, bounded reads, exclusive creation, atomic writes and OS file locks. |
| `config` | Version, paths, defaults, live settings and JSON persistence. |
| `history` | Validate project-supplied chat files before display, search or resumption. Shared JSON checks in `safeio` reject invalid Unicode and non-finite numbers on load and on HTTP writes. |
| `drafts` | Private text drafts and recovery of conflicting legacy browser drafts. |
| `languages` | Allowlisted locale tags, OS language matching, language packs and guide files. |
| `i18n` | Texts the server writes (`TEXT`), rules for participants (`RULES`), prompt notes (`EXTRA`), `ROLES`, marks (`AGREED`, `PASS`, `DECISION`, the user-question mark). |
| `registry` | Built-in and custom CLIs, API profiles, participant names, defaults and seats. |
| `network` | Bounded DNS, public address checks, pinned sockets, verified TLS and timeouts. |
| `catalog` | Fixed provider endpoints, protocol selection and resource and model validation. |
| `providers` | Private registry, per-process credential map, cross-process reservations and settlement. |
| `key_store` | User-scoped DPAPI and native Keychain or Secret Service operations. |
| `api_access` | Project identity, sharing rules, content filters and exact one-use reviews. |
| `api_client` | Text request encoding, direct HTTP transport, cancellation and response decoding. |
| `api_runner` | Connects an API turn to the chat budget, usage, daily limits and localized errors. |
| `procs` | `run` (a CLI as a child process, live output, timeout, stop) and `kill_tree`; `SEAT`, the seat a call is made for. |
| `usage` | Context and plan limits (Claude stream, Codex session files), daily call counts. |
| `cli_paths` | OS-specific discovery, absolute executable paths and validation of manual selections. |
| `clis` | Finding the CLIs, their models and efforts, sign-in state and sign-in. |
| `cli_versions` | Product identification, local executable identity and SemVer ordering. |
| `cli_updates` | Fixed release sources, opt-in checks, portable cache and notifications. |
| `repo` | Read-only Git and file access: changes to discuss, commits since a chat ran, project files. |
| `attachments` | Text, image, project-file and web-page attachments, with size and address checks. |
| `runners` | `ask_claude`, `ask_codex`, `ask_generic`, `demo_agent`, `test_agent`; `AGENTS` is the extension point. |
| `chat` | `Chat`: state, turn loop, prompts, owner controls, budget, context reset. |
| `work` | Optional work mode: worktree on a new branch, diff, keep / apply / drop. |
| `team_policy` | Immutable Team policies, preflight and independent reviewer eligibility. |
| `team_authority` | Roster, reporting lines, assignment chains and scoped temporary tool grants. |
| `team_context` | Structured instruction precedence, versioned skill references and meeting visibility. |
| `team_meter` | Run-local reservations, settlement, elapsed time and stop conditions. |
| `team_review` | Candidate evidence, review rounds, findings, waivers and owner acceptance. |
| `team_protocol`, `api_tools` | Strict participant envelopes, native function declarations and response validation. |
| `team_probe` | Explicit three-step capability checks with synthetic input and versioned evidence. |
| `team_actions`, `team_commands` | Owner intent previews, management requests, replay receipts and scope checks. |
| `team_mandate`, `team_resources` | Assignment grants, skills, inherited constraints, admission and completion reserves. |
| `team_operations` | Writer conflicts, nested tool permissions, exception consumption and job accounting. |
| `team_tools`, `team_session` | In-memory snapshots, tool plans, turn binding, approvals and receipts. |
| `team_run` | Serialized simulation of assignments, holds, dispatches and management decisions. |
| `team_demo` | Two fixed demo scenarios with explicit decision points. |
| `team_store` | Versioned portable team records, integrity checks, controller leases and short transactions. |
| `team_inputs` | Validated selection of saved decisions and text attachments. |
| `team_connections` | Connection cards, scoped project input snapshots, API reservation and settlement. |
| `team_reports` | Supervised reporting tree, dependencies, prompt construction, response schemas and delivery gates. |
| `team_service` | Owner previews, single-use tickets, report dispatch workers and recovery. |
| `team_scheduler`, `team_management` | Limited parallel waves, deadlines, dependencies, holds and owner amendments. |
| `team_memory`, `team_archive`, `team_continuity` | Scoped evidence, checkpoints, verification, migration and reconstruction. |
| `team_analytics`, `team_learning` | Usage, forecast ranges, matched workloads, scheduling and opt-in profile choices. |
| `workspaces`, `workspace_store` | Registration, controller checks, private manifests, journal and recovery. |
| `workspace_files`, `workspace_git` | Exact file sets, verified publication and worktree plumbing. |
| `workspace_tools`, `workspace_jobs` | Shared local executor, protected checks and retained ZIPs. |
| `workspace_turns`, `workspace_review` | Metered proposals, owner comparison, Team submission and transfer. |
| `workspace_merge` | Ordered reconstruction and integration of selected versions. |
| `outputs` | Tasks from a summary (`PLAN.md`, GitHub issues), HTML export. |
| `library_schema` | Versioned SQLite schema of the chat library, migrations with a recovery copy, startup reconciliation. |
| `library_writer` | Single writer thread: priority queue with per-object order, reserves, batching, idempotency, halt on storage failure. |
| `library_store` | Catalogue location, writer ownership lock, read-only views, short read transactions, verified backups. |
| `library_sources` | Adapter contract: capabilities with reasons, source projects, chats, messages, relations and discovery results. |
| `library_native` | Read-only adapter for Tablerond project chats through the existing history validation. |
| `library_sync` | Connect, preview, confirm, refresh, mark missing, hide, disconnect and stream or read a timeline. |
| `library_files` | Bounded streaming of plain and Zstandard JSON Lines, deferred partial tails, read-only SQLite, time parsing. |
| `library_codex` | Codex adapter: home resolution, state catalogue, sessions and archives, identity by `session_meta`, visible decoding. |
| `library_claude` | Claude Code adapter: sessions and sub-agents, project from recorded `cwd`, branches by `parentUuid`, lineage from `derived-from`. |
| `library_gemini` | Gemini CLI adapter (JSONL rebuild with `$patch`, `$rewindTo`, `$set`; project hash confirmed only by a known root) and Gemini Apps Takeout import (JSON or inert HTML, stable record identity). |
| `library_antigravity` | Antigravity adapter per profile: `agy conversations list`, workspace cache, legacy records as metadata, owner-linked transcripts with an explicit speaker mapping. |
| `library_projects` | Logical projects across sources: owner mapping → same source project → root match by canonical path and volume/file identity; weaker matches (unverified path, Git worktree, repository name) as suggestions; merge, owner mapping, revalidation and bulk remapping of portable roots. |
| `library_organize` | Local organization (By project only): folders, move and reorder, local names, pin, archive, Trash and Empty Trash with suppression, remove folder (lift or trash), Reset to source layout, owner links, cycle breaking, and the undo journal. |
| `library_tree` | Paged tree reads for By project and By source, the special lists, `locate` for a selection across views, and Details. |
| `library_search` | Fragments with original ranges and normalized keys, FTS5 word and trigram tables (created when the build has FTS5), literal Unicode scan, the optional `Embedder` interface with versioned vector spaces, RRF hybrid ranking, filters, coverage. |
| `library_graph` | Knowledge graph: system facts mirrored from the catalogue, owner nodes and edges with history, AI suggestions with evidence and a review queue, decision and verification states, bounded neighbourhoods, paths and the decision report. |
| `library_context` | Context selection: retrieval plus eligible graph links, grouped and quoted with origins, budget fitting, per-recipient packets, approval bound to content and revisions, recheck, disclosure receipts. |
| `library_versions` | Retained copies: message storage, copy revisions and message history, so a revised copy (a mirror refresh, a restored revision) keeps every earlier version; copied file bytes move with their message. |
| `library_blobs` | Content-addressed file bytes (`blobs/sha256/<2>/<digest>`) with reference counts, verified before publication. |
| `library_exchange` | Export scope freezing (counts, switches, digest) and collection into one bundle; audience presets and per-export replacements. |
| `library_export` | HTML, Markdown and JSON renderers, ZIP with an index, never-overwriting saves verified on disk, receipts. |
| `library_archive` | Portable archive `tablerond.chat-library` v1: ZIP64 writing with a manifest, full inspection into staging, restore with project mapping and conflict choices, repeat detection and rollback. |
| `library_crypto` | Password protection container `TRLIBENC` v1 (scrypt, AES-256-GCM blocks with counter and final flag) over an optional reviewed backend; refuses without it. |
| `library_continue` | Continuation packets bound to conversation and copy revisions: labelled rendering, size, offline outline, Continue in Tablerond and Team input. |
| `packages` | Optional components from the pinned allowlist: status, HTTPS download with resume and Stop, SHA-256 checks, unpacking into `data/packages/`, activation on `sys.path`, rollback and removal. |
| `optional_lock` | Generated pins (version, file, size, SHA-256, URL) per platform for `encryption`, `desktop` and `semantic`; `tools/lock_optional.py` rewrites it. |
| `semantic` | multilingual-e5-small on ONNX Runtime: a Unigram tokenizer read from `tokenizer.json`, mean pooling, unit vectors; loaded only when the component is installed. |
| `library_service` | HTTP handlers for the library: lazy catalogue, adapters from connection options, background jobs, tokens for frozen selections, previews and packets. |
| `library_open` | Open in Codex, Claude Code, Antigravity, Gemini CLI or Gemini Apps: capability probes, original / branch / context, terminal launch with a manual fallback, approved first send and the launch journal. |
| `room` | `Room`: projects, saved and running chats, search, fork, rename, delete. |
| `server` | HTTP: the page, `routes()` (tables of GET and POST handlers), security checks. |
| `access` | The run key: generated, stored for the launcher, checked on every request. |
| `__main__` | Command line. |
| `desktop_core` | The window's base: `Backend` calls the HTTP handlers in process with JSON copies, `Requests` runs them on a bounded pool and drops stale answers per view slot, `ChangeWatcher` follows room changes, `Text` reads the locale packs, icons and colours shared with the page. |
| `desktop_widgets` | Shared Qt pieces: sections and documents, dialogs, Markdown views without HTML, folds, meters, job progress, cards and start-side borders for right-to-left languages. |
| `desktop_app` | `MainWindow`: navigator dock with section tabs, documents in tabs with split view and separate windows, Details dock, menus, zoom, theme, language, tray, notifications, single instance per data folder, saved layout and quitting with running work. |
| `desktop_chats`, `desktop_chat_tools` | Chats: project tree, the chat view, composer, controls, message actions, new chat, attachments, search, export, tasks, Git, work-mode review and API consent. |
| `desktop_participants`, `desktop_settings` | Participants (CLIs, sign-in, paths, limits, release checks, API providers, keys and access) and the settings pages in priority order. |
| `desktop_library`, `desktop_library_dialogs` | The Library tab: sources, navigator tree, search, Details, organization, Trash, export, archives, Continue in Tablerond, Open in and optional components. |
| `desktop_teams`, `desktop_team_tools`, `desktop_team_controls`, `desktop_team_records` | Teams: the list, setup and preflight, the live team view, seats, meetings, reports, owner decisions, batches, amendments, policy, insights, inbox, memory, archives and encrypted backups in the page's format, and the demo simulation. |
| `desktop_copies` | Working copies of a chat or team: setup, manual and model turns, review, repeat, inspection, merge and artifact download. |

The page loads `web/i18n.js` (locale loading and formatting), `web/session.js` (authentication, transfers and drafts),
`web/app.js` (core views and polling), `web/features.js` (dialogs and tools) and `web/providers.js`
(API profiles, controls and consent), plus `web/guide.js` (chapter navigation and folded settings) and `web/app.css`.
`web/library.js` renders the Library tab. `web/teams.js` renders Teams. `web/workspaces.js` handles working copies. `web/updates.js` renders release checks.
`web/team-controls.js` handles batches and amendments. `web/team-governance.js` edits the mandate and owner decisions.
`web/team-insights.js` renders local reports
and `web/team-records.js` handles memory, archive selection and browser encryption.
These are deferred scripts in a shared scope. The page starts on `DOMContentLoaded`.

The desktop window (`desktop_*`, Qt through the optional PySide6 component) is the second client of the same
handlers. `python run.py` starts it when the component can be imported and `--browser` keeps the page. It
opens no port: `desktop_core.Backend` calls `server.routes()` in process with JSON copies, so the validation,
policy and evidence are the ones the page gets. Long calls run on a worker pool. Each answer comes back
on the GUI thread and is dropped when a newer request for the same view slot has started. Text from chats
and files is shown as plain labels or Markdown with HTML switched off. Every action of the page has its
native form (`docs/PARITY.md`). The window's own labels are the `desktop` group of the locale packs. Tests
drive the window offscreen with stand-in participants (`tests/test_desktop*.py`) and skip without PySide6.

## Localization

The allowlist in `languages.py` maps 17 languages to 18 BCP 47 tags. Chinese has simplified and traditional
variants. The UI loads one authenticated `web/locales/<tag>.json` bundle and sets the document language and
direction. Each pack holds translated UI strings, server text, control markers, the Library, Teams and
team-simulation labels and the desktop window's own labels (`languages.GROUPS`); every pack has the same keys. The ten chapters in
`guides/<tag>.md` are also readable offline. Both routes restrict filenames to the allowlist. Arabic and
Hebrew mirror the layout. Code and paths retain their direction. A chat's saved language controls its
responses, protocol markers, task heading and exported HTML independently of the current UI.

Model instructions use stable English templates with explicit target language and localized markers for
new languages. The original Russian prompt remains available. Diagnostics supplied by external tools,
older chat text and user-defined names retain their original wording. Test catalog parity, placeholders,
guide headings and round trips with `tests/test_languages.py` and `tests/test_web.cjs`.

## Storage

- **Settings** — `data/settings.json` next to `run.py` (portable), or `$TABLEROND_HOME`, or `--data`.
  Keys: `port`, `max_run`, `turn_timeout_minutes`, `context_reset` (share of the context window, default 0.8), `work_mode` (default false), `chat_dir`, `first`, `mode`, `members`, `web`, `brief`,
  `projects` (paths), `claude`/`codex` (`exe`, `model`, `effort`), `custom_agents` (other CLIs),
  `custom_defaults` (their model/effort), `daily_limits` (`{agent: calls}`). Written atomically.
- **Usage** — `data/usage.json` holds today's calls per CLI. A thread lock and a stable sibling file lock
  serialize checks and reservations before dispatch. Multiple ports using one data folder share the counter.
- **API participants** — `data/api.json` holds validated settings, access rules, counters and optional protected tickets.
  `api.lock` protects updates. The in-memory key map is separate from application settings and chat data.
- **Drafts** — `data/drafts.json` stores text per chat and per new-project form. Only authenticated requests
  can load or modify it. Legacy localStorage values are removed after the server confirms the migration.
  A conflict preserves the older text in a separate `draft-recovered-<digest>.json` file.
- **File boundaries** — the selected project and data roots are trust anchors. Reject links, reparse points,
  hard-linked files and non-regular objects. Writes use exclusive creation or a new private sibling and atomic
  replacement. POSIX uses checked directory descriptors for reads, writes and subdirectory creation.
  Windows holds handles without delete sharing from the selected root through the parent directory.
  Protect the installation and data folder from other users, including through Windows ACLs.
- **Continuations** — `data/continuations/` stores the SHA-256 digest of each locally saved chat revision.
  The lookup key binds both directory identities and demo mode. A missing or mismatched record resets
  sessions, seen offsets and web access. Restored system entries display their original text and stay
  out of prompts. Local error messages and system attachments always stay out of participant context.
  The JSON export resets session references, offsets, web access and queued actions.
- **Chats** — inside each project: `<project>/<chat_dir>/<YYYYMMDD-HHMMSS[-n]>/`.
  - `chat.json` — the full state, written atomically after every change:

    | Field | Meaning |
    | --- | --- |
    | `format` | `4` for newly created files. Older histories remain readable. |
    | `work` | Work mode state. The private registry supplies ownership. |
    | `id`, `title`, `created`, `updated` | Folder name, first line of the topic, epoch seconds. |
    | `lang` | Allowlisted discussion language tag. |
    | `members` | CLI or API profile IDs in speaking order, with optional seat suffixes `~2`…`~9`. |
| `roles` | `{seat: preset id or own text}`; presets: `critic`, `architect`, `tester`, `pragmatist`, `security`. |
    | `mode`, `phase` | `discuss`, `blind` or `ask`; a blind chat is in phase `blind` until its first round ends. |
    | `first`, `next` | Who started, who speaks next in a discussion. |
    | `max_run` | Replies in a row before auto-pause. |
    | `web`, `brief` | Web search allowed; brief replies asked for. |
    | `agents` | `{id: {model, effort}}`; empty value = the CLI default. |
    | `sessions` | Per seat: Claude `session_id`, Codex `thread_id`, or the session of another CLI. Continuation requires a local match. |
    | `seen` | How many messages each participant has already seen. |
    | `usage` | Last context use per participant: `{model, used, window, cost}`. |
    | `queue` | Owner-requested `turn` and `redo` items. Pending actions are never replayed from disk. |
    | `pins` | Pinned message ids. |
| `budget`, `spent` | `{tokens, usd}` (0 = no limit); spent so far, also `by` seat. |
| `reset` | Seats whose next turn starts a fresh session (context nearly full). |
| `git_head` | Project commit when the chat last ran: commits since then are announced. |
| `forked_from` | `{chat, id}` for a fork. |
    | `messages` | `{id, who, text, t}`; `who` is `owner`, `system` or a participant id. Optional: `key`/`args` (system messages, shown in the page's language), `kind` (`summary`, `verdict`, `blind`, `answer`), `attachments` (`{name, kind, file, size, url?, path?}`), `addressed` (ids from `@name`), `superseded` (replaced by **Answer again**). |

  - `transcript.md` — the same feed for reading; `summary.md`, `verdict.md` — the latest ones; `attachments/`.
  - Deleted chats move to `<chat_dir>/.trash/`; folders starting with a dot are never listed.

## Library catalogue

The 0.11.0 chat library ([specification](CHAT_EXCHANGE.md)) keeps its catalogue in
`<data>/library/live/catalog.sqlite`, or `library/demo/` in demo mode. Native project chats and vendor
stores remain authoritative for their history. The catalogue owns placement, mappings, retained snapshots,
revisions, receipts, cursors and job state. Indexes derived from it can be rebuilt.

- **Ownership.** One process writes a catalogue. It holds `writer.lock` through the same OS lock as other
  data files, and the system releases it if the process dies. A second writable open fails with `Busy`.
  The caller may then open an explicit read-only view. A read-only view refuses an outdated or newer schema.
- **Writer.** A single thread owns the WAL connection with `synchronous=FULL` and foreign keys. Operations
  are short functions over that connection. They never wait on the network, scan files or compute
  embeddings inside the transaction. Priorities are critical, high, normal and background. They order
  ready operations only. Operations with the same key run in submission order. An urgent operation lifts
  the one ahead of it. A ready operation waiting longer than `max_wait` goes next, but never ahead of critical
  work. Part of the queue is reserved for critical submissions. Background producers are throttled
  first. Critical and high writes commit one at a time. Normal and background writes are batched under a
  time cap, each in its own savepoint, so one failure does not undo its neighbours. An `idem` key stores
  the first result in `receipts` in the same transaction, and a retry returns it. A storage failure (disk
  full, read-only media, removed volume) halts the writer. Queued operations fail with `WriterHalted`.
  Committed data stays readable, and no replacement database is created elsewhere.
- **Readers.** Each thread uses its own `mode=ro`, `query_only` connection in short transactions.
- **Migrations.** `PRAGMA user_version` counts applied scripts. A populated catalogue is copied to
  `recovery/` before a migration. Each script runs in one transaction, so a failure leaves the previous
  version readable. A newer schema is refused.
- **Startup.** Running jobs that declared themselves resumable return to the queue. Others become
  `unknown`. Nothing paid or irreversible is replayed from a queued entry.
- **Sources.** An adapter reports capabilities, then discovers projects, chats and relations on an owner
  action. Discovery reads only and never writes to the source. Unreadable chats stay as `unavailable`
  entries with a reason. `preview` compares a discovery with the catalogue and changes nothing.
  `apply` commits the projects the owner selected, then each chat as its own unit, then the links.
  A cancel or a failed chat keeps every committed unit. Later refreshes use the stored selection. New
  projects join only after an explicit subscription to all. Absence marks a chat missing only after a
  complete scan of its project. A retained copy is never demoted or erased. Hiding records a suppression
  so a refresh does not bring the chat back. A link to a parent outside the selection stays
  `unresolved`. It is reattached only by exact identity.
- **Retention.** `index` keeps keys, locators, revisions and display metadata and streams text from the
  connected source. `snapshot` also stores visible messages and attachment descriptors at the first
  import. File bytes are copied only when the owner includes them. A versioned mirror is still planned.
- **Backup.** `backup` writes a consistent copy and a manifest with SHA-256 into a new folder, then verifies
  it. `verify_backup` checks the manifest, hashes, schema and SQLite integrity without changing anything.

### Organization and views

Two layouts share one set of conversation IDs. The source layout is what discovery recorded: source folders
(`folders.origin = 'source'`, `parent_id`, `project_id`), `placements` rows with `view = 'source'`, original
titles and the source project of each conversation (`conversations.source_project`). The By project layout is
derived from it by the views `local_folders` and `local_chats`: a folder the owner moved has `moved = 1` with
`local_parent_id`/`local_project_id`; a conversation the owner moved has a `placements` row with
`view = 'local'` and its logical `project_id`; local names live in `local_title`/`local_name`. A refresh only
updates the source columns, so manual choices persist, and Reset to source layout clears the local ones.

`structural_local` and `structural_source` pick one structural parent per conversation (agent, fork,
continuation, derivation; a confirmed owner link first in By project). A conversation is listed under that
parent unless the owner placed it elsewhere; other relations are references. Cycles in source evidence are
broken after each sync by marking the newest relation unresolved, which lists it under Needs attention.

Every organization action is one write that records the organization columns it changed in `undo_log`;
undo restores those columns only (or removes rows the action created) with foreign keys deferred to commit.
Empty Trash is the only removal: it deletes catalogue entries, suppresses their source keys and never touches
an external conversation. All tree walks (subtrees, `locate`, cycle checks) are iterative, and counts over a
folder subtree use a recursive CTE, so nesting depth is unlimited.

### Search

`fragments` holds each indexed passage: conversation, message, sequence, role, author, time and the character
range in the message. The text is stored once: a passage of a retained copy is read from its stored message
(`tr_slice`), and only a passage without a stored message (a source indexed in place, a title) keeps its own
`body`. The search key is the passage under NFKC and case folding (`tr_norm`), computed when indexing and
when confirming a match, never stored. The fragment digest is 16 bytes of SHA-256 over that key. Segmentation follows
paragraphs and keeps code fences whole; long blocks are split with a bounded overlap. `index_state` records
the content revision each conversation was indexed at; search only returns fragments whose revision equals
the current one (the source revision for a chat indexed in place, `copy` for a retained copy), so a changed
source hides stale hits before the background reindex runs.

Chats without a current text index (a source read in place without the owner's opt-in) are matched
by the catalogue title only, marked `title`, and never by message text.

The full-text tables are derived data outside the versioned migrations: `library_search.ensure` probes the
SQLite build and creates contentless FTS5 tables, which hold the index only: `fragments_words` (unicode61,
diacritics removed, with positions for phrases and bm25) and `fragments_grams` (trigrams without positions,
`detail=none`, about a quarter of the size). A substring query asks the trigram table for fragments that
contain all of its trigrams (at most 16, spread over the term) and confirms each candidate with `instr`
over the normalized passage, so a candidate made of the right trigrams in the wrong order never matches.
With SQLite 3.43 or later (`contentless_delete`) a removed fragment leaves the index through a trigger. An
older build cannot delete from a contentless table: its entries stay as orphans that can never match,
because fragment identities are `AUTOINCREMENT` and never reused, and `compact` rebuilds both tables after
an index pass once orphans outnumber half of the live fragments. A build without FTS5 answers every query
with the literal scan. Every query term must match: a word term as a whole word or a substring, other terms
(paths, code, scripts without spaces, phrases) as confirmed trigram substrings, and terms shorter than three
characters by a literal scan. A query of whole words scores a window of the newest 20,000 whole-word
matches with bm25 and joins and filters only that window, growing it while filters reject too many; when
the window was cut short the result says so and suggests narrowing, so a word found in most of the
library costs a bounded amount instead of a score for every passage.
The word rank (bm25) comes from one full-text pass materialized for the query and joined by row id; a
per-row rank subquery would repeat the whole match for every hit and is quadratic for common words.

Message text in a retained copy is stored as plain text below 512 bytes and as a zlib BLOB above it when that
saves at least a tenth (`pack_text`, `unpack_text`; zlib is in every Python build). Opening a retained copy
reads one page of messages from the catalogue (`copy_page`), never the whole transcript. The writer keeps
the WAL to 64 MiB after a checkpoint (`journal_size_limit`), and every index pass ends with a truncating
checkpoint on its own short connection, so a large import does not leave a large journal behind.

Large transcripts are streamed. A connector yields messages as it reads them (the Codex decoder holds
records only until the first dialog response decides which copy of a turn is authoritative). Before a
write, `library_versions.Prepared` digests and packs a timeline into a `Spool`: up to 16 MiB in memory,
then a temporary `marshal` file in `spool/` of the library folder, removed on close and on the next open
after a crash. The write stays one transaction. Indexing reads a copy in pages of 256 messages
(`library_sync.stream`) and spools its passages the same way. A conversation with more passages than one
batch is replaced in background transactions of about a quarter of a second each (`INDEX_SLICE`), so the
owner's own writes wait at most that long: its `index_state` is removed first and written last,
so search leaves it out until the new index is complete and an interrupted pass starts over.

Library jobs (`LibraryService._job`) each get their own `JobStop`: Stop sets it, closing the service
sets every one, and readers that only pass `check(cancel)` per item still publish a count through it.

Meaning comes from an optional `Embedder` (model, version, tokenizer, dimension, normalization). The
configuration and segmentation rules name a vector space; vectors are cached by content digest within a
space, and only a space with a vector for every fragment is published and queried. Hybrid ranking fuses
the text and meaning lists by reciprocal rank fusion (k = 60), promotes fragments that contain every
code-like term literally, shows an identical passage once and at most three passages per conversation.
Access filters (Trash, excluded, disconnected sources without a copy, stale revisions) and the owner's
filters are part of every query before ranking.

### Knowledge graph and context selection

`nodes`, `edges` (indexed by source and target), `evidence` and `graph_history` hold project memory. Edge
origin (`system`, `owner`, `suggested`) is independent of decision state. `sync_catalogue` mirrors
containment, lineage and models as system facts; a fact that stops holding gets `valid_to` instead of being
rewritten, and reopens if it holds again. Owner changes record the previous version in `graph_history`.
A suggestion needs supporting passages and the producing model; it waits in a review queue and, once
rejected, is not proposed again from the same evidence (`basis` digest). Accepting creates a separate owner
edge with copied evidence. Folder containment is kept acyclic; other relations may cycle, so every
traversal is breadth-first with a visited set and limits.

A context selection (`selections`) is built from search passages and the project's decisions, grouped and
quoted with its origin or an explicit uncertainty. Superseded decisions are historical, disputed or
contradicted ones are conflicts, suggestions never contribute. Approval stores the digest of the exact
packets, recipients and budget plus the revision of every quoted source and node; `disclose` rechecks them
and access immediately before recording a `disclosures` receipt, and blocks with the differences otherwise.

### Export, archive and restore

Every export starts with `library_exchange.freeze`: the scope becomes a fixed list of conversations and
message ranges with counts, skipped items and reasons, and a digest. `collect` refuses a selection whose
digest no longer matches, materializes each conversation through `library_sync.timeline` (copy or live
source), lists every gap, and applies the audience preset and text replacements to the bundle only.

Readable exports (`library_export`) are self-contained: HTML escapes all text, uses inline style and a
restrictive Content-Security-Policy, and loads nothing remote. A save picks a free name with an exclusive
create, re-reads the file and reports its SHA-256.

The portable archive keeps the layout of the specification. `inspect` streams each member into
`library/<mode>/staging/<id>/` under an internal name while checking its declared size and SHA-256, after
rejecting unsafe names, links, encrypted members, excessive expansion and insufficient space; then it
checks records, references and folder cycles and compares portable IDs and versions with the library.
`restore` publishes in units through the writer: projects and folders, then each chat (added, skipped as
unchanged, kept local, kept both, or added as a new copy revision), then relations and knowledge, and
records what it created in `restores`. The same archive restored again adds nothing; rollback removes only
objects whose revision is unchanged and that no owner relation references. Restored chats belong to one
disconnected `archive` connection and are inert history.

A connection keeps an index, a fixed snapshot or a mirror. A mirror re-reads a conversation whose source
revision changed and stores it with `library_versions.add_revision`; when the source disappears the mirror
stays readable with all its versions. `library_sync.keep_copy` promotes an indexed entry to a copy (same
identity) or switches snapshot and mirror; `drop_copy` is an explicit owner action bound to the reviewed
copy digest and refused while the source cannot be read. `copy_files` asks the connector's optional
`open_attachment` for each included file and stores the bytes in `library_blobs`. Startup reconciliation
marks an interrupted first send as unknown and removes stale staging.

`copy_revisions` and `message_history` give every retained copy a version history; the text index treats
`copy:<revision>` as the content revision of a copy. `library_crypto` defines the protected container; the
AES-GCM primitive is loaded from the reviewed optional package, and without it protection is refused rather
than skipped.

### Continue and Open in

`library_continue.packet` turns a frozen selection into an ordered packet: threads with their exact
messages and revisions (`<catalogue revision>:<copy revision>`), chosen decisions, open issues, the
owner's brief and next request, all covered by one digest. `verify` lists the conversations that changed
since review; every consumer refuses a changed packet. `Room.continue_from` creates a paused chat whose
first messages have `who: "history"` with the original speaker in `history.author`: they render as
labelled reference material, can never be redone or become participants, and the chat starts with no
sessions, web access, queue or grants. The native adapter reports such a chat as `derived_from` each
library conversation it quotes, and sync resolves that link by the library ID. Team input snapshots the
rendered packet as one `derived` item.

`library_open` probes the installed client's help text for resume, fork and structured output, offers
the three results with reasons, and builds argument lists from validated IDs only. A context launch
writes the packet to `library/<mode>/packets/` for the owner to paste; a first request is made only with
an approval bound to the packet digest, through a text-only command with the packet on stdin, and the
returned conversation ID must be verified before it is opened. `launches` records each step; a launch
that sent or may have sent is never sent again and must be reconciled.

Optional components (`packages`) are installed only on the owner's action: the Library page lists each
with its purpose, licenses and download size, and offers it where a feature needs it (a password for an
archive, search by meaning). `fetch` downloads the pinned files over HTTPS into `data/packages/downloads/`
with resume and Stop, verifies size and SHA-256, unpacks the wheels into a private staging folder and
publishes it by rename as `<group>/<lock digest>/`; `active.json` names the active and previous versions,
so `rollback` returns to the last working one. `activate` runs at startup and after an install, adding the
active folders to `sys.path`; a component not imported yet works at once, a replaced one after a restart.
An offline machine installs the same files from a folder (`--install-component NAME FOLDER`). The semantic
component brings ONNX Runtime and NumPy; `semantic.E5` reads the model's own tokenizer description, so no
tokenizer package is needed, and the index job builds vectors after text indexing.

`library_service` is the only bridge between HTTP and the library. It opens the catalogue lazily, builds
adapters from the stored connection options, runs sync, refresh and indexing as background jobs, and keeps
frozen selections, previews and packets behind short-lived tokens so the page never sends back a scope it
could have changed. Every handler turns library errors into 400 answers; nothing here reads a source
without the owner's action. The page side is `web/library.js` (the Library tab: views, special lists,
the tree, Details, search, connections, export, restore, Continue in Tablerond and Open in).

## Chat — one discussion

In memory: `paused`, `stopped`, `busy` (who is answering — a list), `live` (`{who: {text, activity, t, kind}}`
while answering), `run` (replies in a row without the user), `passes`, `procs` (running CLIs by participant),
`summary_by`, `verdict_by`. Status for the page: `busy`, `running`, `paused`, or `idle` (stopped or not loaded).

Each running chat owns a turn thread. Planning runs under its condition lock.

1. An exhausted budget stops queued, automatic and manual calls. Otherwise work requests, verdicts,
   summaries and the owner's queue can run on pause. Normal turns require an unpaused chat. Ask mode
   waits for a new question, other modes pause after `max_run`.
2. `plan` selects eligible seats and reserves a daily call for each CLI. API turns reserve at dispatch. Multiple seats of a single CLI
   share the same daily limit. Calls already dispatched in the current round may finish above the chat budget.
3. A turn's prompt: the rules (`RULES[lang]`) and the seat's role on its first turn — every turn for a CLI
   without sessions — then the messages it has not seen. Stateless turns include API profiles, CLIs without
   sessions, external arbiters and seats that reached `context_reset`. They collect the newest eligible
   messages first and stop after 60,000 characters, then restore chronological order. Discarded messages
   contribute no image arguments. Session turns pause above 8,000,000 characters of new material to avoid
   silently losing context. Independent turns never include other participants' answers. Notes are appended
   for the blind round, brief replies, web search, a context reset, a redo, a summary and a verdict. Text attachments are inlined; images
   are given as file paths (Claude reads them; Codex also gets `--image`).
4. Turns run in parallel (`ThreadPoolExecutor`); `apply` adds the replies, moves `seen`, passes the turn, then:
   a failure or a localized `QUESTION FOR USER` marker pauses the chat. All `PASS` markers lead to `no_progress` and a pause.
   Every member's latest reply ending in `AGREED` → `agreed`, a summary turn, then pause; a
   verdict pauses. Each runner records usage (`set_usage`) and spend (`add_spend`); a seat over `context_reset`
   gets a `context_reset` message and joins `reset`.
5. `stop` kills every running CLI's process tree at once (`taskkill /T /F` on Windows, process group `SIGKILL`
   elsewhere) and adds `stopped`. Unfinished replies never reach the transcript.

A user message (`owner_says`) is added at any moment and resets `run`. With `@name` it queues only those
participants and keeps the chat paused afterwards; otherwise it lifts the pause. Before it, `note_changes`
compares the project's `HEAD` with `git_head` and adds `changes_since` (commits and changed files) if they differ.

## Room — projects and chats

The room keys chats by the project path hash and chat folder name. A per-chat lock coordinates cached copies,
activation, review, decisions, stopping and deletion. `peek` loads saved chats on demand, while `active` starts
a paused thread. The queue is reset on load. A fork copies checked attachments and resets sessions, spend and work.
Deletion moves the folder to `.trash`. Search reads each project's validated histories. The page refreshes its
tree when the room revision changes. Slow attachment preparation runs outside locks. After a delayed response
the room verifies that the receiving instance is still current and running. Project removal revokes
live approvals, stops active participants and evicts cached chats before clearing project permissions.
A registration counter invalidates work prepared before removal, even if the same folder is added again.

## Participants

CLI participants run as child processes in the project or authorized worktree. Prompts go to stdin only.
On Windows, `procs.check_args` rejects shell metacharacters in arguments to batch shims. Saved model, effort
and session identifiers are checked again before use. Session IDs must fully match `\w[\w.:-]{0,199}`.
The server parses output line by line for live activity and enforces the turn timer. Two concurrent
readers share one output budget per command, 8 MiB for participant CLIs and 16 MiB for Git. The Codex
answer file has its own 8 MiB limit. Exceeding the limit fails the request and discards partial output.

**Claude** uses structured stream output, `--permission-mode dontAsk`, `--setting-sources user` and
`--strict-mcp-config`. `--tools` restricts the built-in set. `--allowedTools` grants Read, Grep and Glob,
the four exact commands in `runners.GIT_READS`, and optionally WebSearch and WebFetch. PowerShell and
NotebookEdit are disabled. Editing tools are reserved for authorized work. The CLI's own policy, trusted
user settings and operating system remain part of the boundary. See the [permission rules](https://code.claude.com/docs/en/permissions)
and [CLI flags](https://code.claude.com/docs/en/cli-reference).

**Codex** (`ask_codex`): `codex [--search] exec --json --skip-git-repo-check -o <file> [-m M]
[-c model_reasoning_effort=E] [--image=<file>…] -s read-only -`; later turns `codex [--search] exec resume
<thread_id> … -c sandbox_mode="read-only" -`. Live: `item.started`/`item.completed` events (commands,
reasoning, web searches, the message). The answer is the `-o` file; context, model and limits come from the
session file `$CODEX_HOME/sessions/YYYY/MM/DD/rollout-*-<thread_id>.jsonl`.

**Other CLIs** use a validated command, stdin and plain text or a JSON field for the reply. A session
requires both resume arguments and a session field. An old `prompt: arg` entry remains disabled until its
owner switches it to stdin. A successful real Test call marks a custom CLI verified.

`runners.participant` selects a stand-in for every seat in demo mode before consulting `AGENTS` or the
custom fallback. Test, discovery and sign-in cannot invoke a real participant in demo mode. Simulated
usage stays in memory. In normal mode `AGENTS` supplies the built-ins and the test extension point.
Session and live state are per seat, while discovery, sign-in and daily limits are per CLI.

Spend: Claude — `input + cache_creation + output` tokens and `total_cost_usd` of the `result` event; Codex —
fresh input (`input − cached`) plus output tokens of `turn.completed`, no price.

## Direct API participants

The [catalog](API_PROVIDERS.md) defines eligible endpoints. Each profile binds a random ID to a provider,
model and optional resource. These fields cannot change on edit. The service receives the selected text
prompt only. API profiles never enter CLI discovery, use stored CLI session IDs, receive image paths or
become work-mode candidates. No API response is interpreted as a tool invocation. Replies are non-streaming.

- **Authorization.** Rules live under the profile in private storage. Scope binds a canonical directory
  path and its filesystem identity to the profile's destination. Each edit rotates a revision. The default
  `chat` grant lives in memory until stop or restart and does not transfer to forks. `free` skips prompts
  for that profile in that project. `ask` shows the exact filtered request, including summaries and
  verdicts, before reservation. Approval tokens are random, in memory and single use. Each parallel seat
  has its own token. Denying a request costs no call. A stale selection cannot fall back to a different CLI.
  The registry is checked under its file lock at reservation and again after connecting, before sending.
  No file lock is held during the network exchange. Chat files cannot grant permission.
- **Materials.** Default API context is discussion text. The attachments switch controls text files and
  downloaded pages. The Git switch controls patch files, commit notices and work messages. Shortened
  names keep the extension. Conflicting metadata and ambiguous legacy names require both grants. Images and CLI
  image paths stay out of API requests. Text quoting earlier content is still text. These controls cannot
  redact an earlier response or recall an already submitted request.
- **Credentials.** Profile metadata and chat exports exclude credentials and vault tickets. The key is
  bound to the data root, profile ID, model, resource and actual endpoint. Keys are session-only by default.
  [Windows DPAPI](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata)
  protects the opt-in ciphertext under the current user with destination-specific entropy. On macOS
  [Keychain](https://developer.apple.com/documentation/security/item-attribute-keys-and-values) holds a generic
  password. Linux uses [secret-tool](https://manpages.debian.org/testing/libsecret-tools/secret-tool.1.en.html)
  through pipes. Both external stores use a fresh random slot on replacement. JSON contains only the
  reference. Failure before commit rolls back a new slot. After commit the old slot is removed. If external
  cleanup fails, the UI warns the owner. OS vault and filesystem commits cannot be atomic together.
  A crash between them can leave an orphan in the system store. No plaintext fallback is allowed.
  Unavailable keys stay locked. Demo mode never uses these backends. Processes running as the same
  OS user remain inside the trust boundary.
- **Transport.** The Python server alone contacts providers. URL templates accept a validated DNS label,
  account ID or region where needed. Only Google model requests interpolate a restricted model identifier
  in the path. HTTPS uses the verified connection shared with web attachments. Only two fixed loopback
  destinations use HTTP without credentials. A request never follows redirects, reads proxy settings,
  retries or invokes a CLI. The response is limited to 4 MB and decoded answer to 1 MB. Up to 16 workers
  run concurrently. Cancellation interrupts the socket and detaches the caller, retaining the slot until
  the worker exits. The deadline is the turn timeout capped at ten minutes. Connection setup has up to
  ten seconds. Cancellation cannot recall data already sent.
- **Accounting.** Profiles share a locked daily ledger across seats, chats and processes using the same
  data folder. Every attempt including a Test reserves a call before network I/O. Tests allow at most
  512 output tokens. Rates are USD per million tokens with six decimal places, accounted in integer
  picodollars. The reservation assumes one input token per UTF-8 byte plus 256 tokens for framing, and
  the full output allowance. The chat tracks concurrent pending API reservations under its condition
  lock. A USD chat budget requires input and output prices for cloud profiles. Provider token counts
  replace estimates when available. Pre-send failures and selected explicit HTTP rejections release the
  money reservation. Unknown outcomes keep the estimate. A missing or malformed ledger record prevents
  dispatch. This is a local estimate, with no guaranteed relationship to the provider's final invoice.

## Attachments

Validate input in `prepare_attachments` before assigning a new chat folder or taking a room lock.
`store_attachments` creates unique files under `<chat>/attachments/`. `read_attachment` rechecks the
single filename, real directories, file type and size on prompt construction, download and fork.
Only recorded files are served. A project-file request includes the originating project ID and a
relative path. Data limits are 300 KB for text and 5 MB for images. A runner receives temporary copies
of checked images in private storage so a later lookup cannot follow a substituted project path.

Web attachments use direct HTTP or certificate-verified HTTPS connections. The connection resolves and
checks its own numeric addresses before connecting. No proxy is used. Each redirect closes the previous
response without draining its body and rechecks the destination. There are at most five redirects,
a 3 MB limit on final bodies and a 20-second deadline across the batch. DNS workers are bounded.

## Git

`repo.git` runs read-only commands (`git -C <project> …`, no shell). **Discuss changes**: `git_changes(base,
head)` — no base: uncommitted changes against `HEAD`; a base: `base..HEAD` plus the working tree; both:
`base...head` — commits, `--stat` and the diff, cut at 290 KB, without the chat folder; it becomes the
attachment `changes.diff` of the new chat. Revisions must match `^(?!-)[\w./@^~{}+-]{1,100}$`, so they cannot be
read as options. `project_files` lists `git ls-files -co --exclude-standard` (or walks the folder without
dot-folders and build output). Logs, status and comparisons share a path selection rooted at the
chosen project that excludes chats and private storage. Git lists use NUL separators. The file picker
and attachment reader both check resolved names against the same private boundaries.

## Direct CLI work mode

Disabled by default. Only an explicit request for a built-in seat creates an in-memory, single-use grant.
The server creates a fresh directory under `data/worktrees/` and a branch named `tablerond/<chat>[-n]`
from the project root's HEAD. The data folder must be outside the project. A private record binds the
random directory, filesystem identity, project, chat, branch, base, participant, Git directory pointer
and common repository. These are checked against Git's worktree inventory before privileged operations.
Restored jobs have no grant. A restored queue cannot select a work turn.

The work turn is stateless. Claude gains editing tools and Codex uses a fresh `workspace-write` session.
Their working directory comes from the verified registration. Normal discussion sessions are preserved.

After staging changes, `git write-tree` identifies the immutable snapshot. The server checks Git results
and looks for ignored or unstaged leftovers, hidden index entries and nested repositories. Gitlink changes
require manual review. A genuinely empty copy can be cleaned up. A failed operation
keeps the work for inspection. The chat contains a bounded excerpt. The API provides the complete binary
patch and a digest over the registration token, base, tree and patch. The confirmation dialog shows the
full comparison. A decision must match both the in-memory review and a fresh comparison.

- **Keep** writes a commit from the reviewed tree and conditionally updates the expected branch.
- **Apply** passes the reviewed bytes to `git apply` with explicit path prefixes and stripping depth.
- **Drop** removes the authorized copy. Discarding an interrupted job needs a separate current token.

Only Git removes worktrees. A moved branch, a failed cleanup or an ownership mismatch never triggers a
recursive filesystem fallback. Branch deletion checks the original commit. A restart invalidates pending
approvals. `refresh` rebuilds a comparison before acceptance. A legacy or unregistered worktree remains
untouched. Deleting a chat with ready changes also requires its review token.

### Team simulation

Only `--demo` registers `POST /api/team/simulate`. It uses the same loopback, Host,
Origin, cookie and header checks as other private actions. The request is limited to 16 KiB.
The browser sends policy choices, a scenario and up to 32 ordered decision labels.
The server reconstructs a fresh simulation and validates each label at the corresponding
decision point. The endpoint accepts no participant messages, paths, commands, real
profiles, credentials or grants. No state persists across requests. Never use replay of
this walkthrough to drive an external effect. The dialog labels come from the `teamDemo` group of
the locale packs.

The harness owns the roster, clock, scope, profile catalog, material provenance and job
fixtures. Only a response to an admitted dispatch can enter the participant parser.
Reports and meeting answers are inert. Management requests are limited to hire, appoint,
assign, skill, meet, freeze, resume, submit and escalate. A scoped revision and the originating
seat bind each proposal. A closed allowance preserves proposals for explicit continuation.
Stop, revocation and holds invalidate affected turns. Late usage can still be settled.
The meter uses integer microdollars for monetary bounds and keeps unknown usage separate
from estimates. All mutations in a run share its reentrant lock.

Both structured text and normalized native calls use a complete object containing
`request_id`, `tool`, `snapshot` and `arguments`. Only virtual snapshots exist. Pages and
exact ranges use Unicode character offsets. Patches stage operations in a private map,
then publish one new version. Job profiles return predefined outcomes for one snapshot.
The tests also exercise a standalone virtual work session without a roster. The live
chat offers both the direct CLI workflow and managed copies.

Run `python -m unittest discover -s tests -p "test_team*.py" -v` for focused checks.
The policy matrix and end-to-end demo cover 486 configurations each. Additional tests
exercise races, malformed proposals, conflicting instructions, stale results and stops.
Instruction conflicts are explicit key/value bindings. The simulator does not infer
contradictions from prose. Review identities, usage bounds and consent are test inputs.
No result proves provider enforcement, durable recovery, real job isolation or portability.

## Teams

The Team workspace under `#/teams` runs in both modes. Normal mode uses stateless requests
through `api_client`. Demo responses pass through the same parser. The owner
chooses the roster, authorizes exact requests or bounded batches and makes the final decision.
Report dispatch has no tools. The separate working-copy flow below mediates tool requests.
CLI authentication is insufficient evidence of isolation.

Each named team uses a versioned JSON snapshot under `data/teams/` or `data/teams-demo/`.
The 32 MiB record contains the roster, runs, selected materials, attempts, findings, decisions
and chronological events. An integrity digest detects accidental changes. Its trust boundary
is the private data directory. A short per-team lock covers readers and atomic writes, including
on Windows where an open read handle can prevent replacement. A separate nonblocking OS lease
identifies the controlling process. Each active dispatch has its own lease. A second process can
inspect a team and request Stop. Taking control requires an explicit release or a lost lease
and recovery. Unknown formats and checksum failures leave the original intact.

Launch preflight binds the roster, project identity, checked input versions, API configuration
and access. It checks the initial request size, available storage, daily dispatch capacity
and known initial reservation limits. Later context sizes depend on responses. Text-only
assignments need no project. Inputs from a discussion use the validated chat reader and
attachment boundary. Derived decisions require both file and Git sharing. Team copies no
provider session, grants, budget, running process or unselected transcript. Each dispatch
revalidates the recipient, rules and exact prompt. Review tickets expire after ten minutes
and live only in the current process. The portable record stores an input digest and a
dispatch intent before network I/O. Calls share the existing API profile ledger and its
picodollar accounting. Pricing remains an estimate. Uncertain failures retain reservations.

One scheduling lease per team covers a single dispatch or a batch of parallel requests.
Independent requests share the same starting revision and settle together. The next wave
requires room for a fresh reservation. The controlling tab renews its private heartbeat
unless the owner permits disconnected operation. An observer never renews it.
After any required owner approval, the plan opens the leaves of the reporting tree.
Contributions follow reporting lines and explicit dependencies. Agreement changes invalidate affected
submissions up to the Architect and all dependent audit votes. Discussion participants can
see earlier answers. Ask all and Blind round use independent contexts. Only the owner can
bind a meeting outcome. Objections suspend their own seat. Private reports are excluded from
participant prompts. Every review first sees the candidate, criteria and permitted source
material without earlier verdicts. Audit experts have no vote. Their evidence is available
to the assigned auditor at recheck. Initial votes, subsequent rechecks, tie decisions, waivers
and owner acceptance are separate records. The local report is generated without a model.

Management has its own request schema and never parses a report as an order. Action receipts
bind the actor's current assignment, request ID, revision and complete input. Owner decisions
are previewed and revalidated under the team lock. Permission to perform, assign and delegate
is checked up the current reporting line. Holds, reassignment, rule changes and recovery
invalidate affected approvals. Each exception is tied to one controller and assignment.
A patch or restore consumes permission for its constituent operations too.

Independent writers use separate copy and dispatch leases. Paths conflict unless comparisons
are explicitly enabled. Taking over a task binds the successor to one selected snapshot and a
fresh destination. A change to the review rule rechecks authorship. Teams use English and
Russian controls with English fallback. The adapter can prove the destination and requested
settings. It cannot certify the backend model, effort or provider chain for independent review.

Budget moves require an owner decision. Replacing or configuring an existing seat outside the
permitted grade list requires the same review. Every reservation records inherited restrictions,
including management and copy turns. Removing a note does not release derived content. The earliest
applicable note expiry and run deadline are checked before transmission and again on settlement.

### Managed copies

`Workspaces` binds each registration to a project identity and a chat folder or Team assignment.
Only selected UTF-8 paths, including possible new files, enter the tree. Git reads committed blobs
without running project checkout filters. A separate worktree on a fresh branch uses a private
scratch index for Keep so omitted files are preserved. Plain directories use hashed manifests.
Portable storage holds revisions, intent, receipts, protected checks and source ZIPs outside the tree.
The executor validates text and structured requests against the same staged snapshot. Approval
tickets are single-use and bound to the exact operation, revision and recipient. Journal recovery
compares both manifests and isolates ambiguous states. Tools cannot transfer or publish files.
Team review takes a frozen complete snapshot. Acceptance and disposition have separate gates.
A changed destination invalidates every subsequent page and any final confirmation.

In a work turn the optional native function carries the same request ID, snapshot, operation
and arguments as the JSON response. Mixed or truncated output cannot authorize a tool.
Built-in checks and ZIP preparation run on bounded snapshot data in memory. They have no
project process, interpreter for project code or shell. The protected suite is part of the
job fingerprint. Test and fixture changes are conservative review signals. A successful
content check cannot attest that an external test suite passes. Downloads and comparisons
recheck retained bytes. Artifact acceptance has its own record.

### Archives and local analysis

The archive namespace is separate from the scheduler. Version 1 accepts only explicit
sections. File names, snapshot digests, references and sizes are checked before reconstruction.
Credentials, sessions, controller leases and tool grants are excluded. Export uses Web Crypto
in a secure context with AES-256-GCM and PBKDF2-HMAC-SHA256 (600,000 iterations). The header
is the authenticated ASCII string `TablerondBackup1`, a random 16-byte salt and a random
12-byte IV, followed by ciphertext and the authentication tag. The server receives no password.
Imported data cannot dispatch work. A separate owner preview binds a snapshot to a new copy.

Usage counts each attempt once per dimension. Participant time sums durations while active
time merges overlapping intervals. Historical ranges require three comparable accepted runs.
The queue heuristic uses observed durations for the matched task, profile and requested effort.
Optional fallback and optimization select only preauthorized future assignments. Historical
counts, unknown prices, returns and later defects remain visible. Unsupported strict limits
prevent dispatch. The provider ledger remains authoritative across ordinary chats and teams.

Automatic milestones retain the baseline and selected versions, artifacts and historical
decisions. Large milestones use separate verified parts under one group ID. Previous approvals
are historical evidence only. Reconstructing an archive never overwrites a project or team.

## Tasks

`outputs.parse_tasks` takes the list items of the summary's *Order of work* section (all list items when there is
none). `save_plan` writes `PLAN.md` to the project root as a checklist and never overwrites without the flag;
`create_issues` runs `gh issue create` in the project once per task (at most 20), only after the user confirms on
the page.

## CLI model selection

The model dropdown keeps the whole catalog visible, including the selected ID, CLI default and manual entry.
Model changes clear an incompatible effort when the model declares its supported levels. Additional seats
can override the base model for one new chat. Each active seat has its own settings.

## Discovery and sign-in

`detect_all` runs in the background at start, on **Rescan** and when other CLIs change. For Claude and Codex:
the scanner checks absolute PATH entries and known installation directories. It deduplicates resolved
paths and probes versions in parallel. The newest successful version wins. With a fixed path the scanner
probes only that file. Windows also reads persisted user and machine paths on each scan, and checks
the Codex Desktop bin folder and its versioned children. A missing process CODEX_HOME can be inherited
from the Windows user setting. The app does not change Windows settings.

Manual changes share the scan lock with discovery. Built-in selections must name the expected program
and pass a version probe. Custom CLIs can omit version support. Changing their executable resets verification
and keeps the rest of the argument list. An empty path restores automatic selection. Path settings live in
private settings, never in the project or chat. The file picker only returns a selection to the dialog.
Claude's effort levels come from `claude --help`. Codex reads model metadata from
`$CODEX_HOME/models_cache.json` and defaults from `config.toml`.

Sign-in: `claude auth status --json`, `codex login status`. **Sign in** runs `claude auth login` / `codex login`
with piped output: the first `https://` link is shown on the page, a code can be sent to its stdin, it is killed
after 15 minutes; when it ends the status is checked again.

### Advisory release checks

Discovery keeps the full version banner for release ordering while preserving numeric local
selection. A pin probes only the pinned file. Other previously identified copies are compared
after restart only if they are still discoverable with the same identity stamp. The stamp
covers resolved location, device, file ID, size and modification time. It is a change detector,
not a signature of authenticity. A changed CLI needs a rescan before the next dispatch.
Custom verification is also tied to the tested executable stamp.

The server reads only fixed npm distribution-tag endpoints via the public-address TLS transport.
It rejects redirects, compressed responses, oversized or malformed data and duplicate tags.
The eight-second deadline covers DNS, connection and response. Stable uses the latest tag for
Codex and Gemini and the stable tag for Claude. Optional channels are Codex alpha, Gemini preview
and Claude latest. Standalone and Desktop Codex are distinct. A numeric Gemini banner also
requires matching package and entry point evidence. Unsupported products never choose a URL
from their name or CLI output.

The `cli-updates.json` cache holds preferences, successful versions, timestamps, backoff and
hashed installation notification keys. A short file transaction reserves a check across
processes without holding a lock during network I/O. Checks never change the selected program.
Automatic checks are off by default. Demo checks use an independent in-memory fixture.

## HTTP

The server accepts IPv4 loopback only. Host must uniquely match its address and port. A supplied Origin
must match that Host. At most 32 connections get handlers. A 10-second input deadline covers request
headers and the body. POST accepts JSON with one nonnegative length of at most 48 MB, without transfer encoding.

The source launcher prints the opener file URI and keeps the key out of stdout.
A launch file in the data folder passes a per-run key in a URL fragment and a separate HMAC for static
resources in the query. A valid launch serves HTML directly and sets an HttpOnly, SameSite=Strict cookie
for the static UI. The fragment and query are immediately removed from the address bar. The tab keeps its
key in sessionStorage for reloads. Every private API request also needs an independent HMAC derived from
the key in `X-Tablerond-Key`. A service on another port can receive the cookie but lacks the API proof.
The page uses same-origin fetch without redirects and blob URLs for attachments and downloads. Before
private API calls it challenges the current instance with a fresh nonce. Concurrent requests can share
an in-flight challenge. A second launcher checks a signed response and refuses to reuse a different mode. Static resources have a local
content security policy. The self-contained HTML export escapes attributes and restricts scripts, forms,
base URLs and external loads in the document itself.

| Request | Answer / action |
| --- | --- |
| `GET /?open=<page proof>` | Serves the page and sets the static UI cookie. |
| `GET /api/hello` | Public identifier. A valid challenge also returns a mode-bound proof. |
| `GET /`, `/i18n.js`, `/session.js`, `/app.js`, `/features.js`, `/providers.js`, `/app.css`, `/icon.svg` | The page and assets. The icon is public. |
| `GET /api/meta` | Version, demo flag, language, platform, participants, defaults, Gemini CLI preset, public API profiles and endpoint catalog. |
| `GET /api/drafts`, `POST /api/drafts {key, text, migrate?}` | Private draft retrieval, update and migration. |
| `GET /api/locale?lang=<tag>`, `GET /api/guide?lang=<tag>` | UI pack or offline guide. |
| `GET /api/tree` | `{rev, projects: [{id, path, name, exists, chats: [{key, title, updated, count, mode, usd, tokens, forked, status, busy}]}]}`. |
| `GET /api/poll?chat=<key>&since=N` | `{rev, agents_rev, quotas, auth, logins, scanning, chat?}`; `chat` = state, `live`, `messages[N:]`. |
| `GET /api/search?q=…[&project=id]` | `{hits: [{key, title, project, id, who, t, snippet}]}`. |
| `GET /api/export?chat=<key>&fmt=md\|json\|html\|summary\|verdict\|work` | Download. Work requires the current `review` digest. |
| `GET /api/git?project=id` | `{repo, current, branches, commits, dirty}`. |
| `GET /api/files?project=id&q=…` | `{files}`: up to 200 paths. |
| `GET /api/tasks?chat=<key>` | `{tasks, plan_exists, gh}` from the latest summary. |
| `GET /api/file?chat=<key>&f=attachments/…` | An attachment of the chat. |
| `POST /api/projects/add {path}`, `/remove {id}` | The project list (removing keeps files). |
| `POST /api/pick-folder {title}` | Native folder dialog (tkinter in a child process) → `{path}`. |
| `POST /api/chats/new {project, topic, lang, mode, members, api_consent?, first, max_run, web, brief, agents, attachments, roles?, budget?, changes?: {base, head}}` | → `{chat: key}`. |
| `POST /api/chat/say {chat, text, attachments}` | User message; continues a stopped chat. |
| `POST /api/chat/pause`, `/resume`, `/stop {chat}` | Controls. |
| `POST /api/chat/ask {chat, agent}`, `/redo {chat, id}`, `/summary {chat, agent?}`, `/verdict {chat, agent, consent?}`, `/pin {chat, id}` | Queue a turn, answer again, summary, arbiter verdict, pin/unpin. |
| `POST /api/chat/fork {chat, id}`, `/rename {chat, title}`, `/delete {chat, review?}` | Fork, rename or move to trash. |
| `POST /api/chat/work {chat, agent, note?}`, `/work/resolve {chat, action: refresh\|keep\|apply\|drop, review?}` | Work mode. |
| `POST /api/chat/plan {chat, tasks, overwrite?}`, `/issues {chat, tasks}` | `PLAN.md` → `{path}`; GitHub issues → `{issues}`. |
| `POST /api/chat/settings {chat, agents?, max_run?, mode?, web?, brief?, budget?, roles?}` | Chat settings, from the next reply. |
| `POST /api/defaults {agents?, first?, max_run?, mode?, members?, web?, brief?}` | Defaults for new chats. |
| `POST /api/agents/api` | Add or edit a profile, lock it or remove it. Only this route accepts provider credentials and the `remember` flag. Body limit 16 KiB. |
| `POST /api/agents/access {project, id, revision, level, attachments, git}` | Change sharing rules for one project and profile. |
| `POST /api/chat/review-api {chat, token, action}` | Preview, approve or deny one prepared request. |
| `POST /api/chat/allow-api {chat, ids, consent}` | Approve the exact set of profiles in a restored chat. No turn is started. |
| `POST /api/pick-cli {title}` | Choose an executable in the native file dialog. |
| `POST /api/agents/path {agent, path}` | Check and remember one CLI path, or clear a manual selection. |
| `POST /api/agents/custom {name, command, prompt: stdin, output, model_flag, resume?, session_field?}` or `{op: remove\|stdin, id}` | Other CLIs. |
| `POST /api/agents/test {agent}`, `/api/agents/limit {agent, limit}` | One short test call; daily limit. |
| `POST /api/rescan`; `/api/auth/login`, `/input`, `/cancel`, `/check {agent}` | Discovery and sign-in. |
| `GET /api/cli/updates`, `POST /api/cli/check`, `/api/cli/preferences` | Read release cards, request one or all checks, change automatic checks or channel. |
| `GET /api/team/catalog`, `/api/team/inputs`, `/api/team/view` | Teams and connections, discussion choices, versioned workspace or historical run. |
| `GET /api/workspace/view`, `/api/workspace/artifact` | Registration metadata and verified ZIP downloads. |
| `POST /api/workspace/*` | Index, preflight, create, execute, preview, dispatch, confirm, stop, recover, review and decide. |
| `POST /api/workspace/inspect`, `artifact-decision` | Verify a retained artifact, compare versions, reveal the folder or record an owner decision. |
| `POST /api/team/probe-preview`, `probe` | Preview and authorize a single synthetic protocol test step. |
| `POST /api/team/intent-preview`, `intent` | Preview and authorize a scoped owner decision or quality observation. |
| `POST /api/team/archive-template`, `migrate`, `purge-preview`, `purge` | Inactive templates, verified migration and removal of an unmanaged archive. |
| `POST /api/team/preflight`, `/api/team/launch` | Validate a brief, then consume a one-use launch ticket. No model calls. |
| `POST /api/team/preview`, `/api/team/dispatch` | Show the exact next request, then consume its one-use ticket. |
| `POST /api/team/control`, `/api/team/simulate` | Run-scoped owner decisions and demo-only synthetic walkthrough respectively. |
| `POST /api/team/batch-preview`, `batch`, `heartbeat` | Preview a limited wave, start and renew its controller. |
| `POST /api/team/amend-preview`, `amend`, `memory-preview`, `memory` | Review and confirm owner changes. |
| `GET /api/team/archives` and `POST /api/team/` with `capture`, `checkpoint`, `inspect`, `restore`, `rebind-preview`, `rebind` | Inert records and reconstruction. |
| `POST /api/workspace/` with `repeat-preview`, `repeat`, `merge-preview`, `merge` | Bounded exchanges and integration. |

CLI model and effort values must match `^[A-Za-z0-9][\w.\-\[\]:/@]{0,79}$`; flags of other CLIs must look like `-m`
or `--model`, so nothing else can be smuggled into a command line.

The page polls `/api/poll` every 1.2 s (0.7 s while someone is answering, 5 s in a background tab), appends new
messages, re-renders the participants panel only when its data change and never while one of its fields has
focus. Only small preferences use localStorage. Pending attachments are scoped by form and project.
On every tree refresh a chat that went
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

`python tools/bench_library.py <new-folder>` is the library performance run (§15 of the specification): it
builds synthetic Tablerond projects, a deep folder tree and a large Codex transcript, drives the same
handlers as the clients and prints timings, memory and sizes as JSON. Results are kept in
[PERFORMANCE.md](PERFORMANCE.md).

Security tests cover malformed histories, file and directory links, interrupted jobs, stale approvals,
failed Git operations, binary patches, concurrent quota reservations, loopback authentication, draft
migration and mocked downloads. Run `node tests/test_web.cjs` to test the page scripts offline, including
a changed server, API consent, price display and file-selection callbacks that complete after switching projects.
`tests/test_providers.py` exercises the catalog with synthetic responses, isolated profiles, concurrent
reservations and an actual loopback stand-in. No provider account is used.


### Exclusive file creation

On Windows, the runtime's exclusive open can follow a dangling symlink. For create-only writes, check
the destination with `lstat`, write a random sibling and publish it with the Windows
[no-overwrite rename](https://docs.python.org/3.11/library/os.html#os.rename). On POSIX, use exclusive
creation relative to the checked directory descriptor. Lock files use the same creation path before opening
without `O_CREAT`. A handle must match the validated directory entry before it can be locked.

## Python source archives

Run `python tools/package.py <new-directory>` from a clean checkout. It reads the committed Git tree,
selects only runtime files, documentation, license and launchers, and creates two ZIPs, a Linux tarball
and `SHA256SUMS.txt`. The macOS ZIP also offers the shell launcher as an executable Finder command.
These source archives need Python 3.14 or later; `run.py` and the launchers refuse older interpreters. They exclude the interpreter and private data.

Before publication, run **Check release packages** against the exact commit. The manual workflow
has read-only repository access. It extracts the native archive on each hosted OS, checks the launcher
version, serves the unpacked demo, loads each guide and exercises native key storage with a temporary
credential. It also runs the offline Python and JavaScript suites. For a local smoke test use
`python -I tools/check_package.py <unpacked-folder>`. Reserve `--vault` for disposable test accounts.
Compare the downloaded archives with the published SHA-256 file.


## Standalone desktop builds

The manual **Build and verify standalone apps** workflow uses PyInstaller only at build time.
`desktop/build.py` freezes the standard-library app and Tk on each native OS. The desktop entry
point opens the same authenticated server and routes folder requests to the Tk main thread.
The browser still loads all assets locally. The macOS package also carries a CA bundle for OpenSSL.
Runtime resources live under the extraction or bundle directory. Private state goes in a separate
`data` directory by the executable, app or AppImage. A read-only parent triggers a folder chooser.

Windows Setup runs per user with an optional shortcut. Each Mac disk image contains an ad-hoc
signed app for one architecture. Linux runs an AppImage or the plain executable in the ZIP.
`desktop/combine.py` assembles an explicit list of files into one ZIP with Unix execute bits.
The workflow runs the installed or mounted app and the final extracted ZIP on each platform
with Python absent from PATH. It checks access control, all locale packs and a simulated chat.
The workflow has read-only repository access. Publishing is a separate step.
