# Assess code cleanliness

Look for repetition and nesting that make Codex Reader harder to change. Start with rollout event dispatch, late tool-result matching, and browser updates that mix tool patching with transcript order and reading position.

## Done when

- Record the smallest refactors worth doing, with code references and the behavior each would make easier to change.
- Identify the regression checks needed to preserve selection, scroll position, and expanded tool details during live updates in both sort orders.
