# Evaluate App Server integration

Find out whether Reader can observe an existing Codex session through the server that owns it. Evaluate the shared CLI daemon first, then assess what access Desktop and VS Code offer. [Codex App Server](https://learn.chatgpt.com/docs/app-server)

## Done when

- Verify whether a second client can receive assistant text deltas for a turn started in the CLI, including when it joins mid-turn or reconnects. Check how the final item reconciles with streamed text while the CLI continues to handle input and approvals.
- Record what was verified for the CLI, Desktop, and VS Code, and any constraints on attachment or session lifecycle.
- Compare the history APIs with current file and SQLite lookups, including the interrupted-turn continuation from the [rollout compatibility review](../3-done/task-20261231-review-rollout-compatibility.md). Recommend where to use the APIs and where direct file reading is still needed.
