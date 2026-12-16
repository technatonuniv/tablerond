# Tablerond 0.11.0 · Desktop application, chat library and project memory

**Single delivery specification · Revision 3 · 16 December 2026 · Before implementation**

Codex · Claude Code · Google Antigravity · Gemini CLI · Gemini Apps · Tablerond

**Contents**

1. [One release, one acceptance decision](#s1)
2. [Library and navigation](#s2)
3. [Connecting a source and choosing storage](#s3)
4. [Source adapters and evidence](#s4)
5. [Project identity and conversation graph](#s5)
6. [Content, search and synchronization](#s6)
7. [Continue in Tablerond or send to a team](#s7)
8. [Open the exported conversation in another client](#s8)
9. [Export from Tablerond](#s9)
10. [Portable archive and restore contract](#s10)
11. [Native desktop workspace](#s11)
12. [SQLite, the write queue and durable storage](#s12)
13. [Hybrid search and local embeddings](#s13)
14. [Knowledge graph and project memory](#s14)
15. [Integration, privacy and operating limits](#s15)
16. [Acceptance for the entire 0.11.0 release](#s16)

<a id="s1"></a>

## 1. One release, one acceptance decision

The owner can bring past conversations into one local library, keep the project structure, find a decision, continue with chosen participants, give selected material to a team and open the result in another assistant. The owner can move the same selection to another computer.

**One release.** The Python core, native desktop workspace, four external connectors, library, hybrid search, knowledge graph, reviewed context, export, restore and continuation share one implementation pass and one acceptance decision. Sections specify responsibilities within 0.11.0. This document defines the target. It does not report completed features.

**Architecture decision.** Keep Python for the application. Use PySide6 with Qt Widgets for the desktop, SQLite with a single write queue and independent readers for the library, FTS5 for text, a local multilingual embedding model and vector index for meaning, and typed SQLite relations for the graph. Use files for large payloads. Normal local use requires neither a browser nor a database server. Semantic support ships in this release as an optional local component.

**Boundaries.** PostgreSQL remains an experimental option for a future shared service. Keep storage operations behind a Python interface. There is no second production database, remote server, automatic PostgreSQL setup, graph server, vector service or full Rust rewrite in 0.11.0. Consider a compiled module only for a measured bottleneck with a tested Python contract.

| Client | Input for the library | How work continues |
| --- | --- | --- |
| Codex | Local index, transcripts, compressed records | Open original or fork. For new material open a draft or an explicitly approved continuation. |
| Claude Code | Project transcripts, branches and agent timelines | Resume or fork an existing session, or start a new one with reviewed material. |
| Antigravity | App, IDE and CLI metadata, supported messages and artifacts | A recognized conversation opens by ID. A local handoff supplies new context. |
| Gemini CLI | Project sessions and recorded checkpoints | Resume by ID or start a new conversation with context. |
| Gemini Apps | Selected Takeout activity and media | Open the site and let the owner attach the reviewed material. |
| Tablerond | Native chats, saved materials and restored archives | Open locally, create a discussion or supply an approved selection to a team. |

**Example.** A design discussion in Codex has a branch and two agent tasks. Claude Code reviewed the same project in another worktree. The owner links the worktree, selects the branch and review, continues the discussion in Tablerond with a Gemini participant, sends selected decisions to a team, then opens the result in Antigravity. After synchronization the new conversation is linked to its sources exactly once.

**Ownership.** Reading, organizing, copying, exporting, opening a client, sending model input and applying project changes are separate actions. Connecting history grants no model, terminal, project write or provider access. Existing owner-only transfer rules stay in force.

**Scope of fidelity.** Preserve all available selected user-visible history. Preserve tool records, attachments and metadata according to explicit inclusion choices. Do not promise reconstruction of deleted content, hidden reasoning, exact model memory, session permissions, old billing state or a vendor sidebar that was never recorded.

<a id="s2"></a>

## 2. Library and navigation

A Library entry in the existing sidebar opens the tree and the source manager. Existing chat URLs, project actions and Teams remain usable without connecting any source. A blank installation offers Connect source, Import file and Restore archive.

**By project** groups every origin under a logical project. **By source** shows connection → original project → original section → chat. Both views use the same chat IDs and selection. Provide Recent, Pinned, Archived, Unassigned, Needs attention and Trash. A project may own multiple roots, including folders without Git.

```text
Workspace / Project
  Design / Storage
    Codex · Data model
      ↳ Fork · Alternative B
      ↳ Agent · Review
    Claude Code · Second opinion
    Tablerond · Joint decision
      ↳ Antigravity · Continuation
  Research
    Gemini · Requirements
```

Allow unlimited logical nesting without an arbitrary UI depth cap. Render and traverse iteratively, load visible ranges, and preserve expansion, scroll, filter and selected message across view changes. Show direct and total counts separately. A multi-parent continuation has one primary placement plus references to every other origin.

Create, rename, reorder, drag, move through a keyboard-accessible dialog, pin, archive, restore, hide and undo local organization. Manual changes persist across refreshes. Offer Reset to source layout and show original names and paths in Details. Removing a folder offers moving children up or moving the selected subtree to Trash. A missing parent never removes children.

Each row shows origin, title, last activity, relationship and availability. Details show project, roots, source version, branch, dates, model, observed usage, omissions and the last successful refresh. Keep source archive state and local archive choice separate. A local move of a native chat changes its placement only, preserving its original path and permissions.

<a id="s3"></a>

## 3. Connecting a source and choosing storage

1. Choose Codex, Claude Code, Antigravity, Gemini, Tablerond or a portable archive. Choose the installation/profile or a folder/file explicitly. Show detected locations, supported formats and capability checks. A saved UI path, a path in a transcript or a restore manifest cannot enroll another folder.

2. Discover only after an owner action. Show counts by project, root, source, archived state, branch and subagent, estimated bytes, unreadable items and format gaps. Allow selecting individual chats, subtrees, projects, date ranges or a whole connection. Preview text only on demand. Newly found projects require selection unless the owner explicitly subscribed to all future projects.

3. Preview project mappings, conflicting matches, proposed links, repeated entries and the exact scope. Parent and descendant inclusion have independent switches. Selecting a branch alone never implicitly shares sibling branches. Show inherited history already present inside a fork.

4. Choose storage and refresh policy, then confirm. Show additions, updates, unchanged, skipped, missing, partial and conflicting records with retryable reasons. Progress indicates discovery, reading, mapping, indexing and publication. Cancel and restart leave the last committed version usable.

**Index in place.** Store structure, source keys, record locations, revisions and minimal display metadata by default. Stream uncached text from the source on demand. Offer separate, reversible choices for retaining a local full-text index and semantic representations per source or project. Explain retained content, disk use, offline limits and clearing. Previewing a connection authorizes neither option. On disconnect stop reads and exclude cached source-only results until reconnected. Keep the labelled catalogue and independent copies.

**Independent copy.** Materialize selected normalized messages, relationships and approved available files in private Tablerond storage. Offer a fixed snapshot or an explicitly refreshed mirror with version history. A snapshot is readable without vendor software or source files. Promote an indexed chat to a copy without duplicating its identity. Never silently demote or discard a copy.

Disconnect stops future reads and scheduled updates. Separately offer removal of index data, independent copies and local organization with a count and confirmation. Hiding an item creates a local suppression record so the next refresh will not resurrect it. No operation deletes or renames an external conversation.

<a id="s4"></a>

## 4. Source adapters and evidence

A connection reports capabilities separately for listing, reading text, hierarchy, attachments, refreshing, opening an existing conversation, forking, and starting a continuation. Probe the installed version and use tested formats. A visible ID alone proves neither readable content nor permission to open a live session. Unknown capabilities are labelled unavailable with a reason.

### 4.1 Codex

Resolve `CODEX_HOME` from the process, persisted Windows user environment or default home in that order. Accept an explicitly chosen archive. List current and archived chats, interactive conversations, forks and spawned agents. The [Codex App Server](https://learn.chatgpt.com/docs/app-server) documents sections, parent data where available and a read interface independent of resuming. Use only a verified read-only interface. Avoid automatic metadata repair.

For local data, inspect the schema of `state_*.sqlite` through a read-only connection with query-only mode, short transactions and no schema changes. Match `projects`, `project_roots`, `threads`, `thread_sections` and `thread_spawn_edges` only when present and compatible. Retain project and section positions, pins, archive state, title, cwd, model and Git metadata. Read safe attachment descriptors separately. Use `session_index.jsonl` as an index hint. A catalogue row without a readable transcript remains visible.

Stream `sessions/` and `archived_sessions/`, including `*.jsonl` and `*.jsonl.zst`. Resolve compression changes and relocated files by verified logical thread identity within approved roots. Reconcile simultaneous plain and compressed variants by content and recorded identity, never count both blindly. Do not equate history-of-prompts files with conversations. If the database is locked or incompatible, read supported files and flag missing metadata.

Decode metadata, turns, visible user and assistant messages, supported tool calls, results, usage and explicit compaction markers. Pair repeated event and response representations by event or turn identity and position. Never collapse two real turns merely because the text is equal. Exclude hidden reasoning and internal instructions.

### 4.2 Claude Code

Resolve the selected Claude configuration directory or the default `~/.claude/projects/`. Support project-level session JSONL, renamed chats, working directories, session and message IDs, parent-message links, branch points, tool-use/result pairs, models, usage and [subagent transcripts](https://code.claude.com/docs/en/claude-directory). Distinguish a subagent from another chat and a parent message from a parent session.

Use recorded cwd or explicit mappings before interpreting a directory label. [Claude Code may shorten and hash directory names](https://code.claude.com/docs/en/sessions). Model sidechains as child timelines. A repeated prefix across separate sessions can suggest a fork for owner confirmation. Keep compacted ranges and missing predecessors explicit.

### 4.3 Google Antigravity

Distinguish App, IDE and CLI profiles. Support [workspace and conversation listing](https://antigravity.google/docs/cli/conversations/), identifiers, activity, dates, titles, explicitly recorded forks and agent relationships. Listing alone does not provide transcripts. Where a tested local schema or supported export supplies steps, preserve visible prompts, replies, plans, reviews and linked artifacts separately. Detect current SQLite variants and legacy `.gemini/antigravity/conversations/*.pb` as different formats. Never assume a shared decoder.

For legacy records, validate a reader against authorized test examples and the visible conversation before claiming full support. Preserve separate availability for the transcript and for files such as plans under `brain/`. If a proprietary record cannot be read, offer Link readable transcript → preview speaker mapping → attach to the same entry. Accept owner-selected structured exports or text/Markdown with reviewed message boundaries. Never fabricate replies from filenames, summaries or plans.

### 4.4 Gemini CLI and Gemini Apps

Keep a distinct Gemini connector despite the [transition to Antigravity](https://geminicli.com/). Import [local CLI sessions](https://geminicli.com/docs/cli/session-management/) from the configured Gemini root and `tmp/<project>/chats/`, supporting [legacy JSON and JSONL](https://github.com/google-gemini/gemini-cli/blob/main/packages/core/src/services/chatRecordingService.ts). Preserve session ID, project key, messages, timestamps, model, tools, usage and known checkpoint or branch references. Use a confirmed mapping when only a directory hash exists. A migrated copy in Antigravity is a related record until equivalence is proven.

For Gemini Apps accept a selected [Google Takeout export](https://support.google.com/gemini/answer/16920332?hl=en) of My Activity → Gemini Apps. Read only the chosen product from supported archive parts, directories, JSON and inert HTML. Show which prompts, answers, uploads and generated files actually exist. Without an explicit conversation key, place records in Unassigned activity. Offer a grouping preview. A repeated export updates existing records. No background account access or browser scraping.

### 4.5 Tablerond

Include existing project chats, pins, summaries, verdicts, attachments, stable message references and `forked_from`. Keep the existing chat folder and keys intact. Native conversations stay editable through their original controls. A portable restore first appears as inert library history. Team deliverables can be linked as explicit materials. Existing encrypted Team backups keep their own format and restore flow.

**Coverage labels.** Report separate counts for readable conversations, partial history, metadata only, unavailable source, excluded items and errors. A conversation is complete only relative to the selected scope and available source revision. An unsupported reader must explain the affected format, provide a recovery option and stay visible in the acceptance report.

<a id="s5"></a>

## 5. Project identity and conversation graph

**Stable identities.** Assign opaque local IDs to connections, logical projects, roots, folders, conversations, messages and attachments. A source key is the combination of connector, persistent profile namespace, object kind and native ID. Scope agent IDs to the parent where required. Keep these keys separate from executable session references. Never use titles, file offsets or filesystem paths alone as enduring chat IDs.

**Project resolution, in order.** Use an owner mapping first, then an exact source project in the same profile, then a confirmed match to an existing directory by canonical path and volume/file identity. Show all roots with their original order. A Git common directory, worktree relationship or matching repository name can suggest a group. Require confirmation for distinct checkouts. Preserve each worktree and branch in the conversation details. Never infer equivalence from a remote URL alone.

**Portable drives.** Different spellings of the same mounted folder may resolve to the same project. Preserve original display paths. A moved or missing volume stays offline until revalidated. Offer bulk remapping with old and new roots, match count, ambiguities, exceptions and undo. Never merge by drive letter, directory name, case folding on a case-sensitive filesystem or path prefix alone. Old project permissions never follow a remapping.

**Placement and lineage are independent.** A folder move updates placement. Relations such as `fork_of`, `agent_of`, `continued_from`, `derived_from` and `related_to` retain their own origin, evidence and optional message anchor. Use a single structural parent for display. Other parents are navigable links. Multiple roots do not duplicate conversations. A per-project archive filters the existing catalogue.

**Evidence rules.** A recorded parent ID or verified container relationship is authoritative for the source view. A confirmed manual relationship applies to the local view. Explicit conflict, missing parent or a cycle produces a visible unresolved link and a repair action. Weak correlations such as timing or matching text are suggestions only. If the branch point is unknown, link the chats without inventing a message. Reattach a missing parent automatically only by exact identity, preserving manual choices.

**Branches.** Collapse only a proven common prefix in the reader, with Show inherited messages and Jump to split. Child history must remain readable after its parent is hidden, disconnected or omitted from a portable selection. If inherited text cannot be resolved, name the gap. A selected branch exports its own available history by default. Deduplicate shared segments by identity with order preserved.

<a id="s6"></a>

## 6. Content, search and synchronization

**Timeline.** Store source order, original timestamp and precision, local display time, author and role, visible text, code blocks, model, event kind, edit/supersession state, tool/result pairing, attachment references, message parent and branch anchor. Unknown timestamps or authors remain unknown. Preserve separate draft, interrupted and final states where explicitly recorded. Display original text and optional formatted view. Never execute embedded material.

**Usage.** Keep input, cached input, output, total tokens, currency and reported cost separately when supplied. Distinguish cumulative counters from increments, avoid double counting replayed events and inherited segments, and show unavailable values as unknown. Historical spend never changes live quotas, usage reservations, bills or Team analytics.

**Attachments.** Preserve name, media kind, size, source, digest and status. Separate embedded data, approved local files, missing references and remote links. Copy only explicitly included files from authorized locations. A path mentioned in text grants no access. Never fetch linked content automatically. Deduplicate local bytes by SHA-256 with reference tracking. Show a placeholder with a reason when unavailable.

**Search.** Use the hybrid retrieval rules in §13. One query covers native chats, indexed sources and independent copies. Provide phrase, project, source/profile, folder/subtree, participant, model, date range, archived state, pin, attachment and tool filters. Show title, excerpt, match, path and source. Navigate to the exact message and back with state retained. Include a plain Unicode search fallback without FTS5. Make skipped sources and incomplete coverage visible. Remove stale hits on updates.

**Refresh.** Manual refresh is always available. Per connection, offer startup refresh, a configurable periodic refresh and pause. Proposed default after explicit auto-sync opt-in is five minutes while Tablerond runs. A file import is a snapshot unless the user subscribes to an approved directory. Refreshing a Takeout folder checks only downloaded exports. No external polling service.

**Incremental reader.** Use file identity, size, times, source revision and verified prefix/boundary fingerprints. Resume a growing uncompressed file at the last complete record. Defer an incomplete tail. On truncation, replacement, divergent prefix or recompression, rebuild just the affected unit, streaming compressed blocks. A complete rescan verifies content beyond fast metadata checks. Submit every connection's changes to the shared writer in §12. Commit records, authoritative links, invalidations, indexing jobs and the cursor atomically. Show pending coverage until derived indexes catch up.

**Conflict policy.** Identical input is a no-op. A revised message retains its prior version in copy mode. A source deletion marks the origin missing and cannot erase a retained copy. An incomplete scan cannot infer deletions. Missing IDs use source-scoped fingerprints and occurrence order, with uncertain collisions quarantined for review. A transfer receipt links a returning conversation to its exported selection and suppresses automatic re-export loops.

<a id="s7"></a>

## 7. Continue in Tablerond or send to a team

The history reader offers Continue in Tablerond, Give to team, Open in…, Export and Show origin. Allow a complete conversation, a message range, a branch through a selected turn, individual decisions, or a selection across chats. A multi-selection preview lists each origin, exclusions and order. The owner can reorder and remove items before confirming.

**New discussion.** Choose a destination project, conversation mode, participants, roles, first speaker, budget and next question. Create a paused native conversation with a labelled, immutable history segment and provenance links. Preserve historical speakers for display without registering them as active participants. A fresh chat has no inherited provider approvals, web flag, queued turns, native session IDs or work grants. No call before an explicit send. Existing conversations stay unchanged.

**Team input.** Add a Library tab to the existing Team setup alongside saved discussion inputs. Allow one or more conversations, excerpts, decisions and specific files. Show source, version and receiving profiles per item. Snapshot the selection into the brief only after normal preflight and owner confirmation. Rechecking preflight rejects changed input or permissions. Previous delivery acceptance cannot become an active assignment.

**Disclosure.** Treat imported context that may quote files or diffs as derived material. Enforce both file and Git permissions for that category at every downstream handoff, including forks, summaries, workspaces and team management. Preserve tighter source restrictions. Show the final permitted packet per recipient, including omissions. If no recipient is eligible, keep the draft. A project association never grants cross-project sharing. Cross-project transfer requires an explicit list of origins and destination with fresh review.

**Context size.** Show exact selected bytes, known or estimated tokens, recipient limits and known cost before sending. Count the complete assembled prompt, including rules and user question. Respect existing Team and chat limits. Offer a smaller selection, versioned chunks where supported, or an owner-reviewed brief. Do not silently drop early history, split a request into paid calls or generate a summary via a model. An offline outline of selected decisions and open items is available without a model.

**Project memory.** A new chat or Team brief can use the reviewed selection in §14. Include the exact versions of supporting passages, their origin and permitted scope. Corrections can refresh a draft after review. Preserve the history of what was actually sent.

<a id="s8"></a>

## 8. Open the exported conversation in another client

**Primary use case.** From a Tablerond chat select Open in → Codex, Claude Code, Antigravity or Gemini. Choose the installed client/profile and destination workspace. Show whether the result will be the original chat, a new branch or a new conversation carrying selected context. Opening the client must preserve the owner's ability to ask the next question. A downloaded document by itself does not satisfy this action.

### 8.1 Three distinct results

1. **Open original.** Available for an exact, existing source conversation verified against the connected local profile and workspace. Open it through its supported interactive interface. No extra prompt is sent. Show any newer source turns and local changes outside the original. Never pick “last”, a numeric position, a title match or an ID trusted solely because it appeared in an archive.

2. **Continue in a branch.** Where the client supports it, fork the verified original at the requested turn or at its current end. Preserve the original. If the exact split cannot be expressed, offer the selected range as a new context conversation. Do not include later messages without consent. Local Tablerond additions are previewed as a separate delta.

3. **Continue with context.** Required for conversations created in Tablerond, mixed-source selections, transfers between different products and unavailable originals. Create a fresh conversation in the destination through a supported flow. Carry the visible history or an explicitly chosen subset as labelled reference material. Show the original speakers, order, branch, decisions, pending questions and the owner's next request. The destination may keep this as one context message or attachments. Do not claim to recreate its native turn-by-turn timeline.

### 8.2 Destination contracts

**Codex.** Use a supported [desktop link](https://learn.chatgpt.com/docs/app/commands) for an existing local chat or an unsent new composer where available. CLI alternatives are explicit-ID resume and fork. For a new conversation with confirmed first send, use the [documented structured output](https://learn.chatgpt.com/docs/non-interactive-mode), verify the returned thread and open that exact conversation interactively. Confirm interoperability between the CLI and desktop installation. A link contains no transcript, private filename or credential.

**Claude Code.** Use the [interactive resume and fork options](https://code.claude.com/docs/en/cli-reference) on an existing verified conversation. When creating a new continuation with an approved first send, pass reviewed context through standard input and use the [structured session result](https://code.claude.com/docs/en/headless) to reopen that conversation interactively. Verify persistence. A client with history disabled may support a live draft but cannot promise reopening. Never write artificial vendor transcripts.

**Antigravity.** Use its [conversation picker or exact CLI ID](https://antigravity.google/docs/cli/commands/resume/) when that installation recognizes the conversation. The App-to-CLI flow can create a copy after a native confirmation. Mark it as a new branch with its own identity. For a Tablerond conversation open a new interactive destination, present the reviewed packet or supported attachment, and require confirmation before any initial prompt. Avoid automatic edit or auto-accept modes.

**Gemini.** For [Gemini CLI](https://geminicli.com/docs/cli/session-management/) resolve the project and full session ID when the installed version supports it. For a new CLI conversation use the reviewed packet. For Gemini Apps, open the official site or the owner's verified original conversation link, with a separate copy or download action for the reviewed text/file. The owner attaches and sends it. Treat this as assisted continuation, without automatic account access or any promise that the site accepts Tablerond archives.

### 8.3 Confirmation and recovery

The default is an unsent draft. When direct draft transfer is unavailable, show two explicit alternatives — open the client with a packet ready for manual insertion or approve a first model request when the adapter supports verified continuation. Before a chargeable operation show destination, model when known, exact text, files, exclusions, cost or unknown cost, and proposed next step. Offer Cancel. Never copy text to the clipboard without a click.

A new external conversation belongs to the external client and follows its permissions. Do not silently switch profiles, grant new access or run project jobs. The automated first request must use a supported, isolated, text-only path. If unavailable, offer assisted continuation. Post-launch user actions in the external app are outside Tablerond's controls.

Track Prepared → Approved → Open requested → Open verified, or Sent → Conversation verified → Open requested. Record Cancelled, Failed and Unknown independently. Launching a process proves only an attempt. A validated conversation ID establishes creation. Focus and reading need separate evidence. On an uncertain send, do not resend. Reconcile with the destination or ask the owner. Retry opening the verified result without paying twice. Remove temporary packet files after use or explicit expiry.

**Continuation packet.** Capture a revision-bound ordered selection of conversation IDs and message ranges, the anchor, source labels, exact messages, included attachments, approved brief, outstanding questions and next user request. For multiple threads use explicit boundaries and preserve each thread’s order. The owner chooses a combined continuation or one destination per thread. Never launch a batch of model calls merely because a folder was exported.

<a id="s9"></a>

## 9. Export from Tablerond

**Scope.** The same export action works for a single message, a range, selected chats, a complete branch, a folder, a project with several roots, a source, search results or the entire library. Make “selected results” and “all matches” distinct. For changing search results, freeze the selected set at review. Include or exclude archived items, subagents, ancestors, descendants, shared history and files separately. Show a count for each.

| Output | Use | Preserved |
| --- | --- | --- |
| HTML | Offline reading and printing | Navigation tree and anchors, authors, dates, code, decisions and optional local attachments. Static pages, no remote assets. |
| Markdown | Review, documentation and model context | UTF-8 files with relative links, explicit speaker names, code fences and branch notes. |
| JSON | Data exchange | Versioned structured records, relative references, identifiers local to the export, provenance, coverage and optional usage. |
| Tablerond archive | Restore on a second installation | Selected hierarchy, materialized history, versions, links, presentation settings and included file bytes. |
| Open in… | Continue work | Verified original, supported fork or new conversation with approved context under §8. |

**Audience presets.** Private transfer preserves the selected structure and available content. Sharing defaults to visible user/assistant text, minimal labels and relative links. Handoff defaults to selected messages, decisions, open questions and a separate next task. Tool details, raw diagnostics, absolute paths, contact details in metadata, attachments and usage are off by default for sharing and handoff. Historical content can quote sensitive data. Offer review, exclusion and per-export text replacement without changing the source. Never promise automatic anonymization.

**Review and save.** Show recipient or local destination, layout, version, known bytes, visible excerpts, selected files, redactions, duplicates, omissions and unavailable branches. Recheck the selection digest on confirmation. Standard single-chat downloads remain compatible. For multiple readable files offer a ZIP with an index and stable relative names. Keep paths short across Windows, macOS and Linux. Preserve original display names in the index. Do not overwrite another export or silently convert an incomplete archive into a complete one.

**Delivery receipt.** Report exported counts, skipped objects and reasons, total bytes and SHA-256 for completed files. Distinguish an archive built, a download requested, a file verified on disk and a conversation opened. Provide Retry for missing files and locate the originating selection. No automatic external upload or publication.

<a id="s10"></a>

## 10. Portable archive and restore contract

One versioned exchange model serves indexing, copies, handoff and restore. A portable history archive is a ZIP64 container with an explicit format identifier `tablerond.chat-library` and integer schema version `1`. Use UTF-8 and UTC timestamps with optional original offsets. The following is the logical layout.

```text
manifest.json
projects.jsonl
folders.jsonl
chats.jsonl
relations.jsonl
knowledge.jsonl
messages/<chat-id>/<part>.jsonl
attachments.jsonl
blobs/sha256/<digest>
index.html
```

**Manifest.** Include archive UUID, schema, writer version, time, selection and redaction policy, coverage by source, object counts, completeness, omitted reasons and a list of archive entries with type, sizes, record counts and SHA-256. Checksums cover uncompressed bytes except the manifest itself. The receipt covers the final container. Checksums detect corruption without proving authorship. Readable index is optional.

**Portable records.** Projects and folders carry stable portable IDs, parent, display order and optional root labels. Chats carry portable IDs, source kind, display metadata, status, placement, version and message part ranges. Relations carry endpoints, kind, evidence, optional message anchor and an unresolved marker for excluded parents. Messages carry scoped IDs, order, author, timestamps, kind, text, file links, supersession, usage and completeness. Files carry display name, size, kind, digest, availability and an optional blob reference. No active native session reference can be recovered from a portable ID.

**Round trip.** Resolve approved indexed content during export so the destination can read it offline. If required content is missing, offer Reconnect, Exclude, or Save partial with an explicit list of gaps. Include referenced common history or declare precisely what is absent. Only the portable archive guarantees reconstruction within its selected scope. HTML and Markdown are readable representations. Structured JSON restores only fields and content present under a supported schema.

**Restore preview.** Validate schema, names, member types, hashes, sizes, free space, counts, references, duplicate IDs and cycles before publishing anything. Reject absolute paths, traversal, links, duplicate normalized names, unsafe expansion and unsupported mandatory features. Read by internal identifiers into private staging. Never extract into an existing project. Show conflicts and the planned tree before owner confirmation. An incomplete archive can be structurally valid with declared omissions. Corruption is an error.

**Merge.** Offer restore into a new group or explicit mapping to existing projects. Match portable ID and version first. Equal versions are skipped. Changed copies offer keep both, keep local, or add an incoming revision. Content-only similarity is a suggestion. The first restore saves a receipt. Repeating the same restore adds nothing. Roll back only untouched objects from that receipt. Preserve subsequent edits and references. All source connections start disconnected. All new discussions require fresh permissions.

**Private transfer.** Exclude credentials, cookies, account data, launcher keys, executable grants, system prompts, jobs and provider settings. Warn before a plain archive. For password protection use a reviewed authenticated encryption implementation in the desktop client with versioned parameters, bounded blocks and authenticated ordering and completion. Validate the entire result before publishing. Keep the password out of logs, the library and command arguments. Never downgrade to plaintext. Preserve compatibility with existing encrypted Team backups using test vectors from the previous release (§11).

**Compatibility rule.** Refuse unknown mandatory fields or newer incompatible schemas with a readable explanation. Ignore declared optional extensions while preserving them where supported. Restore graph equality by portable IDs, edge kinds, anchors, ordered message digests, display overrides and file hashes, regardless of remapped local paths. Never replace a live source catalogue or a running Team during restore.

**Knowledge in transit.** A private archive can include a declared optional `knowledge.jsonl` with selected nodes, evidence, confirmed relations, decision history and their portable IDs. Preserve only references within scope or explicit unresolved placeholders. Keep proposals separate and opt-in. Exclude search caches, embeddings, model weights, raw database files, local paths and running work. Restore provenance without activating local permissions or treating a past approval as a new decision. Rebuild derived indexes only under the destination's choices. Archives without the knowledge member remain valid.

<a id="s11"></a>

## 11. Native desktop workspace

**Primary client.** Launch a single full PySide6 window. Use Qt Widgets for the shell, menus, editors, views and dockable panels. QML is optional for specific visualizations after a prototype shows a benefit. Normal desktop use requires no browser, embedded web engine, HTTP listener or second launcher window. A user action can still open a website, another client or an exported file.

```text
Projects / Sources    Chat tabs / Split view    Participants / Context
Search / Graph        Files / Git / Reviews     Teams / Analytics
Jobs · Active agents · Indexing · Usage · Storage
```

**Work layout.** Open multiple discussions as tabs. Support side-by-side or stacked views, detachable tabs and independent project or chat windows. Dock, float, resize and hide panels. Persist per-workspace geometry, tab order, selection, zoom, drafts and reading positions in portable data. Restore safely after display changes. Provide Reset layout. Multiple views of one chat share its state. A conflicting draft is recoverable and a repeated click cannot duplicate a send.

**Daily use.** Global search, project tree and source manager remain reachable from every window. Provide native file and folder pickers, drag-and-drop with a destination preview, multi-selection, keyboard navigation and configurable shortcuts. Offer optional system-wide shortcuts and file-manager actions where supported, with explicit enablement, conflict reporting and removal. Portable mode makes no automatic OS registration.

**Reading and review.** Preserve text selection, Markdown, literal source, tables, highlighted code, copy, quotes, pins, decisions, search highlights and per-message navigation. Page long histories without losing the reading position during streaming. Show attachments, files, compared versions, full Git previews, changed-line navigation and download of the original bytes. Retain the review rules for invalid encoding and formatting controls. Viewing content never executes it.

**Lifecycle.** Distinguish closing a tab, hiding a window, working in the background and quitting. When work is active, offer return, stay running where supported, or stop and quit. Closing a view never confirms work. Provide tray or platform equivalent, restore, user-controlled notifications with private previews off by default, task progress and an explicit Quit. When background visibility is unavailable, keep a visible window. Restart restores views and pending review information without resubmitting jobs.

**Execution.** Only the GUI thread touches widgets. Pass typed Python requests and immutable results or signals across threads. Run I/O and network operations in bounded workers, CPU-heavy parsing and embeddings in cancellable processes or native workers. A late result carries its request, project, revision and window identity. Ignore stale UI deliveries without losing an already committed result. All actions pass through the same Python policy and audit logic.

**Transition from 0.10.0.** Map each previous command to a native action and regression check, including CLI setup, API consent, chat modes, summaries, workspaces, approvals, Teams, accounting, backups, updates, help and exports. Preserve native chat keys and translate existing local chat routes into internal navigation. Only an explicit compatibility launch may start the old authenticated local UI. Offer an explicit migration path for browser-only drafts through the original client. Never read a browser profile directly.

<a id="s12"></a>

## 12. SQLite, the write queue and durable storage

**Authority by data type.** Existing project chat files remain authoritative for native history. Never rewrite a project merely to populate the library. Vendor stores remain authoritative for linked records. SQLite owns library placement, mappings, retained snapshots, revisions, confirmed knowledge, receipts, cursors and durable job state. Text and vector indexes, graph layouts and previews are rebuildable. Keep attachments, large exports, archives and build artifacts in managed files referenced by digest.

**Access model.** One writer owns a bounded queue per writable catalogue across all windows. A second process hands off to the existing owner through local OS facilities or opens an explicitly read-only view. Use a recoverable interprocess lock and verify exclusive ownership after a crash. Separate short-lived reader transactions support navigation, searches and analytics. Use WAL for local storage, foreign keys, bounded busy waits and explicit checkpoint monitoring. Keep the active database on a local volume. Never share a live WAL database through file synchronization.

| Priority | Examples | Required behavior |
| --- | --- | --- |
| Critical | Revocation, cancellation state, budget reservation | Signal stop immediately. Persist critical state before authorizing a dependent action. |
| High | Owner messages, completed replies, approvals | Durable acknowledgement, no silent loss or duplicate send. |
| Normal | Settings, project mappings, import and sync | Commit complete units and expose progress. |
| Background | Text index, embeddings, graph proposals, statistics | Batch, coalesce redundant jobs, pause and resume. |

**Scheduling rules.** Priorities order ready operations only. Preserve causal order within an object, recheck expected revision and use idempotency keys for retries. Reserve capacity for critical work, promote waiting jobs fairly and cap batch time. Under load throttle producers and expose queue age, backlog and failed writes. Run no model call, network wait, file scan or embedding computation inside the write transaction. Stop must reach running processes independently of the queue.

**Consistency.** Existing budget and approval ledgers keep their ownership and locking rules until an explicit, tested migration. Do not duplicate their authority in SQLite. For changes spanning files and the catalogue, stage bytes, verify hashes, record intent and publish references only for complete files. Reconcile interrupted operations on startup. A missing or stale index can be rebuilt from the authority. Never replay a paid or irreversible operation solely from a queued entry.

**Recovery and portability.** Use a consistent SQLite backup plus the matching file manifest and referenced blobs. Verify restore into a separate directory before replacing a library. On clean exit finish acknowledged writes, persist resumable jobs, checkpoint and close handles before reporting the SSD ready for removal. On low space, read-only media or unexpected removal stop new writes, preserve recoverable state and show the affected operation. Never create an empty replacement on a different drive automatically.

<a id="s13"></a>

## 13. Hybrid search and local embeddings

**User experience.** Offer Exact, Meaning and Hybrid with the filters in §6. A quoted phrase or identifier can require an exact match. Each result identifies the source, revision, matched passage, date, speaker and why it appeared. Offer Jump to message, Show neighbours, Open graph and Add to context. Make it clear which sources were searched and how much has been indexed.

**Example.** A search for “speed up keyboard note entry” should retrieve an authorized discussion of reducing keystrokes even if the wording differs. A search for an exact filename should put matching paths first. The reader can open the passage, inspect the decision and follow its linked implementation and tests.

**Text.** Index authorized messages, titles, decisions, filenames and explicitly selected textual attachments with SQLite FTS5. Preserve original text and offsets separately from normalized search keys. Test terms and phrases, Cyrillic, mixed scripts, languages without spaces, code punctuation, file paths and short substrings. Use a literal comparison or targeted scan when tokenization cannot represent the query. A missing FTS5 feature must be visible and retain a working Unicode fallback.

**Meaning.** A separate optional package supplies a multilingual embedding model and its local runtime. Support CPU-only inference. The application downloads the pinned package and model when the owner chooses Install (maintainer decision, see §15), and an offline machine can install the same verified files from a folder. Display source, version, license, download size, estimated index size and available space before installation. No download without the owner's action, no paid API, network fallback or GPU requirement. Without the package, text search, confirmed graph links and manual selection remain usable. Explain when Hybrid is using only the available methods.

**Segmentation and identity.** Split along messages, paragraphs and code boundaries with bounded overlap. Retain the project, chat, source revision, turn, role and original character range. Deduplicate overlapping results without merging distinct messages. Cache by authorized scope, content digest, model and tokenizer version, segmentation rules, dimension and normalization. Encode the query with the matching configuration. Publish only a complete compatible index generation. Never compare vectors from different model spaces.

**Ranking.** Apply project, source and access filters before retrieval, before graph expansion and again before presentation or sharing. Combine ranked text and semantic lists by reciprocal rank fusion as the initial baseline. Promote exact code and filename matches. Expand a bounded neighbourhood using eligible, evidence-backed links. Collapse duplicate passages and cap repeated results from one chat. Expose the match explanation and allow comparison with text-only results. No similarity score alone proves a fact, a conflict or a relationship.

**Updates and removal.** Process new and revised fragments incrementally, throttle CPU and memory, pause during foreground work and resume after restart. A changed revision, exclusion, deletion or revoked scope immediately invalidates obsolete hits, graph suggestions and prepared context. Physical cleanup can follow in the background with visible status. Allow per-source rebuild and clearing of text caches, vectors and derived data without deleting originals. Uninstalling model weights and clearing an index are separate choices.

**Selection experiment.** Compare feasible multilingual-e5-small, multilingual-e5-base, BGE-M3 and Qwen Embedding variants. Include FAISS, USearch and a compatible SQLite vector extension as candidates alongside an exact small-sample baseline. Select one supported default combination after testing packaging, licensing, native dependencies, CPU throughput, working memory, disk, incremental updates, deletion and retrieval quality on the three operating systems. Record rejected options. No candidate name commits the release to distributing it.

**Capacity planning.** Raw vector bytes equal fragment count × dimension × bytes per element. A million 384-dimensional Float32 vectors need about 1.54 GB before index overhead. Include metadata, retained generations, temporary rebuild space and the model in the estimate. Evaluate quantization against the same relevance set before enabling it.

<a id="s14"></a>

## 14. Knowledge graph and project memory

**Questions the graph must answer.** Who proposed and approved a decision? Which alternatives were rejected and why? What work implements it? Which file, commit, test and release contain evidence? What replaced it and which tasks depend on it? Provide a path back to each original message or document. Where evidence is missing, show the gap.

```text
Chat → proposal → owner decision → task → file → commit → release
                  ↳ alternatives     ↳ verification → result
```

**Objects.** Extend the chat graph in §5 with projects, folders, branches, messages, models, agents, teams, runs, tasks, decisions, alternatives, hypotheses, issues, documents, files, commits, releases and verification results. Keep stable IDs, scope, revision, state and source references. A model and its individual seat have separate identities. Represent external code and Git records only within owner-approved scope.

**Relations.** Use indexed SQLite node, edge and evidence tables with lookups in both directions. Each edge stores source, target, type, scope, evidence and anchor, author or producing rule, revision, creation time, status and validity interval. Support contains, discusses, proposes, approves, rejects, depends on, implements, changes, verifies, included in, contradicts, supersedes and the lineage types from §5. Keep folder containment acyclic. Use bounded recursive SQL or iterative traversal with visited IDs for knowledge relations that may contain cycles.

| Origin | Evidence | Effect |
| --- | --- | --- |
| System-confirmed | Direct source relationship, recorded action, matching verified identifier | Display the factual relationship and evidence. A link to a test does not establish that it passed. |
| Owner-confirmed | Explicit creation, confirmation or correction | Retain author, time, rationale and previous versions. Allow withdrawal. |
| AI-suggested | Similarity or interpretation with supporting passages and model version | Distinct appearance, review queue, accept, edit, reject or defer. Suggestions cannot grant authority or silently enter shared context. |

**Decision history.** Track proposed, accepted, rejected, disputed, superseded and withdrawn states separately from link origin. Keep reasons, supporting and dissenting passages, responsible actors and the superseding decision. A quoted acceptance or historical approval never authorizes a live action. Show outdated and disputed items separately. Do not silently select a winner where sources disagree. Preserve a rejected suggestion against repeated proposals from unchanged evidence.

**Graph view.** Start at the current object. Expand one neighbourhood at a time with depth, node and edge limits. Provide zoom, pan, focus, collapse, back, filters by type, date, status, project and origin, path explanations, timeline, inbound dependencies and jump to evidence. Provide a synchronized keyboard-accessible tree or list. Labels and line styles supplement colour. Avoid loading the entire graph into a window. Show when further nodes are available.

### 14.1 Building a context selection

1. The owner selects a project, task, recipients, permitted sources and size or cost budget. Default to one project. Retrieve passages through §13 and expand eligible links. Follow accepted corrections and identify prior rejections. Respect source access, Team memory scope, expiry and revocation. Never promote private team memory to global memory automatically.

2. Build an unsent selection grouped into current decisions, evidence, relevant discussions and documents, rejected alternatives, conflicts and open questions. Mark quotations and distinguish historical material from the new instruction. Exclude superseded guidance from active instructions. A conflict stays visible. Every assertion has a clickable origin or an explicit uncertainty label.

3. Preview exact text and files per recipient with explanations, omissions, token estimates and known or unknown cost. Allow pinning, exclusion, reordering and recomputation. Offer the same selection to a new discussion, a team or an export under §§7–9. No paid summary, automatic external search or transmission is implied.

4. Bind approval to the selection, recipients, limits and evidence revisions. Recheck immediately before sending. If a source changes, access expires, an approval is withdrawn or the budget no longer fits, block the affected send, show the difference and require renewed review. Keep a receipt for the actual disclosure. A changed model or closed conversation does not erase the local decision trail.

<a id="s15"></a>

## 15. Integration, privacy and operating limits

**Private storage.** Use SQLite in `config.storage()/library/`, separate demo and live databases, content-addressed file storage and private staging. Keep the existing project chat format and old links. Respect TABLEROND_HOME and the selected portable data root for settings, drafts, model packages, caches, staging and indexes. Assign stable local keys to native folders without requiring writes on discovery. Opening a library with no sources must not modify providers, registered projects or old chats. Avoid writes to vendor stores, installation folders and profile settings.

**Model.** Separate connections and capabilities, logical projects and roots, source objects and revisions, placements and overrides, typed edges, messages and parts, file references and blobs, search documents, sync cursors, job state, receipts and suppressions. Use indexed unique source identities, versioned schema migrations, a recovery copy before changing a populated database and transaction boundaries that keep the previous version readable. No unrelated project data in the catalogue.

**Separation of responsibilities.** Source adapters read authorized inputs. Library services own organization, search and graph operations. Exchange services freeze selections, validate archives and record handoffs. Existing Python logic owns participants, work, Teams, accounting, permissions and dispatch. Extract reusable services from current Python routes and browser-only behavior. Neither Qt widgets nor an optional compatibility client may bypass application checks or write directly to the catalogue.

**Application interface.** Provide paged queries for sources, tree, timelines, search, graph and jobs. Separate commands for connect, preview, confirm, sync, cancel, organize, disconnect, index, export, restore and handoff. Bind single-use confirmations to purpose, selection, recipients, project identity, content revisions, options, expiry and current instance. Recheck before acting. An optional HTTP adapter retains existing loopback, Host, Origin and per-run authentication checks. It is never required by the desktop client.

**Operations.** States are queued, running, waiting for decision, completed, partial, cancelled, failed and outcome unknown. The UI shows progress, warnings and retry for a specific unit. One recoverable reader error must not stop unrelated projects. Keep logs limited to counts, durations, connector versions and generic errors. Demo mode uses synthetic data only unless the owner explicitly selects test fixtures. No automatic discovery of private histories in demo or CI.

**Dependency policy for implementation.** Replace the standard-library-only rule for this release with a reviewed allowlist. Keep the standard library where sufficient. Limit additions to Qt, archive interoperability and the optional inference/index stack with justified transitives. Pin versions and hashes by platform, document purpose, license, redistribution, offline installation, update and rollback. The application itself downloads an optional component when the owner clicks Install: HTTPS from the pinned URLs only, resumable, cancellable, verified by SHA-256 before use, never in the background (maintainer decision). Validate standalone builds without system Python or network installation. Include a way to verify an update before replacement and recover the last working package. AGENTS.md records this decision. All existing privacy, quota, authorization and release rules continue to apply.

**Compatibility.** Require Python 3.14+ for source and standalone packages, with documented application dependencies. Full compressed Codex support uses the [standard-library Zstandard decoder](https://docs.python.org/3/library/compression.zstd.html), introduced in Python 3.14. If a runtime build lacks that module, read all supported uncompressed inputs, show the exact number requiring a decoder and explain how to open the same data with a compatible runtime. Never silently omit compressed chats. Launchers, READMEs and CI already require 3.14.

**Large libraries.** Stream parsing, hashing, compression, copying and search. Treat a long line, a media payload and a full transcript as different units. Page the reader around an anchor, decode large records in bounded buffers and stage oversized media separately. The existing 128 MiB native chat limit, 300,000-byte text attachment limit, 5,000,000-byte image limit and 256,000-byte Team prompt limit apply where those features are used. A library may exceed them. Transfer through reviewed selections and bounded chunks instead of raising existing limits.

**Proposed performance targets.** With a warm catalogue on a documented reference machine, target p95 under one second for a first tree page and under two seconds for a first indexed search page. Show scan progress within two seconds and accept cancellation without freezing navigation. Benchmark 10,000 conversations, one million messages, a 350 MiB transcript, compressed equivalents and a 1,000-level tree. Record cold and warm runs, memory, disk, byte counts and timings. Review these targets before measuring.

**Search quality.** Freeze an independent labelled set before choosing models or tuning ranks. Include Russian and English paraphrases, cross-language matches, multilingual titles, identifiers and paths, similar but unrelated decisions, replaced decisions and queries with no answer. Compare text-only, semantic and hybrid results on identical scopes. Report recall at 10, rank of the first correct result, exact-match regressions, false suggestions and latency by query group. Require hybrid retrieval to improve paraphrase recall over text alone, retain exact-identifier test results and show zero out-of-scope passages in the acceptance set.

**Concurrent load.** Repeat the eight-producer, 320-write test for at least five runs on fixed media and then during import, search and embedding. Record throughput, median, p95, longest wait, queue depth, stop response, retries, peak memory and disk usage. Verify every acknowledged operation and ordering after restart. Measure startup, resident memory and package size with and without the semantic package. Separate storage timings from visible end-to-end response. Prior synthetic timings are a comparison point only.

**Platforms and documentation.** Test source and standalone desktop builds on Windows, macOS and Linux, including high DPI, mixed displays, keyboard navigation, focus, accessible labels, narrow layouts, RTL, mixed scripts and long paths. Reuse the 18 language packs. Cover new controls in English and Russian, test fallback in every other locale and update all 18 guides. Align both READMEs, architecture, reference, roadmap, changelog, build workflows, dependency notices and packaging allowlists. Exclude private specs, real transcripts, model caches and test data from distribution.

**One integration pass.** Establish reference fixtures and action parity, isolate reusable Python services, connect Qt and the single writer, then integrate readers, search, graph, context selection, Teams, export and continuation. Validate recovery, packaging, translations and performance against the same candidate revision. This order describes dependencies within one delivery. All four source families and the native client share the gate in §16.

<a id="s16"></a>

## 16. Acceptance for the entire 0.11.0 release

Use a single traceable checklist and one candidate build per OS from the same revision. Each case records the source version, fixture, expected result, observed result and evidence. The following table specifies future checks, without claiming that the implementation already exists.

| ID | Scenario | Required result |
| --- | --- | --- |
| A01 | Upgrade an existing 0.10.0 installation | Native chats, forks, settings, spending records, draft recovery, Teams and old links still work. No source automatically connected. |
| A02 | Codex, multiple roots and sections | Original order, pins, archives, fork and agent edges match the expected graph. An orphan reattaches by exact ID. |
| A03 | Same Codex history as plain and compressed data, then recompressed | One logical chat, same visible message order and counts. Unsupported decoder reported explicitly. |
| A04 | Claude Code with nested agent records, fork, compacted history and tool output | No duplicate human turns, artificial parent chats or fabricated missing content. |
| A05 | Antigravity App, IDE and CLI examples, including legacy records | Verify actual visible text against a readable example. Show metadata-only records and attach an authorized transcript without duplication. Verify a native open where installed. |
| A06 | Gemini CLI JSON and JSONL, a migrated copy and multi-product Takeout | Re-import is stable. Only selected Gemini content enters the library. Unknown conversation groupings stay unassigned. |
| A07 | Drive-letter change, alternate mount, worktrees, identical project names and two accounts | Confirmed aliases reconcile. Unrelated projects stay apart. Workspace and permission boundaries persist. |
| A08 | Move, rename, reorder, pin, archive, undo, disconnect and reconnect | Both projections preserve one identity. Source hierarchy and owner layout remain independently recoverable. |
| A09 | Concurrent refresh, partially written tail, rotation, deletion, disk full and interruption | No partial publication, phantom deletions or duplicate events. Resume at the last committed version. |
| A10 | Unicode, RTL, code, images, unavailable attachments, search and exact navigation | Correct speaker, highlight, result anchor and return position. Missing data remains labelled. No automatic external fetch. |
| A11 | Mixed sources → native discussion → team | An unsent draft and approved source versions are preserved. Ineligible recipients receive nothing. Team acceptance and transfer remain separate. |
| A12 | Export a range, branch, project and library in each applicable format | Verify order, branch boundaries, links, selected files, exclusions and redactions. Read HTML offline. Existing single-chat downloads still work. |
| A13 | Restore an archive on another computer twice without source programs | Same portable graph, ordered messages, timestamps, markers and file hashes. No added duplicates or active permissions. |
| A14 | Bad password, interrupted download, damaged or newer unsupported archive | Reject before publication. Preserve the previous library and explain recovery. |
| A15 | Verified native originals and supported forks in each client | Correct conversation opens in the intended profile and directory. No automatic extra message. The fork leaves its original unchanged. |
| A16 | A Tablerond-only conversation → each of the four destinations | The owner can ask a follow-up based on the selected content. Verify a distinctive synthetic fact and the absence of an excluded fact in the packet. Record exact, linked, assisted and unavailable modes separately. |
| A17 | Original changed, wrong installation, disabled persistence, unknown send result or failed window opening | No implicit fallback, duplicate spend or fabricated confirmation. Retry only the appropriate step. |
| A18 | Return a continued conversation to the library | One new linked branch with correct lineage. Repeated synchronization creates no copies or sends. |
| A19 | Cold and warm large-library tests, two windows, interrupted indexing | Measure §15 targets on the reference machine. Navigation, cancel, restart and independent chat work remain available. |
| A20 | Windows, macOS and Linux, source and standalone, all locales | Verify native paths, compression, launch, file dialogs, keyboard, layout, archive compatibility and packaged guides. Record untested combinations. |
| A21 | Codex branch and Claude Code review → Tablerond with Gemini → Team → Antigravity → refresh → archive → second machine | The same selected decisions and branch anchors survive. One new continuation, no unapproved transmission, no change to project files. |
| A22 | Desktop launch with no browser or network, local HTTP port occupied | Main window opens. Local chat reading, library, graph, settings, help and archive operations work without a listener or WebView. |
| A23 | Two windows, split tabs, floating panels, display removal, restart and conflicting drafts | Layout and selections recover on available displays. No lost draft, duplicate send or wrong recipient. |
| A24 | Long Markdown conversation, code, table, RTL, file drop, native Git review and 0.10.0 commands | Verify feature parity, literal text, clipboard, navigation, exact diff and identical owner approval requirements. |
| A25 | Background work, tray, notifications, stop and quit during heavy indexing | UI remains responsive. Stop reaches workers immediately without waiting for the writer. Closing a view never grants consent. |
| A26 | Eight concurrent producers, competing priorities, two instances and process restart | Exactly one writer. No lost acknowledgements, duplicate charges, incorrect ordering, starvation or silent overflow. Capture §15 measurements. |
| A27 | Interrupted publication, consistent backup, SSD removal and remount | References and files reconcile. Restore verified data and job positions. No automatic replay of external actions. |
| A28 | No model, offline model installation, CPU-only search, model change and removal | Baseline search works throughout. Incompatible vectors never mix. No unapproved network call or automatic GPU requirement. |
| A29 | Text, semantic and hybrid searches on the same independent relevance set | Meet §15 quality checks. Explain each match and open the correct passage, including code and multilingual results. |
| A30 | Revocation, removal, source correction and index clearing during search | No stale snippets, vectors, graph suggestions or context packets are exposed. A clean rebuild matches the permitted source set. |
| A31 | Decision → task → file → commit → test → release, including a cycle and missing evidence | Traverse in both directions within limits. Show source anchors, evidence gaps and affected tasks. |
| A32 | Suggested, rejected, confirmed, disputed and superseded knowledge | Preserve origin and history. No inferred fact is silently approved. Withdrawn or replaced instructions stay outside current guidance. |
| A33 | Select a new Team task using prior decisions across sources, then change a permission or budget | Review exact evidence and cost per recipient. Stale approval fails. Rebuild only with permitted sources and fresh confirmation. |
| A34 | Restore private knowledge and legacy Team backups in the standalone client | Verify graph equality, file hashes, exclusions, old backup compatibility and no browser or inherited grants. Rebuild indexes by choice. |
| A35 | Clean install, dependency audit, offline upgrade and rollback on each OS | The base application and optional model package are independently verifiable. Preserve user data and verify the previous database revision can be recovered. |

**Release evidence.** Run the full Python, native Qt and retained compatibility suites plus connector fixtures, migration, restore and end-to-end UI checks. Use synthetic transcripts and stand-ins in automation. For actual client checks, use controlled local examples and respect model-call limits. A mock cannot establish native interoperability. If a capability cannot be tested, mark it unverified. A source badge, metadata-only listing or file download cannot substitute for a promised working import or continuation.

**Owner acceptance.** Present one matrix covering all sources, destinations, supported formats and operating systems with actual evidence, remaining limitations and any cost. A required mode that fails remains open. Any narrower release needs an explicit owner decision. Reviewing this specification does not authorize real data migration, external sends, publication or replacement of existing releases.
