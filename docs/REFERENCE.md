# Tablerond reference

[Quick start](../README.md#try-it-in-a-minute) · [User guide](../guides/en.md) · [API connections](API_PROVIDERS.md)

## Guiding a chat

| When you want to… | Try this |
| --- | --- |
| Add context | Send a message with **Ctrl+Enter**. This also resumes a paused chat. |
| Ask one participant | Type `@codex` or another participant’s name. The chat pauses after the reply. |
| Change the speaking order | Pick **Answer now** in the participant panel. |
| Replace a reply | Choose **Answer again** on the reply. The original stays visible and is marked as replaced. |
| Try a different direction | Choose **Fork from here** on a message. The new chat keeps the conversation up to that point. |
| Keep a useful answer in sight | Pin the message. You can also quote it in your next question. |
| Settle a disagreement | Choose **Verdict** and pick an arbiter. The arbiter can be new to the chat. Check who will see the discussion. |
| Save the outcome | **Summary** collects decisions, disagreements, open questions and next steps in `summary.md`. A verdict goes to `verdict.md`. |
| Turn the summary into tasks | Review **Tasks** before saving `PLAN.md` or creating GitHub issues with `gh`. |
| Step away | **Pause** lets current replies finish. **Stop** interrupts them. The bell can notify you when a background tab needs attention. |

Give each participant a role, such as tester or architect. You can give two seats to the same tool
to compare models or try different roles. Templates can fill in the topic, mode and roles.

In English discussions, lines beginning with `DECISION:` appear above the chat. A question marked
`QUESTION FOR USER` pauses the conversation. When everyone signals `AGREED`, Tablerond requests a
summary. If everyone passes, it waits for you. Other languages have their own markers.

Claude Code and Codex CLI keep a session for each seat. They receive new messages on each turn.
A session with more than eight million new characters pauses so you can narrow the material.
A participant without a session gets up to the last 60,000 characters, including eligible attachments.
At 80% of a participant’s context window, Tablerond starts a new session on its next turn by default.

## Reviewing changes and recovering work

For a review, choose uncommitted changes, a branch or a commit range. Check the diff and the sharing
settings for each API participant. When you return to a chat, a note lists commits since the last turn.

To let Claude Code or Codex CLI make changes, turn on work mode and choose **Implement**. Tablerond
creates a separate Git working copy on a new branch. **Keep branch** commits the reviewed work on
that branch. **Apply to working folder** brings it into your checkout as uncommitted edits.

For work mode, select the Git repository root and keep the data folder outside it. Choose **Keep branch** or
**Apply to working folder** to open the full comparison. Review it before confirming. You can download the exact
patch even when the chat attachment is shortened. A changed copy requires a new comparison.
Previews show hidden formatting controls as Unicode codes. If the patch is not valid UTF-8,
download the original and inspect it manually. The dialog will withhold approval.

After stopping or restarting, choose **Refresh changes**. If Git fails or files cannot be included safely,
the copy is kept for inspection. **Drop** discards the copy. Deleting a chat with reviewed work also asks
before discarding it. A copy from an earlier installation or version may lack a local ownership record.
Tablerond leaves such files and branches in place. Inspect them with `git worktree list` in the project
and save any work you need before cleaning up manually.

## AI providers

Open **New chat** and select **Add API** next to the participants or in the right panel.

1. Choose the provider and region for your key. Enter the exact model ID from your provider. You can give
   it a separate display name. Create another profile for a different model.
2. Check the destination above the key field. Paste the secret only into **API key**. GigaChat needs a
   Bearer access token. Qwen uses a workspace ID, Azure uses the resource and deployment names, Bedrock
   uses a region and Cloudflare uses an account ID.
3. Set daily calls and maximum output tokens in **Name, limits and pricing**. Defaults are 20 and 2048. For cost estimates, enter both
   USD prices per million tokens. Optionally set a daily USD limit for this profile.
4. Click **Save profile**. Saving does not call a model. **Test** sends one short request without project
   data. It counts against the daily limit and may cost money.
5. Select participants, deselect any others and review the recipients before starting. Use **Ask all** for
   a single model. Attach relevant files or Git changes when discussing code.

The [connection list](API_PROVIDERS.md) includes [Kimi](https://platform.moonshot.ai/docs/api/chat),
[GLM](https://docs.z.ai/api-reference/llm/chat-completion), Qwen, DeepSeek, OpenAI, Anthropic, Google Gemini,
Grok, Mistral, MiniMax, GigaChat, Yandex AI Studio and others. For multiple model families you can use
OpenRouter, Hugging Face or another gateway in the list. Review how your chosen service forwards data.
Demo profiles are temporary and require no real key.

**Local models.** Start a trusted Ollama server on `127.0.0.1:11434` or LM Studio on `127.0.0.1:1234`
with a local model and authentication disabled on loopback. Enter its model ID. These profiles send no key.
Check that the server does not forward prompts to the cloud. Ollama can [disable cloud features](https://docs.ollama.com/faq).

### Save a key securely

**Remember the key on this computer** is optional. Select it in the API profile, then save. For a key
already in use, open the pencil icon and select the option without retyping the key. It is restored on
the next launch when the OS can unlock it. **Clear key** forgets both copies. Turning off the checkbox
keeps the active key until the server stops. Closing a tab leaves the server running.

Windows uses [DPAPI](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata)
for the current user. macOS uses the system Keychain. Linux needs a running Secret Service and
[secret-tool](https://manpages.debian.org/testing/libsecret-tools/secret-tool.1.en.html) at `/usr/bin/secret-tool`.
If secure storage is unavailable, you can still use a key for one run. Tablerond never falls back to plaintext.

Use this only on a trusted account. Software running as you may have access. Moving the data folder or
changing accounts can require re-entry. Before moving, clear saved keys in the original installation.
Protect backups and revoke a compromised key with the provider. Clearing a key locally cannot revoke it
at the provider or erase backups. Temporary access tokens can expire.

### Control access for each project

Choose a profile in **What each API can see** or open **Project access** in its card. Check the folder
and model before saving. The choice applies to all chats in this project for this profile.

| Level | What happens |
| --- | --- |
| Every request | Review the full prepared message before each API call, including summaries and verdicts. Declining sends nothing. |
| Once per chat | The default. Approve once per active chat. Forking, stopping or restarting requires fresh consent. |
| Free discussion | Select the profile and start without further prompts. Existing budgets and limits apply. |

The default shares only chat text. Attachments and web pages, and Git changes and work reports, have
separate switches. Files ending in `.diff` or `.patch` count as Git changes. Older uploads with
ambiguous shortened names require both permissions. You can attach them again with a clear filename.
These switches control direct inclusion. Replies and quoted text may contain the same information.
Review sensitive material before sharing it. Changes cannot recall data already sent.

Requests include rules, roles and up to the last 60,000 characters of eligible history. API participants
have no direct project access or images. Managed work uses the separate tool flow below.

### Costs

Seats and chats sharing a profile share its limits, including summaries, tests and verdicts.
Different profiles count separately even with the same key. The day rolls over at local midnight.
A USD chat budget requires both prices for every cloud API profile. Without prices, only tokens and calls
are counted. Tablerond reserves estimated input based on text size plus the full output allowance before
sending. Reported token counts adjust the charge. Missing usage or an uncertain outcome leaves the estimate
in place. Stopping cannot cancel charges already incurred. Prices, discounts and extra fees can differ.
Set a billing limit with the provider where available.

## Teams

Choose **Teams** in the
sidebar. In demo mode the same workflow uses stand-ins. **Team simulation** is a separate
in-memory walkthrough with synthetic files.

1. Select **New team**, name the roster and choose an API profile for the Architect.
   One seat is enough for a solo report. Give each additional contributor a concrete assignment.
   Choose a manager higher in the reporting line. Auditors report to the owner. Experts advise
   an auditor without receiving a vote.
2. Enter the objective, exclusions and one to twenty acceptance criteria. For a registered
   project, optionally list relative UTF-8 filenames using forward slashes. You can also select
   marked decisions and text attachments from one saved discussion. Only checked items enter
   the brief. Project files and copied chat items remain snapshots even if their sources change.
3. Configure the dispatch allowance and review level. Level 1 allows a separate owner review.
   The current roster builder uses auditors for levels 2 and 3. Level 4 requires at least two
   voting auditors. For arbitration, add another auditor last. Optional review with appointed
   auditors uses advisory opinions and owner adjudication.
4. Choose **Check readiness**. Inspect the recipients, minimum call count, release information
   and input previews. A selected file requires file sharing for each recipient. Patches require
   Git sharing. Imported conclusions and ambiguous attachments require both. You can remove inputs
   or change the project's sharing rules in Participants. No model is contacted at this step.
   If only part of the work is feasible, **Start available work only** keeps unmet criteria
   and blocked reviewers on the assignment. It never grants access or waives required review.
5. **Create assignment** saves the brief. Use **Preview request** on a ready seat to review
   the exact text. In a live run **Send this request once** authorizes one potentially billable
   API request. A multi-person delivery starts with a plan. Children submit before
   their manager. The Architect produces the combined candidate.
6. To coordinate groups, convene a discussion, independent poll or blind round. Each answer
   uses a dispatch. Adopting an agreement reopens affected tasks and invalidates their downstream
   results. Resolve objections with a scoped direction. Other branches can continue.
7. Review evidence, votes and open findings on the current candidate. A critical finding blocks
   acceptance until an independent recheck or an explicit waiver. Replacing an auditor restarts
   the fixed panel and keeps earlier votes and findings visible. Return a contribution for revision
   or choose **Accept report**. **Download local report** works even when no calls remain.
   Its plain-text output includes the candidate and evidence. Review it before sharing.

### Authority and limits

Keep supervised staffing for a first run. Delegated staffing lets authorized managers act
within the approved pool. Hierarchical staffing can also delegate assignment rights. Changing
staffing leaves editing, tests and builds independent. Select allowed grades, profiles and
writers. An ID such as S1 identifies a seat. Exact relative paths include prospective files.
For a planned code delivery, mark the code category and grant at least one eligible writer.
The optional plan gate waits for an explicit owner decision. Individual settings accept
JSON with examples next to the inputs. Map seats to criterion IDs to see uncovered work.

Use the seat controls for a question, suggestion, direction or management turn. Questions
consume a call and cannot issue orders. Only a direction reopens the corresponding task.
Management requests may require a separate owner decision. Drag a seat ID to another manager
or use Reassign to inspect the proposed reporting line, limits and changed assignments.
Skills are versioned instructions. Pin a reviewed version to a seat. Missing tool rights
are shown separately. A temporary grant specifies operation, path, uses and expiration.

Set a wall deadline, active seconds, parallel calls, run and branch limits, completion
reserves and a stopping milestone. Cost limits use integer picodollars. Unknown billing
is shown separately. The application rejects strict upstream limits a profile cannot enforce.
For OpenAI profiles an explicit low, medium or high effort is sent with the request.
The provider may decline unsupported settings. The actual reasoning effort remains unknown.
A protocol test sends disposable data after each of three separate approvals. The result
measures the ability to exchange structured messages. CLI isolation is checked separately.

**Run a batch** shows the next independent requests together. Bound the total calls, parallel
slots, deadline, milestone and reserve for final work. Automatic continuation requires a
separate grant and free sharing by every recipient. Restricted context requires exact approval.
By default a missing controller heartbeat ends a batch after 45 seconds. Use Stop before closing
the tab to interrupt work immediately. Pause allows an admitted request to finish.
Freeze interrupts the selected seat. Stop closes scheduling for the run.
Use **Release control** to hand a paused assignment to another server with the same data folder.
After a restart, inspect attempts, record any interruption and resume explicitly. An uncertain
charge can remain reserved in the provider ledger. Consult provider history before retrying.
Resumption preserves usage. A new assignment or copied roster never imports old approvals.

The private data directory stores Team snapshots separately from projects. The files include
the exact selected inputs, submitted text, objections and historical versions. Removing a project
from the sidebar does not erase these copies. Do not select sensitive files. API prompts and
responses are subject to the selected provider's policies. No Team participant can run a CLI,
execute code, inspect arbitrary project paths, apply changes, publish or send messages externally.

### Working copies

Enable work mode in defaults. Select a registered project outside Tablerond storage. Use a
paused chat or ready delivery assignment. Enter one relative UTF-8 file path per line, including
prospective files. Limits are 1,024 paths, 256 KiB per file and 2 MiB per snapshot. Select
writable paths and tools independently. Hidden, private and linked files are excluded.
Git reads committed blobs from HEAD and reports local differences. A folder without Git
uses the selected files as a baseline. No repository is initialized.

One exchange shows the exact prompt and a separate tool approval. A follow-up to the same
profile can include the preceding result. Repeated Team operations require explicit limits and
an automatic subset of the permitted tools. Every underlying operation needs permission.
Automatic continuation stops at a hold, expiry or exhausted dispatch allowance. A pending
proposal may be reviewed after continuing on the same controller. Restart invalidates grants.

A compatible adapter can request the native Tablerond function. Text mode uses a single
JSON envelope. Both pass through the same permission checks. After a denial or invalid
reply, inspect the proposal and request a correction. Unverified CLI execution is blocked.

Checks compare owner-defined text and JSON rules against the baseline. Build produces a
source ZIP. Both operate only on snapshot data. Arbitrary project commands are blocked.
Review any flagged test changes and explain their effect before Team submission.
A retained ZIP has its own verification, comparison and acceptance controls. A Team snapshot with required checks must pass
before submission. Use **Reconstruct or combine** for verified versions sharing a base.
Select the source version for each conflict and review a fresh comparison. Both inputs survive. Review each comparison page before Keep, Apply, Export or
removal. Check projected results again when local inputs differ. Team transfer requires the
accepted snapshot. Source ZIPs and versions remain under the private data directory after
working-copy removal. A quarantined operation needs inspection before manual recovery.

### Continuity

Use **Team memory** for explicit owner notes with scope, evidence and applicability. Expiry
removes notes from new prompts and exports. It does not erase historical responses or backups.
**Observer** inspects a snapshot without starting work. **Forecast and usage** shows historical
ranges only when comparable runs exist. After acceptance, enter the number of confirmed
defects per assignment, including zero after checking. Profile comparisons require matching
task inputs, scope, difficulty and review rules. A recommendation needs at least three
successful first-pass observations per alternative with known cost and defect counts.
Automatic routing is limited to eligible unstarted tasks and approved fallback profiles.
It cannot increase the spending limit or certify the actual model behind a profile.

Select sections in **Checkpoints and backups**. Local archives are unencrypted. Downloads
require browser encryption and a password of at least 12 characters. Keep the password safe.
Each archive is limited to 16 MiB. Automatic checkpoints can have several parts. Keep all
parts listed in the assignment. To restore, verify each and select the snapshot to reconstruct.
A roster template includes its brief. Select profiles and review rules again before launch.
Imported material is saved separately and remains inactive.
Use **Recover a saved snapshot** to bind selected files to a new copy. Configure profiles and
permissions locally. Never include secrets in project files, instructions or history.

## Finding a CLI

Tablerond checks the usual installation folders and command search path at startup. On Windows,
**Rescan** also checks newly saved paths and versioned Codex Desktop folders. When several versions
of Claude Code or Codex are available, Tablerond picks the newest one that reports a version successfully.

Use the folder button next to a CLI to choose a trusted executable or paste its absolute path.
This changes the program for all seats, chats and roles using that CLI. Choose **Find automatically**
to remove the override. Other CLI arguments, including the Gemini preset's output format, stay in place.

### Checking for CLI updates

Choose **Participants → Check for CLI updates** without opening a project. Check one installation
or all recognized copies. A newer local copy is listed separately from the latest published
version. Manual checks bypass a fresh cache. Failed checks retain stale information and use
a temporary retry delay. Automatic checks at startup and once per day require opt-in.

The local server requests public distribution tags from `registry.npmjs.org` for recognized
[Codex CLI](https://github.com/openai/codex), [Claude Code](https://code.claude.com/docs/en/setup)
and [Gemini CLI](https://github.com/google-gemini/gemini-cli) installations. The request names
the package. It includes no paths, installed versions, prompts, account data or credentials.
Demo mode uses synthetic metadata. There is no update installer. A Desktop bundle without a
matching public CLI channel is shown as unsupported. If a selected executable changes, rescan
participants before using it again.

## Other CLIs

In **Other CLIs**, enter the name and command, output format (text or a JSON field such as `json:response`)
and optional model flag. For sessions, supply resume arguments (`--resume {session}`) and the session ID field.
Check the command's permissions yourself. Custom CLIs are not sandboxed by Tablerond.

Prompts go through standard input. Older commands configured to receive the prompt as an argument stay disabled
to protect the conversation from process-list readers. Use **Switch to stdin** if the command supports it.
Otherwise configure a compatible command. **Test** uses one call outside demo mode.

## Settings

You can change most settings on the page. Tablerond creates `data/settings.json` on first run.

| Key | Default | Meaning |
| --- | --- | --- |
| `port` | `8765` | Page port; the server listens on `127.0.0.1` only. |
| `turn_timeout_minutes` | `25` | Limit for one reply. |
| `work_mode` | `false` | Work mode (also a switch on the page). |
| `context_reset` | `0.8` | Share of the context window after which a participant starts a fresh session; `0` turns it off. |
| `chat_dir` | `.tablerond` | Folder inside each project for chat materials. |
| `claude.exe`, `codex.exe` | empty | A fixed CLI path instead of discovery. |
| `daily_limits` | `{}` | Calls per participant per day; also on the page. |
| `custom_agents` | `[]` | CLIs added on the page. |

Run `python run.py --help` for the full list of options. Use `--project DIR` to add a project on startup.
To choose a settings folder, pass `--data DIR` or set the `TABLEROND_HOME` environment variable.
The default address is `http://127.0.0.1:8765/`. Open the private HTML file shown in the terminal
or use the desktop launcher to open a new tab.
For a demo, run `Start-Tablerond.cmd -Demo` on Windows or `./start.sh --demo` on macOS and Linux.

## Quota

Each reply uses a model call. **Blind round** and **Ask all** call everyone at once.
The chat pauses after ten consecutive replies by default. Change that number for a longer discussion. Auto-pause, brief replies, daily limits and
**Stop** help manage quota. All seats of one CLI share a daily limit, including tests and automatic summaries.
The chat budget is checked before each round. Calls already running can finish above the budget. Codex reports
token usage without a dollar amount. After a restart a saved queue is cleared. Request any pending turns again.

## Privacy

Outside demo mode, the selected providers receive the prompt, permitted attachments and project files their CLIs read.
Web attachments are fetched by Tablerond from public addresses. Chats are stored in the project's `.tablerond/`
folder. Add it to the project's `.gitignore` to avoid committing discussions.

Removing a project stops its chats and clears project approvals. The files remain in place.
When a chat predates local verification, changes outside Tablerond or moves to another installation,
the history opens with fresh CLI sessions and web access disabled. JSON exports omit continuation
identifiers. The project file picker and Git summaries exclude private application storage.

Unsent files stay with their chat or new-project form until the tab reloads. Draft text is kept in the private
data folder in `drafts.json`. On first authenticated use, older browser drafts move there. The browser copy is
removed only after a successful save. If another draft already exists, the older copy is saved separately as
`draft-recovered-….json`.

## Troubleshooting

| Symptom | What to do |
| --- | --- |
| "The Tablerond server is not running" | Start it again from the [launcher](../README.md#connect-your-models). |
| A participant shows "Not signed in" | Press **Sign in** and finish in the browser, or run `claude auth login` / `codex login`. |
| "Child process output limit exceeded" | Reduce the selection or CLI verbosity. Combined output is limited to 8 MiB per participant command and 16 MiB per Git command. |
| "CLI not found" | Press **Rescan** or use the folder button to [select the program](#finding-a-cli). |
| Port is busy | `--port 8800` or change `port` in `data/settings.json`. |
| Folder dialog does not open | Type the path. On Linux install `python3-tk` for the dialog. |

## Security

- The server listens on `127.0.0.1` only and accepts requests only with its own `Host`.
  It refuses POST requests from another origin. The page loads nothing from the internet.
- Tablerond runs Claude with `dontAsk`, explicit tools, user settings only and no configured MCP servers.
  It grants fixed Git reads and optional web tools. Codex discussions use a read-only sandbox. The installed
  CLI, its own policies and the permissions of your operating system determine the effective restrictions.
- Work mode starts off. Only a fresh request can authorize a separate worktree. Claude gets file editing
  tools there, Codex gets `workspace-write`. The user chooses whether to keep, apply or drop the result.
- Stored paths cannot authorize deletion. The server verifies its own worktree registration and Git state.
  Attachment reads and writes reject links and non-regular files. HTML exports disable scripts and external content.
- Public address checks are repeated for each web connection. Intermediate redirect bodies are skipped.
  Text attachments are limited to 300 KB, images to 5 MB and downloaded pages to 3 MB.
- The API requires a per-run proof in a same-origin request header as well as a cookie for the interface.
  The launch fragment is cleared before use. The key stays in this tab's session storage for reloads.
  After restarting, open the launcher again. On a shared computer, keep the program and data folders private.
- Only use trusted installations and Git metadata. Review actions that write `PLAN.md` or create GitHub issues
  before confirming them.
