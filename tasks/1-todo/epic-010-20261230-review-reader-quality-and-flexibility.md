# Review reader quality and flexibility

Review how easy Codex Reader is to maintain and how well it can support richer live updates and changes to Codex history storage. Record the evidence, tradeoffs, and recommended scope and order for separate follow-up epics. This epic ends with those decisions. Implementation and follow-up epic drafting happen in later rounds.

## Review tasks

1. [Assess code cleanliness](#assess-code-cleanliness)
2. [Review rollout compatibility](#review-rollout-compatibility)
3. [Evaluate live turn feedback](#evaluate-live-turn-feedback)
4. [Evaluate App Server integration](#evaluate-app-server-integration)

### Assess code cleanliness

Look for repetition and nesting that make behavior harder to change. Start with rollout event dispatch, late tool-result matching, and browser updates that mix tool patching with transcript order and reading position. Identify the smallest refactors worth doing and the regression checks needed to preserve selection, scroll position, and expanded details in both sort orders.

### Review rollout compatibility

Assess which saved and growing rollouts Reader can discover and display today. Confirm the gaps around compressed history, reverted threads with a separate rollout ID, malformed complete records, and saved files without a final newline. Decide which cases belong in file-reader compatibility work and which could be handled through a Codex API for thread discovery and history.

### Evaluate live turn feedback

Define what a turn-in-progress indicator can infer from recorded start, completion, and abort events, including what it should show when a file ends mid-turn. Decide whether the existing poll is sufficient for the indicator and what the browser needs to update a streaming reply in place while the user reads or follows the latest activity.

### Evaluate App Server integration

Check whether Reader can join the same App Server as an existing CLI session and receive assistant text deltas for turns the CLI starts. Check mid-turn attachment, reconnect, and how final items reconcile with streamed text while the originating client handles input and approvals. Assess Desktop and VS Code attachment separately. Compare the history APIs with the current file and SQLite lookups, and document where direct file reading is still needed. [Codex App Server](https://learn.chatgpt.com/docs/app-server)
