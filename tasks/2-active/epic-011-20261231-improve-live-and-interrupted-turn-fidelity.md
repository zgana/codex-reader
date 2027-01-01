# Improve fidelity for live and interrupted turns

Show the complete available conversation when a Codex turn is interrupted and retried, make turn activity visible while reading, and prototype replies that grow in place for a running CLI session. Keep direct rollout reading available for saved history and sessions without a shared App Server. [Review epic](../3-done/epic-010-20261230-review-reader-quality-and-flexibility.md)

## Tasks

1. [Resolve the current rollout by logical thread ID](../3-done/task-20261231-resolve-the-current-rollout-by-logical-thread-id.md)
2. [Replay bounded rollout ancestry](../3-done/task-20261231-replay-bounded-rollout-ancestry.md)
3. [Handle rollout changes in an open transcript](../3-done/task-20261231-handle-rollout-changes-in-an-open-transcript.md)
4. [Read compressed rollout history](../3-done/task-20261231-read-compressed-rollout-history.md)
5. [Recover from malformed and unterminated rollout records](../3-done/task-20261231-recover-from-malformed-and-unterminated-rollout-records.md)
6. [Show when a turn is in progress](../3-done/task-20261231-show-when-a-turn-is-in-progress.md)
7. [Simplify browser entry updates](../3-done/task-20261231-simplify-browser-entry-updates.md)
8. [Prototype opt-in attachment to a shared CLI App Server](../1-todo/task-20261231-prototype-opt-in-cli-app-server-attachment.md)
9. [Render streamed assistant replies in place](../1-todo/task-20261231-render-streamed-assistant-replies-in-place.md)

Use the explicit CLI prototype to verify the attachment lifecycle before considering default integration. Evaluate broader App Server discovery and history against the rollout fallback if Reader adopts the connection. Desktop and VS Code each need a verified observer path before Reader offers streaming for them. [App Server evaluation](../3-done/task-20261231-evaluate-app-server-integration.md)
