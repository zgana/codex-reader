# Identify and copy message code fences

Mark fenced code blocks in the message Markdown renderer so the browser can identify them on first load and in live updates. Reuse the clipboard handling and status feedback for copying a fence's code.

## Done when

- Backtick and tilde fences in user and assistant messages have the same markup for browser selection in the initial page and appended fragments. Inline code, indented code blocks, and tool output stay outside the set of fence targets.
- Copying a fence returns its rendered code text with indentation, blank lines, literal characters, and any trailing newline intact. This works with syntax highlighting, untagged and unknown-language fences, and fences rendered before a closing delimiter appears.
- A successful copy reports “Code copied.” The message Copy button still copies the original Markdown, and the file path copy action continues to work.
