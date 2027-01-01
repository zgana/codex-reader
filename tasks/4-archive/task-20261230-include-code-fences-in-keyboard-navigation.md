# Include code fences in keyboard navigation

Extend the reading cursor to select a message or a fence. For a message with two fences, `j` visits the stops in this order. `k` retraces them.

| Transcript order | `j` visitation order |
| --- | --- |
| Oldest first | Message → first fence → second fence |
| Newest first | Second fence → first fence → message |

Fences stay in authored order on the page, so the newest-first sequence can scroll upward within a message.

## Done when

- `j` and `k` move through messages and fences in the specified order, skip tool entries, and stop at the ends of the transcript. A jump brings the selected fence into view, including when it is taller than the viewport.
- The outline marks the selected fence or message without shifting the text or moving keyboard focus. Clicking a fence selects it. Links, buttons, and text selection keep their usual behavior.
- `c` copies the outlined fence's code or the outlined message's source Markdown.
- `n` and `p` use the containing message's turn when a fence is selected. `g` and `G` still land on messages. `u` and `d` keep their scrolling and message stepping at page edges.
- Scrolling keeps a selected fence outlined while any part of it is visible. Once it leaves the viewport, the usual visible-message selection rules apply. Reordering or appending entries preserves the selected fence and reading position when the reader is away from the live edge. Following new activity still works at the live edge.
