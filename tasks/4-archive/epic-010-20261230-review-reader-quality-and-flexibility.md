# Review reader quality and flexibility

Review how easy Codex Reader is to maintain and how well it can support richer live updates and changes to Codex history storage. Record the evidence, tradeoffs, and recommended scope and order for separate follow-up epics. This epic ends with those decisions. Implementation and follow-up epic drafting happen in later rounds.

## Tasks

1. [Review rollout compatibility](task-20261231-review-rollout-compatibility.md)
2. [Assess code cleanliness](task-20261231-assess-code-cleanliness.md)
3. [Evaluate live turn feedback](task-20261231-evaluate-live-turn-feedback.md)
4. [Evaluate App Server integration](task-20261231-evaluate-app-server-integration.md)

## Recommended follow-up order

1. Fix rollout selection by logical thread ID and replay the bounded ancestry so an interrupted and retried turn opens with the same complete transcript through all selectors. Address compressed history and malformed records in the file reader.
2. Add a turn indicator using the current poll. Separate rollout lifecycle handling from tool-result matching as part of that work.
3. Prototype opt-in streaming against an existing shared CLI App Server. Separate browser entry insertion, tool patching, and reading-position handling before growing assistant replies in place. Keep rollout reading available and verify supported Desktop or VS Code attachment separately before claiming either surface.
