# Handle rollout changes in an open transcript

Handle the case where Reader is already polling a logical thread when Codex switches that thread to a continuation. Decide how the view catches up when the new continuation replaces entries from the interrupted attempt. [Rollout compatibility review](../3-done/task-20261231-review-rollout-compatibility.md)

## Done when

- An open logical-thread view detects the change and either follows it in place or offers a clear action to reload the current history. The resulting transcript agrees with a fresh open and contains the retried prompt once.
- Verify the switch in both sort orders, including reading away from the live edge. Preserve the reading position when the anchor survives. If a reload is needed or the anchor disappears, verify the behavior the reader sees. An explicitly selected file remains bound to that file.
