# Render structured tool completions

Use recorded command and file-change completions for shell results and unified diffs. Keep the script inputs and the output printed by each `exec` call accessible.

## Done when

- Mixed scripts show command output, exit status, and file changes from the structured events, even when the script prints different output.
- A matching ID updates the original tool row. An operation with its own ID appears in its recorded turn. A late or repeated completion keeps row identity stable.
- Saved and live transcripts show the same results, and rollouts with script output alone still have readable previews.
