# Roadmap

## Team mode

[Architecture](ARCHITECTURE.md#teams) · [Operating guide](REFERENCE.md#teams)

Version 0.10.0 connects the six stages to the Team workspace. Release history belongs in the
[changelog](../CHANGELOG.md). The boundaries below matter when selecting a profile or job.

| Stage | Available | Verification |
| --- | --- | --- |
| 1. Authority | Supervised, delegated and hierarchical staffing, individual grants, instructions, skill versions and management receipts | Policy matrix, grade scope, budget approval, revocation and duplicate-request tests |
| 2. Reports | Reusable teams, controlled inputs, meetings, amendments, critical objections and versioned independent review | Stateless API fixtures, panel, delivery and recovery tests |
| 3. Copies | Git and directory copies, twelve tools, text and native proposals, protected checks, retained ZIPs and owner transfer | Disposable repositories, empty folders, interrupted operations and conflict tests |
| 4. Execution | Parallel writers, budget reserves, alternate candidates, handoff and integration | Barrier tests, stop conditions, scoped approvals and independent review |
| 5. Continuity | Scoped notes, automatic checkpoints, encrypted backups, verified restore, observer, alerts and history | Reconstruction, retained disclosure rules, send-time expiry, consent and packaged launcher tests |
| 6. Planning | Forecasts, comparable profiles, reported defects, optional scheduling and staffing choices | Known and missing costs, sample thresholds, branch limits and overlapping intervals |

A confirmed protocol exchange does not certify local process isolation or the actual model
behind a gateway. Exclude adapters that cannot confine embedded operations. Team jobs operate
on selected UTF-8 snapshot data. Arbitrary project code, deployment and signing stay disabled.
Only an owner decision can transfer work. Larger files and binary editing need a separate
storage and review design. See the [operating limits](REFERENCE.md#working-copies).

## Next

- 0.11.0, one release ([specification](CHAT_EXCHANGE.md)). Done: the library catalogue and writer, the
  Tablerond, Codex, Claude Code, Gemini CLI, Gemini Apps and Antigravity connectors, projects and
  organization, exact search with the optional meaning interface, the knowledge graph and context
  selection, export, the portable archive and restore, copies and mirrors, Continue in Tablerond, Open in
  and the Library tab, the pinned optional components (encryption, the desktop runtime, the local embedding
  model) and the PySide6 desktop window with every page action. Left: the §15 performance runs, and the
  desktop window's tests on macOS and Linux to mark the parity rows verified (`docs/PARITY.md`).
- Extend project test and build profiles only where process, file, network and resource
  isolation can be enforced and termination verified on the target operating system.
- Improve project file selection while typing and role changes in an ordinary chat.
- Compare responses to the same question in ordinary Ask all discussions.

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
- The base application needs only the standard library; optional parts use the reviewed, pinned allowlist.
  The page communicates only with the local server. Cloud participants are optional.
