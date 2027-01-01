# Set the folding depth for all tool activity

Use `0` and `1` to set how much tool activity is visible across the current transcript. `0` folds all tool activity to its top-level summaries. `1` shows each call's compact preview, including calls inside groups. Full command output, full diffs, and Raw stay folded at either depth. Use a depth-based action so higher levels can be added later.

## Done when

- Each shortcut sets the specified depth across the open transcript, including offscreen turns and previously expanded tool details. Pressing the same key again has the same result. The keyboard reference lists both shortcuts.
- After either shortcut, readers can still use `h` and `l` or click to adjust individual folds. Each shortcut applies to the activity currently in the transcript. New activity follows the usual live folding rules.
- In both sort orders, the bulk change preserves the reading position and keeps the selected target if it is visible. If the fold hides that target, the cursor moves to its nearest visible tool summary.
