# Tablerond user guide

## Your first discussion

1. Choose **Add project**. Pick a folder where Tablerond can save the discussion. For a first try, use an empty folder.
2. Select **New chat** and write a question. Try “Suggest two ways to organize my notes. Give one advantage of each.”
3. Select the participants. **Ask all** works with a single model. For a discussion, choose at least two seats.
4. Review the recipients and press **Start**. You can pause, add context or stop at any time.

Start with `python run.py --demo --open` to try simulated replies without using model quota. File operations and opening attached web pages are real even in the demo.

## Connect a model

A CLI is a program installed on your computer. An API lets Tablerond contact a model directly. Both can take part in one chat.

- For Claude Code or Codex CLI, open the participant's settings and sign in if needed.
- For an API, choose **Add API**. Select the service and region that issued your key. Enter the exact model ID and check the destination. Paste the key only in the key field.
- For Ollama or LM Studio, start a trusted local server and enter the local model ID. Check that the server does not forward data to the cloud.

**Remember the key on this computer** uses your operating system's protection. Use it only with a trusted user account. Otherwise the key lasts until the server stops. **Clear key** also removes the saved key. Closing the browser alone leaves the server running.

Saving a profile sends no request. **Test** can cost money. A subscription to a chat app may not include API access.

Tablerond looks for installed CLIs automatically. If it misses one, use the folder button next to the participant to choose the program or paste its full path. Choose **Find automatically** to undo this choice.

## Choose what to share

Select **Project access** for an API participant. Check the folder and model. Your choices apply to this profile in this project.

- **Every request** lets you read the exact prompt before each send. Declining sends nothing.
- **Once per chat** is the default. Confirm again after stopping, forking or restarting.
- **Free discussion** lets the selected profile reply without asking each time. It still obeys spending limits.

By default, only chat text is shared. Enable files and web pages or Git changes separately. Replies and quoted text may contain information from a file, even if the file itself is excluded. Changing access cannot recall data already sent.

## Guide the conversation

**Discussion** lets participants respond to one another. **Blind round** gets separate opinions first, then starts the debate. **Ask all** keeps answers independent.

Use **Roles and seats** to give someone a role or add a second seat. Write `@Codex` to address one participant. **Pause** lets current replies finish. **Stop** interrupts the discussion and keeps its history.

Ask for a **Summary** to collect decisions and next steps. An **Arbiter** can review a disagreement. Check who will receive the conversation.

## Share materials

Attach a text file, choose a project file, add a web page or select Git changes. Review your selection before sending. Keep passwords and private keys out of messages and attachments.

Direct API participants have no access to the project folder or images. They receive the permitted text, including up to the last 60,000 characters of discussion and materials. A CLI may read project files. Use only trusted commands.

## Control costs

Start with a low daily call limit. A profile shares its allowance across seats and chats. Test calls, summaries and verdicts count too.

Open **Name, limits and pricing** to set the reply length and both prices per million tokens. A token is a small piece of text. Under **More options**, you can limit the whole chat.

Dollar amounts are estimates. Before sending, Tablerond reserves room for the full reply. If usage is unknown, the estimate stays. Stopping a request may not prevent a charge. Set a limit with the provider too.

## Review proposed changes

Work mode is off by default. Claude Code and Codex CLI can edit a separate Git branch directly. Eligible API profiles can request Tablerond tools in a separate copy with or without Git.

Open **Working copies** in a chat or on a team member’s card. List relative paths for existing and new UTF-8 files. Select writable paths and tools separately. Git uses the last commit and excludes local edits. Check the recipient, request and proposed operation. Checks use fixed text or JSON rules. Build creates a source ZIP. Review every page of the comparison before applying or exporting.

- **Keep branch** saves a commit on the separate branch.
- **Apply** brings the changes into your working folder without committing.
- **Drop** discards the separate changes.

If Git reports a problem, inspect the working copy before trying again.

## Teams, review and backups

Open **Teams → New team**. Choose an Architect, describe the goal and list one acceptance criterion per line. Add reviewers and set a shared call limit. Preview a single request or approve a bounded batch. Repeated edits require separate permission. Use **Forecast and usage** to check spending. A forecast never increases the limit.

Choose who can add members and delegate work. In the advanced settings, list allowed paths and writers, for example S1. Set separate permissions for edits, tests and ZIP builds. Give parallel tasks separate copies. Check the recipient before a protocol test. Each step can cost one API call.

A question or suggestion leaves submitted work in place. A direction reopens affected tasks. Freeze a member or a branch to intervene. Compare candidates, explain any changes to tests and verify the selected version. Acceptance creates a local checkpoint. Large checkpoints can have several parts. Record confirmed defects to improve future comparisons.

Submit the snapshot for review. Accepting the report leaves your project unchanged. Confirm any transfer separately. After a restart, review interrupted attempts before resuming. In **Checkpoints and backups**, select what to retain. Local checkpoints are unencrypted. Keep your encrypted backup’s password separately. Imports open in an inactive archive.

In **Participants**, check for CLI updates manually or enable daily checks. Checks read public version information. Installation remains up to you.

## Find and save chats

Select a project in the sidebar or search for a phrase. Fork a message to try a different direction. Use the participant panel to export a conversation. Check the exported text before sharing it.

Chats live in `.tablerond/` inside the project. Exclude that folder from Git. Deleting a chat moves its folder to `.trash`. Drafts are stored in the application's data folder.

Removing a project from the list stops its chats and keeps their files. If Tablerond cannot verify the saved chat locally, you can still read the history. CLI participants start new sessions and web search is off.

Open **Library** in the sidebar to gather chats from Tablerond, Codex, Claude Code, Gemini and Antigravity in one place. Connecting a source and its preview change nothing; you choose what to add. There you can search, export, restore an archive and continue a chat here or in another client. Nothing is sent until you approve it.

## When something goes wrong

- **No reply** — check for a pending request, pause, sign-in or limit.
- **Key unavailable** — unlock the system key store and rescan. If needed, enter the key again.
- **HTTP 401 or 403** — check the provider, region and credential.
- **HTTP 429** — check your provider's rate and spending limits before trying again.
- **Page locked** — reopen Tablerond from its launcher. Keep the private launch link to yourself.
