# Highlight fenced code in messages

Use the existing Pygments dependency to turn language-tagged Markdown fences into HTML with token classes. Resolve the language from the fence tag so common aliases such as `py` and `js` work. Use escaped plain code for fences with no tag or an unknown tag.

## Done when

- Python, JavaScript, SQL, and HTML examples produce tokens in both user and assistant messages, on first load and in live updates.
- Code text preserves indentation, blank lines, and literal characters such as `<` and `&`. HTML examples display as source text.
- Untagged and unknown-language fences display as plain code. Inline code spans still display literally, and the message copy action returns the original Markdown.
