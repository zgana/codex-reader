# Improve fidelity for live and interrupted turns

Show the complete available conversation when a Codex turn is interrupted and retried, make turn activity visible while reading, and prototype replies that grow in place for a running CLI session. Keep direct rollout reading available for saved history and sessions without a shared App Server. [Review epic](epic-010-20261230-review-reader-quality-and-flexibility.md)

## Tasks

1. [Resolve the current rollout by logical thread ID](task-20261231-resolve-the-current-rollout-by-logical-thread-id.md)
2. [Replay bounded rollout ancestry](task-20261231-replay-bounded-rollout-ancestry.md)
3. [Handle rollout changes in an open transcript](task-20261231-handle-rollout-changes-in-an-open-transcript.md)
4. [Read compressed rollout history](task-20261231-read-compressed-rollout-history.md)
5. [Recover from malformed and unterminated rollout records](task-20261231-recover-from-malformed-and-unterminated-rollout-records.md)
6. [Show when a turn is in progress](task-20261231-show-when-a-turn-is-in-progress.md)
7. [Simplify browser entry updates](task-20261231-simplify-browser-entry-updates.md)
8. [Prototype opt-in attachment to a shared CLI App Server](task-20261231-prototype-opt-in-cli-app-server-attachment.md)
9. [Render streamed assistant replies in place](task-20261231-render-streamed-assistant-replies-in-place.md)

Explicit CLI attachment and reply streaming were verified with a disposable Codex server. Broader App Server discovery, history, and live observer paths for Desktop and VS Code are candidates for future work. [App Server evaluation](task-20261231-evaluate-app-server-integration.md)
