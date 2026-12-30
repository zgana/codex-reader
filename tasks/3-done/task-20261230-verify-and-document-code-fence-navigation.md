# Verify and document code fence navigation

Check the navigation and clipboard behavior in a real browser and update the reader's keyboard reference, README, and architecture notes.

## Done when

- In both transcript sort orders, step forward and backward across a message with multiple fences, a message with no fences, and a stretch of tool activity. Check turn and transcript jumps from a selected fence.
- Reach a fence taller than the viewport, scroll within it, then scroll past it. Click a fence to select it and check that dragging to select code still works.
- Paste code from highlighted and plain fences and compare it with the fence text, including tabs, blank lines, and literal HTML characters. Copy a parent message and check that the pasted Markdown still includes the fence delimiters.
- Append a message with a fence while reading away from the live edge. Check that the outlined fence and its position survive the update and that the new fence is reachable. Also check that the reader follows the update at the live edge.
- The keyboard reference and README describe `j`, `k`, and `c` for both messages and fences. The architecture notes record the visitation order in both sort settings.

## Verification

Headless Chrome passed traversal in both sort orders, jumps from fences, and selection with mouse clicks and text drags. Clipboard reads matched highlighted and plain code, source Markdown, and file paths. Live updates preserved the selected fence and its viewport position away from the live edge, followed new messages at both live edges, and made appended fences reachable. All 43 unit tests passed.
