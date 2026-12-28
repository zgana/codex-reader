# Apply transcript updates in the browser

Poll for changes roughly once a second. Append new entries to their turns and patch changed entries in place. Preserve the existing page and the state of its controls as updates arrive.

## Done when

- In a browser, appended messages appear in conversation order, including when a message starts a new turn.
- An expanded tool call stays open and shows its result when the result arrives. Text selected elsewhere in the transcript stays selected.
