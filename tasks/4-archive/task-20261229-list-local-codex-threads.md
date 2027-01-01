# List local Codex threads

Find available threads through the reader's local session discovery and gather the metadata agreed in the picker design. Use the same title lookup as [Show the chat title](task-20261229-show-the-chat-title.md) so the list and transcript agree on a thread's name.

Return a row for each readable rollout with its thread ID, display title, starting working directory, and last activity. Use rollout modification time for activity, consistent with `--latest`. The rollout's path within its sessions directory identifies the selection, including when metadata is missing.

## Done when

- The list comes from the configured Codex sessions directory and shows available threads in the agreed activity order.
- Threads with duplicate titles or missing metadata are still identifiable and selectable. A missing or unreadable rollout can be skipped while the rest of the list remains available.
- Listing threads leaves transcript loading to the open operation and remains responsive on a large session history.
