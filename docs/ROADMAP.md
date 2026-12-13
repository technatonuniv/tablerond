# Roadmap

Ideas, not commitments; the order is a suggestion.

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

1. **Work mode** — see "Needs a decision" below.
2. **`@file` in a message** to attach a project file while typing (the picker exists).
3. **Roles in a running chat** from the panel (the server already accepts them).
4. **Model comparison report**: the same question to several models in *Ask all*, with time, tokens and cost
   side by side.

## Not verified yet

- **Other CLIs** (the Gemini preset and custom commands, also with sessions) are covered by tests with a stand-in
  CLI only; no real Gemini or other CLI has been tried. Check on a machine that has one.
- **Spend from real CLIs.** Token and cost parsing follows the documented output of Claude (`result`) and Codex
  (`turn.completed`); the tests use stand-ins. Check the numbers on the first real chat.
- **GitHub issues** are created through `gh`, tested only up to the confirmation; try on a test repository.
- **macOS and Linux**: the new code uses only cross-platform calls (`git`, `gh`, `pathlib`); the test suite ran on
  Windows. Run it on the other systems.

## Needs a decision of the maintainer

- **Work mode.** Let one participant make the agreed changes — only in a separate branch or `git worktree`, never
  in the working folder; the user sees the diff and accepts or drops it; no push. This lifts the read-only rule
  (see `AGENTS.md`, Security), so it stays out until it is decided on its own.
- **Remote access.** Only through a secure channel; the server deliberately listens on `127.0.0.1` only.

## Left out on purpose

- **Polls and reactions.** Useful when several people share a chat; here there is one user, and the decisions bar
  and pins cover the need.

## Principles we keep

- Claude and Codex only read the project; any change happens outside the chat.
- **Stop** stops at once; quota is never spent without the user for longer than `max_run` replies.
- Standard library only, one process, no cloud, nothing loaded from the internet by the page.
