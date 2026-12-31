# Show when a turn is in progress

Show turn activity in the fixed reader controls using the existing one-second poll. Separate rollout lifecycle dispatch from tool-result matching so the same parser can report activity on the initial page and as the file grows. [Live turn feedback review](../3-done/task-20261231-evaluate-live-turn-feedback.md) · [Code cleanliness review](../3-done/task-20261231-assess-code-cleanliness.md)

## Done when

- A fresh recorded start shows “Turn in progress.” Its matching completion or abort clears it. A newer start takes precedence over late events from an earlier turn. The initial page and polls with no new entries show the current status. Existing tool-result matching and entry IDs pass their regression checks.
- A stale or undated unfinished turn shows “Turn status unknown.” Use two quiet minutes as the initial threshold and resume the spinner on fresh evidence. Verify failure and recovery, including a lifecycle-only poll and a start and finish between polls.
- In a browser, status changes preserve scroll position and focus in both sort orders. The status text is announced when it changes, and the indicator respects reduced motion.
