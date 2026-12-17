# Tablerond user guide

## Your first discussion

1. Choose **Add project** and pick a folder the participants may read. For a first try, use an empty folder.
2. Choose **New chat** (Ctrl+N) and write a question. Try “Suggest two ways to organize my notes. Give one advantage of each.”
3. Select the participants. **Ask all** works with a single model. For a discussion, choose at least two seats.
4. Review the recipients and press **Start**. You can pause, add context or stop at any time.

Start with `python run.py --demo --open` to try simulated replies without using model quota. File operations and opening attached web pages are real even in the demo.

Tablerond keeps every chat in `.tablerond/` inside the project. Add that folder to your `.gitignore`.

## The window

The left panel has three tabs: **Chats**, **Library** and **Teams**. **Settings** is below them and at the top right. When the panel is narrow, the tabs show icons only; hover over one to see its name. The centre shows open documents in tabs: chats, library conversations, teams and this guide. The **Details** panel on the right has two tabs for the open chat: **Participants**, and **Chat** with its mode, budget and tools. Drag the edges between panels to resize them, or hide and show a panel from **View**.

- The search field at the top (Ctrl+K) searches the chats of your projects, or every connected source when the **Library** tab is open.
- **View → Split view** (Ctrl+\\) shows two documents side by side. Right-click a tab to **Move to the other side**, **Open in a new window** or **Close other tabs**. Ctrl+W closes the current tab.
- **View** also has **Zoom in**, **Zoom out** and **Actual size** (Ctrl+0), **Theme** and **Reset layout**.
- The **Help** menu opens this **Guide** (F1) and **About Tablerond**, which shows the data folder.

**Settings** (the gear at the top right) lists the most used settings first and saves each change at once. **General** sets the **Language** (it changes after a restart), the **Theme** and **Notifications**. Notifications are off by default. **Without message text** only says that a chat stopped or needs you; **With message text** also shows the reply.

If work is still running when you close the window, Tablerond asks whether to **Keep running in the background** in the tray or **Stop and quit**. Open it again from the tray icon.

The same app also runs as a page in your browser. Choose **File → Open the browser version**, or start Tablerond with `--browser`. On the page the left panel is a sidebar and the **Details** panel opens with the panel button. A downloaded build opens the page by itself when the window cannot start.

## Connect a model

A CLI is a program installed on your computer. An API lets Tablerond contact a model directly. Both can take part in one chat.

- Tablerond looks for Claude Code, Codex CLI and other known CLIs. Open **Settings → Participants** to see them. Press **Sign in** if a CLI needs it; the code from the page goes into the field Tablerond shows. **Test** checks that the CLI answers.
- If a CLI was not found, press **Rescan**, or use **Browse…** beside **CLI path** to choose the program. **Find automatically** undoes this choice. The path applies to every seat, template and chat that uses the CLI.
- Under **Model** choose a model or enter its ID. Some CLIs also offer **Effort**. Extra seats can use different models.
- **Add CLI** connects another command-line program that reads the prompt from standard input. **Gemini preset** fills in the Gemini CLI.
- For an API, choose **Add API**. Select the service and region that issued your key. Enter the exact model ID and check the destination. Paste the key only in the **API key** field. **Settings → API providers** lists your profiles.
- For Ollama or LM Studio, start a trusted local server and choose it under **Add API**. Check that the server does not forward data to the cloud.

**Remember the key on this computer** uses your operating system's protection. Use it only with a trusted user account. Otherwise the key lasts until Tablerond stops. **Clear key** also removes the saved key.

Saving a profile sends no request. **Test** can cost money. A subscription to a chat app may not include API access.

**Settings → CLI updates** compares installed CLIs with their public releases. **Check all** reads public version information only. You can enable a check **At startup and every 24 hours**. Tablerond never installs updates; that remains up to you.

## Choose what to share

Select **Project access** for an API participant. Check the folder and model. Your choices apply to this profile in this project.

- **Every request** lets you read the exact prompt before each send. Declining sends nothing.
- **Once per chat** is the default. Confirm again after stopping, forking or restarting.
- **Free discussion** lets the selected profile reply without asking each time. It still obeys spending limits.

By default, only chat text is shared. Enable files and web pages or Git changes separately under **Also share**. Replies and quoted text may contain information from a file, even if the file itself is excluded. Changing access cannot recall data already sent.

When a request waits for you, the chat shows **Review pending**. Open **Review request** to read the text, then choose **Send once** or **Decline**.

## Run a discussion

**New chat** asks for the **Project**, the **Topic** and the participants. A **Template** fills in a common task such as a code review. **Roles and seats** gives a participant a role, adds a second seat of the same model or removes one. **More options · language, pace and budget** holds:

