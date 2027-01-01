# Navigate the transcript with the keyboard

Make long, tool-heavy conversations easier to skim from the keyboard. Keep the navigation cursor inside the viewport as the reader scrolls. Try a subtle border when the cursor is on a message. If it helps readers keep their place, keep it and make sure it can appear without shifting the text or moving keyboard focus.

## Done when

- `j` jumps to the next message and `k` jumps to the previous message, skipping tool entries. `n` and `p` jump to the start of the next and previous turn, respectively.
- `u` scrolls up and `d` scrolls down by two-thirds of the visible page height. Keep the current message as the cursor while any part of it is visible. When it scrolls out of view, move the cursor to the nearest visible message in the direction of travel. Apply the same rule after manual scrolling and turn jumps. When the viewport contains only tool activity, use the visible reading position as the cursor until a message comes into view.
- All shortcuts stop at the ends of the transcript. Check the cursor with a message taller than the viewport and with an expanded tool result that fills the viewport.
- The shortcuts stay out of the way while typing, using a picker, or using browser shortcuts with modifier keys.
- `g` jumps to the beginning and `G` jumps to the latest activity and resumes following. `c` copies the selected message's source Markdown when a message is visible.
- In a live transcript, check that updates preserve the reading position when scrolled up, keep following at the bottom, and make newly arrived entries reachable by keyboard.
