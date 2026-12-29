# Handle web links and file references

Open web links in a new tab so the transcript stays in place. Show local file references with their original labels and a copy-path action so readers can open them in their editor. Defer a built-in file viewer. Copying a path only needs the text recorded in the transcript.

## Done when

- HTTP and HTTPS links open in a new tab with `noopener`. Links to existing targets in the transcript stay in the same tab.
- Local references, including absolute paths, repository-relative paths, and `file:` URLs, display as readable references with a keyboard-accessible copy action. Copied paths preserve spaces and any line suffix supplied in the transcript.
- Unsupported destinations remain readable text. The same behavior works in the initial transcript and in newly arrived messages.