- **Mode**: **Discussion** lets participants answer one another; **Blind round** collects separate opinions first, then starts the debate; **Ask all** keeps answers independent.
- **Discussion language**, which can differ from the interface language.
- **Web search** for CLIs that support it, and **Brief replies** of at most 150 words.
- **Auto-pause after** a number of replies in a row, and a **Budget** for the whole chat.

While the chat runs, write in the box below and press Ctrl+Enter to send. Write `@Codex` (or another name) to ask one participant. **Pause** lets current replies finish, **Continue** resumes and **Stop** interrupts the discussion and keeps its history. **Answer now** on a participant's card asks that participant to reply next.

Each message has its own actions: **Quote**, **Pin**, **Answer again**, **Fork from here** and **Copy**. **Pinned** and **Decisions** at the top collect the important parts. **Summary** asks a participant to collect decisions and next steps. **Verdict** asks an **Arbiter** to decide each disputed point. Check who will receive the conversation.

Changes to the participants in the **Details** panel apply from the next reply. The **Chat** tab there also changes the mode and pace of a running chat, shows the **Materials folder**, and has **Rename** and **Delete chat**. A deleted chat moves to `.trash` in the project and can be restored from there.

## Share materials

Use the paper clip beside the message box to **Attach files**, **Attach a project file** or **Attach a web page**. When you create a chat, **Discuss Git changes…** adds the uncommitted changes or the difference between a commit or branch and another branch. Review your selection before sending. Keep passwords and private keys out of messages and attachments.

Direct API participants have no access to the project folder or images. They receive the permitted text, including up to the last 60,000 characters of discussion and materials. A CLI may read project files. Use only trusted commands.

Your unsent text is kept as a draft for each chat.

## Control costs

Start with a low daily call limit. A profile shares its allowance across seats and chats. Test calls, summaries and verdicts count too.

Open **Name, limits and pricing** to set **Calls per day**, **Max output tokens** and both prices per million tokens. A token is a small piece of text. A **Daily limit in USD** needs these prices. Under **More options · language, pace and budget**, the **Budget** limits the whole chat. The **Details** panel shows calls today, today's estimate and the size of the last request, and for some CLIs the remaining plan limits.

Dollar amounts are estimates. Before sending, Tablerond reserves room for the full reply. If usage is unknown, the estimate stays. Stopping a request may not prevent a charge. Set a limit with the provider too.

## Plans, tasks and export

After a **Summary**, **Tasks** on the **Chat** tab lists the agreed steps. **Save PLAN.md** writes them into the project; Tablerond asks before it overwrites an existing file. **Create GitHub issues** uses the GitHub CLI (`gh`) and asks before it creates anything.

**Export** on the **Chat** tab saves the chat as a **Transcript (.md)**, a **Page (.html)** or **Data (.json)**, and the latest summary or verdict separately. Check the exported text before sharing it.

## Review proposed changes

Work mode is off by default. Turn it on in **Settings → Work mode**. Claude Code and Codex CLI can then edit a separate Git branch directly: choose **Implement**, select the **Implementer** and add **Instructions (optional)**. Eligible API profiles can request Tablerond tools in a separate copy with or without Git.

While the implementer works and afterwards, **Changes** on the **Chat** tab shows the branch. **Review changes** shows the full comparison. **Download full diff** saves it.

- **Keep branch** saves a commit on the separate branch.
- **Apply to working folder** brings the changes into your working folder without committing.
- **Drop** discards the separate changes.

Open **Working copies** in a chat or on a team member’s card. List relative paths for existing and new UTF-8 files. Select writable paths and tools separately. Git uses the last commit and excludes local edits. Check the recipient, request and proposed operation. Checks use fixed text or JSON rules. Build creates a source ZIP. Review every page of the comparison before applying or exporting.

If Git reports a problem, inspect the working copy before trying again.

## Teams

Open **Teams → New team**. Choose an **Architect**, describe the **Objective** and list **Acceptance criteria · one per line**. Add contributors with assignments, or auditors for an **Independent review**. A team can start **From a discussion**: select UTF-8 files, decisions and text attachments from one saved chat and review the copied material.

In **Staffing policy**, choose **Owner approves staffing** or **Architect may recruit**. Start with a supervised run. Under **Advanced permissions, limits and review**, list allowed paths and writers, for example S1. Set separate permissions for edits, tests and ZIP builds. Give parallel tasks separate copies. Set a shared call limit.

**Check readiness** makes no model calls. **Preview request** shows the exact prompt and recipient. **Send this request once** authorizes one call. **Run a batch** authorizes several requests with time, parallel and call limits. Local and cloud API profiles share daily limits with chats. CLI connections cannot work in a team until their embedded actions can be isolated. Before a protocol test, check the recipient. **Check tool protocol** uses disposable input and can cost three calls.

