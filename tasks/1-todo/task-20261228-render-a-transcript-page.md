# Render a transcript page

Use Jinja to render the reading model as a single read-only HTML page. Show user prompts and assistant replies clearly and put tool activity in expandable details.

## Done when

- The fixture renders in conversation order, with tool details that can be opened and closed.
- Rendered entries carry their model IDs so the live reader can target them later.
- Message Markdown renders, raw HTML in Markdown is disabled, and plain text fields are escaped.
