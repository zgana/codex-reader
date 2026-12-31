# Evaluate live turn feedback

Define what Reader should show during an active turn, from a turn-in-progress indicator to a reply that grows in place as text arrives.

## Done when

- Specify how recorded start, completion, and abort events affect the indicator, including what to show on initial load, when a poll returns no new entries, and when a file ends mid-turn.
- Decide whether the current polling interval is sufficient for the indicator. Describe how a growing reply should behave when the reader is following the live edge or reading earlier messages in either sort order.

## Findings

- The parser reads `task_started`, `task_complete`, and `turn_aborted` to group entries. The initial page and polling endpoint expose entries and their cursor. An in-process check confirmed that opening a file mid-turn and appending lifecycle records on their own produce no visible entry or cursor change. The indicator needs its own current state in both responses. [Rollout parser](../../src/codex_browser/rollout.py#L171) · [Page and update routes](../../src/codex_browser/server.py#L130)
- The legacy fixture and both files from the interrupted thread contained whole assistant messages, including commentary, with no assistant text deltas observed. The installed Codex rollout paired starts with both completion and abort records and included timestamps on those markers. The fixture's lifecycle records have no timestamps. [Saved fixture](../../tests/fixtures/saved-rollout.jsonl) · [Interrupted-rollout review](task-20261231-review-rollout-compatibility.md)

## Turn indicator

- Put a small spinner with the label “Turn in progress” in the fixed reader controls. Announce changes in the status text and respect reduced motion. Keep it visible in either sort order without moving the transcript, changing focus, or interrupting reading. [Reader controls](../../src/codex_browser/templates/transcript.html#L469)
- Start on a complete `task_started` record. Stop on the matching `task_complete` or `turn_aborted`. A new start supersedes the previous one, and a terminal record for an older turn leaves the current one alone. For legacy terminal records without a turn ID, apply the record to the latest marked turn. Require an explicit start marker for legacy histories as well.
- On initial load, show activity if there is an unmatched start and recent recorded progress for that turn. If the file ends mid-turn, treat the missing terminal record as unresolved. After two minutes without evidence of progress, show a quiet “Turn status unknown” label in place of the spinner. The two-minute threshold controls the display and is a starting point to tune in use. A live start or newly observed progress for that same turn can restore the spinner. On initial load of an unmatched turn without usable timestamps, show the unknown state until such evidence arrives. Use the time of the start or later records attributable to that turn to judge recency.
- Include the latest activity state on initial render and in every successful poll, including `entries: []` with an unchanged cursor. If start and finish land in the same poll, show the resulting idle state. On a poll failure, suppress the spinner while the existing unavailable notice is shown and restore the status from the next successful response. Keep the current one-second poll delay for this first version. In an active tab, it adds up to roughly one polling interval after Reader can see a finished record, plus request time. Measure from a record being written to the indicator changing when verifying the implementation. [Browser polling](../../src/codex_browser/static/transcript.js#L365)

## Streaming replies

- Start this once a source can supply assistant text deltas for the session the user is already running. Polling faster or pushing the same JSONL updates can reduce delivery time for recorded events. Token-level text requires a source that supplies it. [App Server evaluation](../1-todo/task-20261231-evaluate-app-server-integration.md)
- Grow one assistant bubble per source item in place. Use escaped text during streaming and render the authoritative final item with the normal Markdown renderer in that same bubble. On reconnect, replace the draft from an authoritative snapshot if available. Otherwise hold the draft until the final item arrives, then reconcile it using the same item ID. If the turn aborts without a final item, leave any text already shown in the open page and mark it interrupted. Reloads show the history the source can recover.
- When following, keep the newest content in view at the bottom in oldest-first order and at the top in newest-first order. Away from the live edge, keep the current reading anchor and viewport offset, preserve text selection in unchanged content and open tool folds, and leave Jump to latest available. Check both incremental growth and the final Markdown reflow. [Current follow and anchor behavior](../../src/codex_browser/static/transcript.js#L274) · [Code cleanliness review](task-20261231-assess-code-cleanliness.md)

## Verification for implementation

- Exercise a fresh mid-turn open, a stale or undated mid-turn open, a lifecycle-only poll, a start and finish in one poll, abort and retry, a late event for an earlier turn, and poll failure and recovery. Use a controlled clock to verify the transition to unknown and back on fresh progress.
- In a browser, verify status changes without scroll or focus movement in both sort orders. For streaming, check following at the live edge, reading earlier content, a tool fold staying open, a selected message or code fence staying in place, and a final item appearing exactly once after reconnect.

All 43 existing tests passed. The lifecycle-only behavior above was checked through the current page and polling routes. The proposed indicator and streaming behavior are design decisions for follow-up work.