As the owner you can **Pause**, **Freeze** a member or a branch, **Convene a meeting**, **Return for revision** or **Accept report**. A question or suggestion leaves submitted work in place. A direction reopens affected tasks. **Change mandate** edits the policy of a running team. Compare candidates, explain any changes to tests and verify the selected version. Record confirmed defects to improve future comparisons.

**Observer** shows assignments and the decision history. **Forecast and usage** separates estimates from recorded usage; a forecast never increases the limit. **Inbox** collects what needs your attention. Accepting the report leaves your project unchanged. Confirm any transfer of files separately.

## Team records and simulation

Acceptance creates a local checkpoint. Large checkpoints can have several parts. After a restart, review interrupted attempts and **Take control** before resuming. **New run** starts again after acceptance or Stop; **Copy roster** starts a separate team with the same members.

**Team memory** keeps decisions and skills for later runs. In **Checkpoints and backups**, select what to retain. Local checkpoints are unencrypted. **Download encrypted backup** asks for a password of at least 12 characters; keep it separately. Backups made in the window and on the page are interchangeable. **Import to a separate archive** opens a backup without changing the active team.

In the demo, **Team simulation** in the **Teams** tab walks through a whole run with stand-in participants and no model calls.

## Chat library

The **Library** tab gathers chats from Tablerond, Codex, Claude Code, Gemini CLI, Gemini Apps (a Takeout export) and Antigravity. Tablerond only reads the sources.

**Connect a source** shows a preview first. Nothing is added until you select projects and confirm. For each source choose how it is kept: **Index only (read the source on demand)**, **Copy (fixed snapshot)** or **Mirror (refreshed, with versions)**. **Disconnect** asks first; **Connect again** restores the link.

Browse **By project** or **By source**. Create a **New folder…**, use **Move to…**, **Pin**, **Archive** or **Move to Trash**. The Trash has **Restore**, **Restore all** and **Empty Trash…**. **Details** shows the project, source, dates, **Versions** and **Related chats**. **Project suggestions** and **Suggested links to review** wait for your decision.

**Search the library** finds words with **Exact** search. **Meaning** finds related conversations even when the words differ; it needs the local model (see Optional components). **Both** combines them. **Update the search index** rebuilds it.

**Export…** saves a chat, folder, project, source, search results or the whole library as a **Web page (HTML)**, **Markdown**, **JSON** or **Portable archive**. **For** chooses how much is included: **Myself (everything)**, **Sharing (visible text only)** or **Handoff (text, decisions, next step)**. A portable archive can have a password. **Restore an archive…** checks the archive first, then restores into new or existing projects. For changed copies choose **Keep mine**, **Keep both** or **Add as a new version**. **Undo this restore** takes it back.

**Continue in Tablerond…** turns selected chats into a new paused chat with your next question. The old messages are labelled history and nothing is sent until you write. **Open in…** offers the original, a branch or a new conversation with context in Codex, Claude Code, Antigravity, Gemini CLI or Gemini Apps, depending on what the client supports. By default it opens an unsent draft with the context ready to paste; **Send as the first request…** needs your approval.

## Optional components

Some features need extra software. Tablerond downloads it itself when you choose **Install** in **Settings → Optional components** or where a feature asks for it:

- Password-protected archives (about 4 MB);
- Search by meaning, on your computer only (about 500 MB);
- The desktop window (Qt) when you run from source (about 80 MB); the downloads already include it.

Files come only from pinned sources and are checked before use. A broken download continues where it stopped, and you can stop it. **Install from a folder…** works without internet: run `python run.py --components` to see the files to copy. **Previous version** returns to the earlier version and **Remove** deletes the component.

## Where your data lives

Chats live in `.tablerond/` inside the project. Exclude that folder from Git. Deleting a chat moves its folder to `.trash` there. Drafts, keys, settings and teams are stored in the application's data folder; **About Tablerond** shows where it is. Keep that folder private.

Removing a project from the list stops its chats and keeps their files. If Tablerond cannot verify the saved chat locally, you can still read the history. CLI participants start new sessions and web search is off.

Before moving a portable copy to another computer, quit Tablerond. Saved keys may need to be entered again. Project folders and models travel separately.

## When something goes wrong

- **No reply** — check for a pending request, pause, sign-in or limit.
- **CLI not found** — press **Rescan** or choose the program with **Browse…**.
- **Key unavailable** — unlock the system key store and rescan. If needed, enter the key again.
- **HTTP 401 or 403** — check the provider, region and credential.
- **HTTP 429** — check your provider's rate and spending limits before trying again.
- **The window does not start** — the build opens the browser version instead. From source, install the desktop window under **Optional components** or use `--browser`.
- **Page locked** — reopen Tablerond from its launcher. Keep the private launch link to yourself.
