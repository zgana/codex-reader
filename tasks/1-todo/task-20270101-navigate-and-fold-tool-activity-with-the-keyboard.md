# Navigate and fold tool activity with the keyboard

Add tool disclosures to the reading cursor's `j` and `k` traversal alongside messages and Markdown fences. Press `l` to open the selected fold and `h` to close it. Show these keys in the keyboard reference.

## Done when

- The cursor visits visible tool summaries and calls in transcript order in both sort directions. It reaches calls inside open groups and skips children hidden by closed groups.
- A tool summary can be selected by click and remains operable through its native disclosure control. Opening or closing a fold keeps the cursor on its summary. If a fold hides the selected call, the cursor moves to the nearest visible parent summary.
- In a browser, verify keyboard traversal through a turn with messages, fences, and tools. Check that a live result, an automatic fold, and an order change preserve the selected target or move it to the appropriate visible summary without losing the reader's place.
