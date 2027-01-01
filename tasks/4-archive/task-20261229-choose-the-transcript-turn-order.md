# Choose the transcript turn order

Add an Oldest first / Newest first toggle in the settings pane. Keep Oldest first as the default and remember the selection across reloads. Apply the order to turns and to all messages and tool calls within each turn.

## Done when

- Both orders work on first load and when toggled. Switching order keeps the current message or turn in view and preserves expanded tool details.
- In both orders, live following keeps the newest activity visible when a new turn begins or the current turn grows. When the reader is elsewhere, those updates preserve the visible reading position. Verify with a current turn taller than the viewport.
- `g` goes to the top and `G` goes to the bottom in either order. Message and turn navigation follow the displayed order.
- Jump to latest goes to the bottom in Oldest first and the top in Newest first, resuming live following in both orders.
- A tool completion for an earlier turn updates its entry in place and preserves the turn's position.
- The README and architecture describe the shortcut and live-follow behavior in both orders.
