# Codex Reader architecture

`codex-reader` is a standalone Python CLI that opens a live, read-only view of a Codex conversation in the browser. It supports reading alongside an active Codex session, opening a conversation by thread ID, and viewing a rollout file directly. The browser is the reading surface for following replies, searching, and copying.

## Stack

- **Python** handles the CLI, transcript discovery, incremental reading, and parsing. Distribute the CLI, templates, and browser assets together so a checkout is installable with `uv tool install .`.
- **FastAPI and Uvicorn** serve the reader on loopback. Use synchronous handlers for the initial polling flow and blocking file reads. FastAPI also supports typed JSON endpoints and server-sent events if another client or a streaming use case calls for them.
- **Jinja and a Markdown renderer** produce the initial HTML page and subsequent message fragments. Treat transcript text as untrusted data. Escape plain text and disable raw HTML in Markdown.
- **Plain JavaScript and CSS** handle polling, incremental page updates, and reading interactions. Ship the browser assets directly in the Python package.

## Transcript discovery and processing

Resolve the source at launch. Use one of `--thread`, `--file`, or `--latest` to select it explicitly. With no selector, use `CODEX_THREAD_ID`. For a thread ID, search `${CODEX_HOME:-$HOME/.codex}/sessions` for `rollout-*-<thread-id>.jsonl` and require exactly one match. `--latest` chooses the rollout with the newest modification time in the same directory tree. Report missing selectors, missing files, and ambiguous matches clearly.

Read the selected rollout as append-only JSONL. Track the read position and retain an incomplete trailing line until it is finished. An unfamiliar record should leave the current view readable and allow subsequent records to arrive. Translate recognized records into a reading model of turns, messages, and tool activity. The parser owns knowledge of the rollout format. Rendering uses the reading model and stable entry IDs.

Each open transcript owns its read position and parsed state. The page and its update endpoint identify the transcript explicitly, and a tab follows that transcript for its lifetime. The first release can open one transcript per invocation. The same design leaves room for a session picker, a shared server with several open transcripts, and tabs following different threads independently.

## Browser updates and reading behavior

Serve the conversation on first load. Then poll roughly once a second for changes since the last update. Append new entries and patch individual entries that have changed. Keep existing DOM nodes in place wherever possible so updates preserve reading position, expanded tool details, and text selection.

Follow new messages when the reader is already at the bottom. When the reader scrolls up, preserve their place and offer a way to jump to the latest message. Keep user prompts and assistant replies easy to scan in long conversations and narrow windows. Make tool activity available in expandable sections.

Use the live reader before settling the design of search, the theme picker, message copy, and Vim-style navigation. In particular, try `j` and `k` at both message and turn granularity and decide what the copy button should include. Keep shortcuts out of the way while the reader is typing or using a picker.

## Installation and launch

```sh
uv tool install .

# From the Codex composer, with the uv tool bin directory on PATH
!codex-reader

# From a regular shell
codex-reader --thread THREAD_ID
codex-reader --file /path/to/rollout.jsonl
codex-reader --latest
```

Bind the server to loopback and print the reader URL when it is ready. Open the browser once by default and support `--no-open` for manual use and testing. The composer invocation should return control after the server is ready. Support a foreground workflow for ordinary shells and provide a documented way to stop the reader. These workflows share transcript discovery, serving, and rendering.

## First-release verification

- Install from a clean checkout with `uv tool install .` and render a fixture using only the installed tool's environment.
- Use two rollout fixtures and confirm that writes to the other rollout leave the selected reader on its original thread. Verify clear errors for a missing ID, a missing file, and duplicate matches.
- Write an incomplete line and then complete it. Include an unfamiliar record and confirm that later messages still appear.
- In a real browser, verify that the reader follows at the bottom and preserves its position when scrolled up. Exercise any controls that ship while an update arrives.
- Launch from an active Codex composer, confirm it returns control, and keep chatting while the browser updates. Verify a regular-shell launch, `--no-open`, relaunch, shutdown, and loopback-only serving.

## Decisions to revisit

- Decide whether repeated invocations should reopen an existing reader. Add session browsing when there is a clear workflow for choosing and switching between conversations.
- Revisit polling if updates feel slow in use. Server-sent events can deliver changes sooner after a rollout write. If we need token-level deltas or support for another Codex storage backend, evaluate App Server as a transcript source. These decisions affect different layers and can be made independently. [Codex App Server item deltas](https://learn.chatgpt.com/docs/app-server#item-deltas)

## Prior art

- A prototype run from the Codex composer verified that `CODEX_THREAD_ID` matched the active session's rollout filename on Codex CLI 0.179.0. It rendered a 203-event rollout and opened the HTML snapshot in the default browser. The snapshot rendered successfully despite an unfamiliar record. [Codex user-shell implementation](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/core/src/tasks/user_shell.rs#L159-L162)
- Use the snapshot viewer as the main design reference for readable turns, navigation, search, and collapsible tool output. Evaluate its parser against rollout fixtures before deciding what to reuse. [codex-transcript-viewer](https://github.com/masonc15/codex-transcript-viewer)
- The live viewer is a reference for tailing updates and inspecting individual events. [codex-jsonl-viewer](https://github.com/willerhehehe/codex-jsonl-viewer)
