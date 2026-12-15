# Roadmap

The open items below are ideas for future versions.

## Team mode

[Architecture](ARCHITECTURE.md#teams) · [Guide](REFERENCE.md#teams)

Version 0.9.0 includes a working subset of each milestone.
See the [changelog](../CHANGELOG.md) for shipped features.

| Milestone | Available | Remaining work |
| --- | --- | --- |
| 1. Authority | Offline simulation, grant checks, review and metering | Apply the full management protocol and staffing presets in live runs. |
| 2. Reports | Reusable teams, exact previews, meetings, objections, independent review, CLI metadata | Verify live provider behavior, model identity and additional adapter isolation. |
| 3. Copies | Git and directory copies, twelve tools, protected checks, source ZIPs and owner transfer | Larger and binary inputs, wider platform and fault-injection coverage. |
| 4. Execution | Parallel reports, bounded Team edits, explicit reassignment and integration | Independent concurrent writers, delegated hiring, verified process isolation for project jobs and additional resource policies. |
| 5. Continuity | Scoped notes, checkpoints, encrypted backups, inert import, observer and history | Automatic milestone coverage, policy-aware migration and more granular recovery and retention. |
| 6. Planning | Local forecasts, usage breakdowns and optional scheduling by observed duration | Comparable staffing and effort data, verified recommendations and broader optimization. |

## Implemented for 0.8.2

Desktop discovery checks Windows user and system paths and Codex Desktop installations.
A shared file picker covers built-in and custom CLI participants, including the Gemini preset.
Model dropdowns include manual entry and a separate model choice for additional seats.

## Implemented for 0.8.1

Standalone downloads include the Python runtime and a desktop launcher. One portable ZIP covers
all supported desktop systems. The Windows installer offers a shortcut and keeps local data on removal.

## Implemented for 0.8.0

OS-protected credential persistence is opt-in. Project-specific API access supports exact request review,
one approval per active chat and free discussion, with separate switches for attachments and Git data.
The simplified UI has an offline user guide, localized control messages, separate interface and discussion
languages and right-to-left layout. Both Chinese scripts are included among 18 locales.
Portable archives cover Windows, macOS and Linux. A manual release workflow tests the packages and native key storage on all three platforms.

## Implemented for 0.7.0

Direct text API participants can join CLI participants, summarize a chat or act as arbiter. The
[connection catalog](API_PROVIDERS.md) includes cloud services, regional endpoints, routers and local
servers. Profiles have per-run credentials and separate daily call and estimated USD limits.

## Implemented for 0.6.2

The security update covers authenticated transfers and drafts, safe history and attachment handling,
bounded web requests, demo isolation, shared call limits and review-bound Git changes. The test suite
includes recovery after interruption, stale decisions and failed Git operations. Existing worktrees
without a local ownership record remain available for manual recovery.

## Done in 0.6

Optional work mode: changes in a separate worktree on a new branch; keep, apply or drop.

## Done in 0.5

Notifications, "discuss changes" (Git diff as the topic), budget per chat with spend in the list, fork, context
reset near a full window, roles and topic templates with the same CLI seated twice, arbiter verdict, tasks from
the summary to `PLAN.md` or GitHub issues, commits since the last run, project files as attachments, rename and
delete (to `.trash`), HTML export, sessions for other CLIs. The server is now a package of modules.

## Done in 0.4

Modes (discussion, blind round, ask all), live replies with activity, parallel answers, summary on request and
on consensus, decisions bar and pins, `@name` addressing, answer now, answer again, brief replies, daily limits,
pause on everyone passing, attachments (text, images, web pages), web search per chat, search across chats,
export, drafts, other CLIs as participants with a Test button, privacy notice. Renamed to Tablerond.

## Done in 0.3

Project picker, chat history and continuing stopped chats, project → chats hierarchy, model and effort per
participant, CLI discovery, sign-in from the page, context and quota, English and Russian, responsive layout.

## Next

1. **Work mode on a running test suite**: let the implementer run the project's tests in its worktree (needs a
   safe way to allow a shell there — a separate decision).
2. **`@file` in a message** to attach a project file while typing (the picker exists).
3. **Roles in a running chat** from the panel (the server already accepts them).
4. **Model comparison report**: the same question to several models in *Ask all*, with time, tokens and cost
   side by side.

## Not verified yet

- **Direct APIs** have offline contract tests and a loopback stand-in. Real credentials, model availability,
  live billing, regional restrictions and real local model servers have not been tested.

- **Other CLIs** (the Gemini preset and custom commands, also with sessions) are covered by tests with a stand-in
  CLI only; no real Gemini or other CLI has been tried. Check on a machine that has one.
- **GitHub issues** are created through `gh`, tested only up to the confirmation; try on a test repository.
- **Desktop key stores** need further checks with locked vaults, interactive prompts and different Linux desktops.

## Needs a decision of the maintainer

- **Remote access.** Only through a secure channel; the server deliberately listens on `127.0.0.1` only.

## Left out on purpose

- **Polls and reactions.** Useful when several people share a chat; here there is one user, and the decisions bar
  and pins cover the need.

## Principles we keep

- Work mode starts disabled. Participants edit isolated copies. Only the owner applies changes.
- **Stop** interrupts work. Ordinary chat uses `max_run`. Teams have their own shared allowance.
- Standard library only. The page communicates only with the local server. Cloud participants are optional.
