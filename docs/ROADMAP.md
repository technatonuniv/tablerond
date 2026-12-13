# Roadmap

Ideas, not commitments; the order is a suggestion.

## Done in 0.3

Project picker, chat history and continuing stopped chats, project → chats hierarchy, model and effort per
participant, CLI discovery (newest version), sign-in check and sign-in from the page, context and quota for
both participants, English and Russian interface, Markdown in the feed, responsive layout, portable settings,
macOS and Linux support.

## Next

1. **Summary.** A "Summarize" button: one participant writes the agreed decisions and open questions to
   `summary.md` next to the transcript.
2. **Who speaks next.** Turn order: alternate, Claude only, Codex only; "answer, you" for a given participant.
3. **Streaming.** Show a reply while it is written (`stream-json` partial messages, Codex `--json` events).
4. **Rename and delete chats** from the page (delete moves the folder to `.cc-chat/.trash`).
5. **Search** across the transcripts of a project.

## Later

6. **Topic templates.** Plan review, change review, choosing between options.
7. **More participants or roles.** E.g. a second Claude as a critic; roles defined in settings.
8. **Quota before the first reply for Claude**, if the CLI ever exposes it without a model call.
9. **Remote access.** Only through a secure channel and as a separate decision; the server deliberately listens
   on `127.0.0.1` only.

## Principles we keep

- Participants only read the project; any change happens outside the chat.
- **Stop** stops at once; quota is never spent without the user for longer than `max_run` replies.
- Standard library only, one process, no cloud, nothing loaded from the internet.
