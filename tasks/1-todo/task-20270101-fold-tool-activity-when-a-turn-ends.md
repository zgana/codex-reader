# Fold tool activity when a turn ends

Use the recorded turn lifecycle to fold tool activity by default when a turn completes or is interrupted. Apply the same default to saved history and live updates, including runs with only one or two calls. Keep the summary available and preserve disclosures the reader has explicitly opened.

## Done when

- A matching turn-end event folds that turn's default previews even when the poll contains no entry changes. A late event for an earlier turn affects only its own turn. Quiet or disconnected states leave the current disclosure alone.
- Opening a saved completed turn shows the same compact tool activity as following that turn through completion. Late results update the affected call without reopening settled activity or hiding status changes.
- In a browser, automatic folding preserves the reading position away from the live edge and keeps the reply in view when following live activity. Verify oldest-first and newest-first order.
