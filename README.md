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

[Download Tablerond for Windows, macOS or Linux](https://github.com/technatonuniv/tablerond/releases/latest).
Unpack the archive into a folder you can write to. You’ll need
[Python 3.11 or later](https://www.python.org/downloads/). Tablerond uses the Python standard library.
You can also clone this repository and run it directly.

From the Tablerond folder, run the demo.

```sh
python run.py --demo --open
```

If your system calls Python 3 `python3`, use that command instead.
The demo opens in your browser and simulates replies without an API key or model calls.
Choose **+** to add an empty folder, open **New chat**, type a question and press **Start**.
File operations and web page downloads are real even in the demo.

## Connect your models

Stop the demo with **Ctrl+C**. Start Tablerond with `python run.py --open`, double-click
`Start-Tablerond.cmd` on Windows or run `./start.sh` on macOS and Linux. The macOS download also
includes `Start-Tablerond.command`. Keep the launch link private.

- **Already using [Claude Code](https://docs.claude.com/en/docs/claude-code) or [Codex CLI](https://github.com/openai/codex)?**
  Select it under **Participants** and sign in if prompted.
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

Open **?** for the offline guide. Choose the interface language at the bottom of the sidebar.
You can set a different discussion language under **More options**.

[Arabic](guides/ar.md) · [Chinese, simplified](guides/zh-Hans.md) · [Chinese, traditional](guides/zh-Hant.md) ·
[Dutch](guides/nl.md) · [English](guides/en.md) · [French](guides/fr.md) · [German](guides/de.md) ·
[Hebrew](guides/he.md) · [Hindi](guides/hi.md) · [Italian](guides/it.md) · [Japanese](guides/ja.md) ·
[Korean](guides/ko.md) · [Polish](guides/pl.md) · [Portuguese](guides/pt.md) · [Russian](guides/ru.md) ·
[Spanish](guides/es.md) · [Turkish](guides/tr.md) · [Ukrainian](guides/uk.md)

## Project notes

[Security and privacy](docs/REFERENCE.md#security) · [Architecture](docs/ARCHITECTURE.md) ·
[Roadmap](docs/ROADMAP.md) · [Changelog](CHANGELOG.md) · [Contributing](AGENTS.md) · [MIT license](LICENSE)
