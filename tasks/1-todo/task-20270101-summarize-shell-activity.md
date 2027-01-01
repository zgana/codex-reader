# Summarize shell activity

Use recorded command actions to give reads, searches, and file listings compact labels such as `Read ARCHITECTURE.md` or `Search for tool-run in src`. Give other commands a short command label. Summarize groups by the work they contain and keep the recorded command, output, and raw details available on expansion.

## Done when

- Most investigations fit on one line. A compound command can describe its recorded actions and show its command-level exit status.
- Groups of known commands have meaningful summaries, and nonzero exits remain visible when the group is folded. A search with exit status 1 has a neutral status when the tool uses it for no matches.
- Calls with missing or unrecognized action metadata get a usable label from the recorded command or tool name. Live results update the existing entry and preserve its disclosure state.
