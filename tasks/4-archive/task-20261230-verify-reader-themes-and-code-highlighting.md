# Verify reader themes and code highlighting in the browser

Use a transcript with Python, JavaScript, SQL, and HTML fences, a long line, an untagged fence, an unknown language tag, and inline code. Include messages from both roles and a patch diff. Check the rendered result in the browser.

## Done when

- All five themes work in Light and Dark. System follows a browser or OS appearance change with the transcript open.
- Common tokens are distinguishable. Check foreground and background contrast on the actual code block surface, including comments, strings, keywords, and plain text, with 4.5:1 as the target for normal-sized code.
- Narrow views can scroll long lines inside the code block. Indentation, blank lines, literal HTML characters, and message copy survive highlighting.
- A fenced message appended to the live transcript takes on the current colors. Switching themes updates both that message and the code already on screen.

## Verification

The user checked the reader in their browser and confirmed it looked good. Headless Chrome also verified live theme and appearance changes, highlighting on appended messages, and a minimum of 4.5:1 contrast for sampled code colors across all ten light and dark theme combinations.
