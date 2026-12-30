# Choose the transcript turn order

Add an Oldest first / Newest first toggle in the settings pane. Keep Oldest first as the default and remember the selection across reloads. Sort whole turns. Within each turn, keep messages and tool activity in chronological order.

With Newest first, new turns appear above existing turns, and new entries in the current turn still arrive at its end. If that turn fills more than a viewport, the newest entry can be well below the top of the page. Base following and Jump to latest on where the latest activity actually appears.

## Done when

- Both orders work on first load and when toggled. Switching order keeps the current message or turn in view and preserves expanded tool details.
- In both orders, live following keeps the newest activity visible when a new turn begins or the current turn grows. When the reader is elsewhere, those updates preserve the visible reading position. Verify with a current turn taller than the viewport.
- `g` goes to the top and `G` goes to the bottom in either order. Message and turn navigation follow the displayed order.
- Jump to latest goes to the latest activity and resumes following in either order. In Newest first, verify that it can land below the top of a tall turn and that `G` still goes to the bottom of the transcript.
- A tool completion for an earlier turn updates its entry in place and preserves the turn's position.
- The README and architecture describe the shortcut and live-follow behavior in both orders.
