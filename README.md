# Tablerond

**What would a second reviewer catch?** Bring Claude Code, Codex CLI, local models and cloud APIs
into one chat. Let them read a change independently, compare their answers, then ask them to
challenge each other’s assumptions.

> We’re adding retries to the checkout flow. If the first request succeeds but the reply gets
> lost, could we charge someone twice? Point to the code and suggest a test.

Start with a **Blind round** to get independent first opinions. Ask a follow-up with `@codex`,
bring in another model for a verdict, or save a summary of what everyone agreed on.

[User guide](guides/en.md) · [Supported providers](docs/API_PROVIDERS.md) · [Settings and troubleshooting](docs/REFERENCE.md)

## Try it in a minute

[Download Tablerond](https://github.com/technatonuniv/tablerond/releases/latest). Python is included in
the desktop downloads. Choose the file for your computer or take one portable ZIP with you.

| Download | How to start |
| --- | --- |
| Windows x64 | Run the setup file. Leave the desktop shortcut selected if you want one. |
| macOS | Pick Apple silicon (arm64) or Intel (x64). Open the DMG, copy Tablerond to a writable folder and open the app. |
| Linux x64 | Make the AppImage executable and run it. If your system lacks FUSE, use the ZIP instead. The window needs the system's `libEGL` and `libxcb-cursor` (packages `libegl1` and `libxcb-cursor0` on Debian and Ubuntu); without them the page opens in your browser. |
| Portable ZIP | Extract the whole folder. Open `Tablerond.exe`, `Tablerond-macOS.command` or `Tablerond-Linux`. Keep the `runtime` folder with them. |

The Tablerond window opens. Choose **Add project**, pick a folder, then **New chat** and write your
question. Chats, the Library and Teams are tabs
at the top of the left panel, with Settings below them; **Details** on the
right holds the participants and tools of the open chat. Press Ctrl+K to search all conversations. Choose
**View → Split view** to see two chats at once, or right-click a tab to open it in a new window. If work is
still running when you close the window, Tablerond asks whether to keep it running in the tray.

The same app also works as a page in your browser: start it with `--browser`, or choose **File → Open the
browser version**. The builds fall back to the page when the window cannot start, for example on a Linux
system without the Qt libraries. Use the small launcher window to reopen the page or quit. When running from
source, open the local HTML file printed in the terminal. Keep the launcher file and the data folder private.

**Taking the ZIP to another computer?** Quit before moving it. Your `data` folder contains private
settings and drafts. Saved keys can require re-entry after a move. Project folders and models travel separately.

The desktop builds have no publisher certificate or Apple notarization. Your system may warn you or
block them. Check the [release checksums](https://github.com/technatonuniv/tablerond/releases/latest)
and follow your organization's software policy.

<details>
<summary>Run from source or try simulated replies</summary>

For the source checkout, use [Python 3.14 or later](https://www.python.org/downloads/).
Run `python run.py --open` or use `Start-Tablerond.cmd` on Windows and `./start.sh` on macOS and Linux.
From source the page opens until you install the desktop window component (below); after that the window
starts and `--browser` keeps the page.

Run `python run.py --demo --open` from source or pass `--demo` to a desktop launcher.
The demo simulates replies without an API key or model calls. File operations and web page downloads are real.

</details>

## Connect your models

- **Already using [Claude Code](https://docs.claude.com/en/docs/claude-code) or [Codex CLI](https://github.com/openai/codex)?**
  Tablerond looks for them automatically. If a CLI is missing, press **Rescan**, then use the folder
  button beside its name to select the program or paste the full path. **Find automatically** clears
  a manual choice. The same setting applies to every seat, template and chat that uses that CLI.
  Open **Model** to choose a model or enter its ID. Extra seats can use different models.
- **Have an API key?** Choose **Add API**, select the provider and region, enter the model ID
  and check the destination before pasting your key. The [38 connection presets](docs/API_PROVIDERS.md)
  include OpenAI, Anthropic, Gemini, Kimi, GLM, Qwen, DeepSeek and OpenRouter.
- **Running a local model?** Start Ollama or LM Studio, then choose it under **Add API**.
  Check whether your server forwards requests to a cloud service.

Use **Ask all** to compare independent answers side by side. It also works with a single model.
Choose **Discussion** for a back-and-forth conversation. You can pause, add context or stop at any time.

## What leaves your computer?

Tablerond runs a local server. Chats stay in `.tablerond/` inside each project, so add that folder
to your `.gitignore`. Cloud services receive the prompts you send them. A command-line tool can
read project files according to its permissions. A direct API connection receives text only.

Under **Project access**, choose a rule for each API profile in that project.

| Choose | When Tablerond asks you |
| --- | --- |
| **Every request** | Before each call. You can read the exact prompt and decline. |
| **Once per chat** | Once while a chat is active. This is the default. A restart, stop or fork requires a fresh decision. |
| **Free discussion** | No further prompts when you select this profile in this project. Spending limits still apply. |

Sharing files and web pages is off by default. Git changes have their own switch, also off by default.
Other replies may already quote the material. Use **Every request** to check sensitive conversations.

Removing a project stops its chats and keeps their files. If Tablerond cannot verify a saved chat
against its local record, the history stays readable. CLI participants start new sessions and
web access is off. Review these settings after importing or moving a chat.

Keys last until the server stops unless you choose **Remember the key on this computer**.
Tablerond uses Windows DPAPI, macOS Keychain or Linux Secret Service. If secure storage is unavailable,
you can still use a key for the current run. [How to save or clear a key](docs/REFERENCE.md#save-a-key-securely)

Each real reply can cost money. Set daily call limits and enter token prices to estimate spending.
Check your provider’s billing limits too. [Costs and quotas](docs/REFERENCE.md#costs)

## From a review to a change

Discuss a Git diff, pin useful replies and save the next steps as `PLAN.md`. Work mode is off by
default. If you ask Claude Code or Codex CLI to implement a change, Tablerond gives it a separate
Git working copy. Review the full diff, then keep the branch, apply the edits to your working folder
or discard them. [Review and recovery](docs/REFERENCE.md#reviewing-changes-and-recovering-work)

## Help in your language

**Help → Guide** (F1) opens the offline guide: fifteen chapters that walk through every part of the app.
On the page it is the **?** button. Choose the interface language in **Settings → General** (on the page,
at the bottom of the sidebar). You can set a different discussion language under **More options**.

[Arabic](guides/ar.md) · [Chinese, simplified](guides/zh-Hans.md) · [Chinese, traditional](guides/zh-Hant.md) ·
[Dutch](guides/nl.md) · [English](guides/en.md) · [French](guides/fr.md) · [German](guides/de.md) ·
[Hebrew](guides/he.md) · [Hindi](guides/hi.md) · [Italian](guides/it.md) · [Japanese](guides/ja.md) ·
[Korean](guides/ko.md) · [Polish](guides/pl.md) · [Portuguese](guides/pt.md) · [Russian](guides/ru.md) ·
[Spanish](guides/es.md) · [Turkish](guides/tr.md) · [Ukrainian](guides/uk.md)

## Teams and reports

Open **Teams → New team**. Start with one Architect, an objective and one acceptance criterion
per line. Add contributors with assignments or separate auditors if needed. Choose a text-only
assignment or a registered project. You can select UTF-8 files, individual decisions and text
attachments from one saved discussion. Review the copied material before creating the run.

In **Staffing policy** choose how much the Architect can delegate. Start with a supervised run.
For file work, enable work mode and specify the paths, writers (such as S1) and allowed
operations. Set separate policies for edits, tests and ZIP builds. Give parallel tasks
separate copies. Assign a reviewer outside the delivery group when code needs independent review.

**Check readiness** makes no model calls. Each **Preview request** shows the exact prompt
and recipient. **Send this request once** authorizes one call. **Run a batch** can authorize
multiple requests with time, concurrency and call limits. Local and cloud API profiles share
daily limits with chats. Reports use stateless text requests. File work has separate controls.
CLI connections remain unavailable for Team until their embedded actions can be isolated.
The owner can pause, freeze a participant, convene a meeting, return work or accept a report.
A question or suggestion preserves submitted work. A direction reopens affected tasks.
After checking a candidate, record any confirmed defects to improve future comparisons.
Acceptance saves a local checkpoint. Transferring files and accepting an archive each need
a separate owner decision. A protocol check uses disposable input and can cost three calls.

After a restart, review the saved state and take control before continuing. Use **New run**
after acceptance or Stop, or **Copy roster** for a separate team. Protect the portable data
folder. It contains the brief, selected inputs, attempts and reports under `teams/`.
Demo runs use `teams-demo/` and stand-in participants. See the [reference](docs/REFERENCE.md#teams).

**Observer** shows assignments and decision history. **Forecast and usage** separates estimates
from recorded usage. **Checkpoints and backups** saves selected data locally or downloads an
encrypted archive. Store the password separately. Local data stays unencrypted. Imported
snapshots can be reconstructed in a new copy after you select and review the destination.
Team controls, the Library and the offline guide are available in all 18 languages, and a team writes its
reports in the language of the interface.

In **Participants → Check for CLI updates**, check one installation or all recognized copies.
Automatic public metadata checks are off by default. Tablerond never installs updates or changes
your selected CLI during a check.

## Chat library

Open the **Library** tab to keep chats from Tablerond, Codex, Claude Code, Gemini CLI,
Gemini Apps (a Takeout export) and Antigravity in one place. Tablerond only reads the sources.
**Connect a source** shows a preview first. Nothing is added until you select projects and confirm.
Reading a large source, adding chats and indexing show their progress with **Stop**.

For each source choose how it is kept. **Index only** stores a pointer and reads the chat when you open it.
**Copy** keeps a snapshot that stays readable after the source is gone. **Mirror** follows the source and
keeps every earlier version. Copying attached files is a separate choice. Folders, names, pins, Archive
and Trash change only the library, never the source. The catalogue lives in `data/library/`.

Search finds exact phrases and words and opens the chat at the matching message. Chats of a source read
in place are found by title; their messages are searched once you allow a local text index for that
source. Indexing starts by itself. A copy takes about twice the size of its text, both search indexes
included, and a transcript of hundreds of MiB is read and indexed without loading it into memory. **Export** saves a chat, a folder, a project, a source, search results
or the whole library as HTML, Markdown, JSON or a portable archive that **Restore an archive** brings back
into new or existing projects.

### Optional components

Some features need extra software. Tablerond downloads it itself when you click **Install**, either in
**Library → Optional components** or right where the feature asks for it:

| Component | What it adds | Download |
| --- | --- | --- |
| Password-protected archives | Encrypts portable archives with a password | about 4 MB |
| Search by meaning | Finds related conversations even when the words differ, on your computer only | about 500 MB |
| Desktop window (Qt) | The Tablerond window when you run from source (the downloads already include it) | about 80 MB |

Files come only from the pinned sources and are checked before use; a broken connection continues where
it stopped. You can remove a component or return to its previous version. Without internet access, run
`python run.py --components` to see the files, copy them to the computer and choose **Install from a
folder**. Search by meaning has no build for Intel Macs.

**Continue in Tablerond** turns selected chats into a new paused chat. The old messages are labelled
History and nothing is sent until you write. **Open in** offers the original, a branch or a new
conversation with context in Codex, Claude Code, Antigravity, Gemini CLI or Gemini Apps, depending on
what the installed client supports. By default it opens an unsent draft with the context ready to paste.

## Team simulation

Start Tablerond with `--demo` and choose **Team simulation** in the **Teams** tab. No project
or account is needed. Try a solo report or a sample edit. Set the dispatch allowance to 3
to see a pending edit pause before execution. Select review level 4 to try a split vote
or a critical finding. The two examples use in-memory files and simulated participants,
tests and builds. Closing the dialog clears the simulation. Regular chats are unchanged.

## Working copies

Enable work mode in defaults, then open **Working copies** in the chat panel or on a Team
member. Enter relative UTF-8 file paths, including any new paths, and select write access and
tools separately. Review the baseline before creation. Git uses a fresh branch from HEAD.
A plain folder stays outside Git. Keep the portable data folder outside your project.

Review the exact request and recipient before sending. Confirm the proposed tool separately.
Optional checks compare text or validate JSON. Build creates a source ZIP. Neither runs project
code. Review all comparison pages before transferring files. Team requires acceptance first.
Snapshots and ZIPs remain under `copies/` or `copies-demo/` after removing a working copy.
Demo participants are simulated. File operations on a selected project are real.

[Security and privacy](docs/REFERENCE.md#security) · [Architecture](docs/ARCHITECTURE.md) ·
[Roadmap](docs/ROADMAP.md) · [Changelog](CHANGELOG.md) · [Contributing](AGENTS.md) · [MIT license](LICENSE)
