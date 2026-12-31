# Replay bounded rollout ancestry

Read the ancestor prefixes named by `history_base` before the selected continuation. Use the recorded byte and ordinal boundaries so that the abandoned tail does not appear in the resumed conversation. [Rollout compatibility review](../3-done/task-20261231-review-rollout-compatibility.md)

## Done when

- A synthetic interrupted-and-retried rollout opens with the earlier history and the retried prompt exactly once through `--thread`, `--latest`, the implicit selector, and the picker. Opening the continuation directly also reads its ancestry when the base is available.
- A chain with multiple continuations preserves turn order and keeps stable, unique entry IDs as the current file grows. Show a clear diagnostic for missing bases, invalid cutoffs, or cycles. Mark any displayed incomplete history as partial.
