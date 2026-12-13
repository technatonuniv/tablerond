# Roadmap

Ideas, not commitments; the order is a suggestion.

## Done in 0.4

Modes (discussion, blind round, ask all), live replies with activity, parallel answers, summary on request and
on consensus, decisions bar and pins, `@name` addressing, answer now, answer again, brief replies, daily limits,
pause on everyone passing, attachments (text, images, web pages), web search per chat, search across chats,
export, drafts, other CLIs as participants with a Test button, privacy notice. Renamed to Tablerond.

## Done in 0.3

Project picker, chat history and continuing stopped chats, project → chats hierarchy, model and effort per
participant, CLI discovery, sign-in from the page, context and quota, English and Russian, responsive layout.

## Next

1. **Rename and delete chats** from the page (delete moves the folder to `.tablerond/.trash`).
2. **Topic templates.** Plan review, change review, choosing between options.
3. **Roles.** A participant as critic, architect or tester; the same CLI twice with different roles.
4. **Sessions for other CLIs** where a CLI supports resuming, instead of sending the whole chat.
5. **Cost view.** Spend per chat where the CLI reports it (Claude does).

## Needs a decision of the maintainer

- **Work mode.** Let one participant make the agreed changes in a separate branch or worktree. This lifts the
  read-only rule, so it stays out until it is decided on its own.
- **Remote access.** Only through a secure channel; the server deliberately listens on `127.0.0.1` only.

## Principles we keep

- Claude and Codex only read the project; any change happens outside the chat.
- **Stop** stops at once; quota is never spent without the user for longer than `max_run` replies.
- Standard library only, one process, no cloud, nothing loaded from the internet by the page.
