# Render tables and basic Markdown formatting

Make pipe tables and strikethrough readable in transcript messages. The current renderer already handles bold, italic, and headings. Check how they look alongside code, tables, and one another in a real reply. Look for underline syntax in actual messages before deciding whether it needs explicit support. Keep raw HTML escaped, including `<u>`.

The sampled repository rollouts contained pipe tables and no underline examples. Underline remains escaped when written as HTML.

## Done when

- A pipe table renders with header cells and readable rows. A wide table can scroll within the message at narrow widths.
- Bold, italic, strikethrough, and headings remain distinct, and code spans and blocks display their contents literally.
- The same formatting works in the initial transcript and in a message appended during a live session.
