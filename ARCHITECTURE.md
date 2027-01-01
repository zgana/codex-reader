# Codex Reader architecture

`codex-reader` is a standalone Python CLI that opens a live, read-only view of a Codex conversation in the browser. It supports reading alongside an active Codex session, opening a conversation by thread ID, and viewing a rollout file directly. The browser is the reading surface for following replies, searching, and copying.

## Stack

- **Python** handles the CLI, transcript discovery, incremental reading, and parsing. Package the CLI, templates, and browser assets together so uv can install the reader from GitHub or a local checkout.
- **FastAPI and Uvicorn** serve the reader on loopback. Use synchronous handlers for the initial polling flow and blocking file reads. FastAPI also supports typed JSON endpoints and server-sent events if another client or a streaming use case calls for them.
- **Jinja and a Markdown renderer** produce the initial HTML page and subsequent message fragments. Treat transcript text as untrusted data. Escape plain text and disable raw HTML in Markdown.
- **Plain JavaScript and CSS** handle polling, incremental page updates, and reading interactions. Ship the browser assets directly in the Python package.

## Transcript discovery and processing

Resolve the source at launch. Use one of `--thread`, `--file`, or `--latest` to select it explicitly. With no selector, use `CODEX_THREAD_ID`. Group rollouts in `${CODEX_HOME:-$HOME/.codex}/sessions` by the thread ID in their headers. Use the filename suffix as a fallback when a legacy file has no thread ID in its header. For a thread with several rollouts, prefer the path recorded by Codex's state database if it is available and has no known successor. Otherwise select the sole rollout with no known successor, or report that the selection is ambiguous. `--latest` ranks threads by the modification time of their current rollout. `--file` selects a physical rollout directly.

Read growing rollouts as append-only JSONL. Track the read position and retain the trailing bytes until a newline arrives. The first read of a directly opened file also accepts a valid final record without a newline, and subsequent reads consume its delimiter if the file grows. Skip malformed complete lines and show their file and line numbers in the history notice. Ignore unfamiliar records and continue reading. Translate recognized records into a reading model of turns, messages, and tool activity. The parser owns knowledge of the rollout format. Rendering uses the reading model and stable entry IDs.

Stream saved `.jsonl.zst` rollouts through Python's Zstandard reader and reuse the parsed transcript on subsequent polls. Discovery prefers a plain rollout when both siblings are present. The state index can identify the available sibling, and `--file` opens the representation named by the user. Ancestry byte cutoffs apply to the decoded JSONL, including when the ancestor is compressed. [Codex rollout compression](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/rollout/src/compression.rs)

When the selected rollout has a `history_base`, replay the ancestor prefixes in order before tailing the selected file. Resolve each ancestor by its physical rollout ID and replay only the records within both its byte and ordinal cutoffs. Show a partial-history notice when a source rollout is missing, ambiguous, or invalid. A cycle also produces a partial-history notice. [Codex rollout lineage](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/thread-store/src/local/rollout_lineage.rs)

Each open transcript owns its read position and parsed state. The page and its update endpoint identify the transcript explicitly. A shared server reuses one reader and URL per logical thread in a Codex home, and one per explicitly opened file. A logical transcript checks the current rollout when the page opens and about every five seconds while a tab is polling. `--latest` follows the thread it selects at launch. A file transcript follows writes to the selected file.

The saved Stream live replies setting defaults to off. When enabled, foreground and background Reader processes use the managed socket under the selected thread's Codex home. Active update polls keep one observer per logical transcript alive across tabs. The observer checks the runtime status with `thread/read` before each automatic resume. It unsubscribes at turn end, when the setting switches off, or when polls stop. An explicit `--app-server-socket` enables a foreground observer for the initial thread for the process lifetime and checks the loaded set before resuming. Both paths resume with `excludeTurns`, leave server requests for the CLI, and use the rollout during reconnects. [Codex App Server](https://learn.chatgpt.com/docs/app-server#unsubscribe-from-a-loaded-thread)

Resolve the conversation name using the thread ID in the rollout header and the launcher's local Codex metadata. Read the SQLite name for paginated threads and use the session index for older histories or unavailable database metadata. The browser heading and tab use the same name, with “Codex transcript” as the default. The open transcript shares title checks across tabs and checks about every five seconds while a tab is polling.

Build the thread list on request from the open transcript's Codex sessions directory. Read the session headers for thread IDs and starting working directories, resolve titles in bulk using the same precedence as the transcript, and show one row per logical thread in the same order as `--latest`. Selecting a row resolves its current rollout through the same transcript registry. Files without a thread ID can still be opened by path. The list and open routes serve the browser independently of how the picker is presented.

## Browser updates and reading behavior

Serve the conversation on first load. Then poll roughly once a second for changes since the last update. Append new entries and patch individual entries that have changed. Keep existing DOM nodes in place wherever possible so updates preserve reading position, expanded tool details, and text selection.

For an observed active turn, poll about every 250 milliseconds. Wait for a reply's start snapshot or final item when the prefix is missing. Update the draft as plain text, then render the completed Markdown in the same article. Join App Server and rollout messages by the exact turn and item IDs. Turns still come from the rollout, so an assistant item waits to display until its turn is available. Switching streaming off leaves any visible draft in place until a matching recorded reply or turn interruption arrives. [App Server item deltas](https://learn.chatgpt.com/docs/app-server#item-deltas)

The initial page and every poll report turn activity independently of transcript entries. A recorded start owns the indicator until a matching completion or abort, and a newer start takes precedence over events from an earlier turn. Use recorded timestamps or newly observed undated progress for the current turn. After two quiet minutes, or when an unfinished saved turn has no usable timestamps, show “Turn status unknown.” The fixed controls announce status changes and suppress the spinner if polling fails.

When a logical thread switches rollouts, replay its current history and send a replacement transcript to tabs on the previous source revision. Identify surviving entries by rollout filename and physical record position, or by turn and item IDs for attached assistant messages. Keep the tab's sort order and restore the visible message or fence at its prior vertical position when it survives. Follow the newest activity if the reader was already there or the reading anchor disappeared.

A newly opened transcript starts at the top. Sort turns, messages, and tool calls in the selected order. Follow new activity at the bottom in oldest-first order and the top in newest-first order. When the reader is elsewhere, preserve their place. Jump to latest goes to the newest activity and resumes following. Keep tool activity available in expandable sections.

Recognized shell calls show commands and their output before a single Raw fold containing the original arguments and response. For `exec` batches, the parser keeps the original output block boundaries and checks that the script prints one block per command in call order. It keeps unrecognized calls together with their raw arguments and output. Live results fill in the existing tool entry.

Direct patch calls and standalone literal `apply_patch` calls within `exec` show unified diffs using only the patch text. File paths and hunk anchors come from the rollout. Pygments highlights code fragments in Jinja, and the result appears above the Raw fold. A live result leaves the diff and Raw fold in place.

Read structured `CommandExecution` and `FileChange` completions when the rollout includes them. They provide the recorded shell output and exit status or the file changes and result. An exact ID match updates the original tool entry. A completion with its own ID appears in its recorded turn, including when it arrives after that turn ends. In paginated history, interpreted `exec` results are available in a Script preview fold alongside the original script and its response. Older rollouts keep the script-based views.

Messages render pipe tables and strikethrough alongside standard Markdown. Pygments highlights fenced code in messages using the language tag. CSS maps the token classes to colors from the current theme and appearance. Untagged fences and unknown languages render as escaped plain text. Copy a message to get its source Markdown, including line breaks and code indentation. Bare HTTP and HTTPS URLs become links, and web links open in a new tab. Local file references show the path on hover and offer a separate copy action. Relative paths use the working directory recorded for the turn or session.

The hamburger button in the upper-right corner opens a settings popup over the page. Appearance (System, Light, or Dark) and theme palette (Default, Catppuccin, Gruvbox, Nord, or Kanagawa) are independent. Foreground and background launches share `settings.sqlite3` in the per-user application state directory. The reader applies supported values before the transcript paints, fills missing values from current defaults, and shows a notice for saved values it skipped. Updates preserve other keys, including ones from newer versions. The reader imports valid browser preferences when the current origin can read them and the setting is absent from the shared store. CSS applies the palette to existing content and live updates, and System follows the browser's color preference.

The Threads button and `t` open a dialog with a flat list in recent activity order. Filter by title or working-directory path. Guardian reviews are identified from the rollout's source metadata and hidden by default, with a checkbox to include them. Rows show title, path, and last activity, with an identifier for untitled threads and repeated titles. Selecting a thread navigates the current tab to its transcript URL. Browser link gestures can open another tab.

Keyboard navigation uses the rendered transcript. `j` and `k` step forward and backward through messages and Markdown fences. In oldest-first order, `j` visits the message and then its fences in authored order. In newest-first order, `j` visits them in reverse and ends on the message. The fences retain their visual order within the message.

An outline marks the current message or fence while any part of it is visible. Click either to move the outline and start keyboard navigation from there. Links, buttons, and text selection keep their usual behavior. A selected fence anchors the viewport when the transcript reorders or updates away from the live edge. When it scrolls out of view, the cursor selects a visible message. Tool-only stretches use the viewport as the reading position, and the cursor leaves keyboard focus in place.

`n` jumps to the opening user message of the next newer turn with user input, and `p` jumps to the next older one. A fence uses its containing message's turn. Turn jumps leave space around the user bubble and align it near the top of the viewport in oldest-first order and near the bottom in newest-first order. `u` and `d` scroll by two-thirds of the viewport and step between messages when already at the page edge in that direction.

`g` and `G` jump to the top and bottom of the transcript in either sort order and select the first or last visible message there. `o` and `O` set the saved transcript order to oldest first and oldest last, respectively. `c` copies the selected fence's code as plain text or the selected message's source Markdown using the same action as its Copy button. `?` opens the same keyboard reference as the Keyboard shortcuts button in Settings.

Use the live reader before settling the design of search.

## Installation and launch

```sh
uv tool install git+https://github.com/zgana/codex-reader.git

# From the Codex composer, with the uv tool bin directory on PATH
!codex-reader
!codex-reader stop

# From a regular shell
codex-reader --thread THREAD_ID
codex-reader --file /path/to/rollout.jsonl
codex-reader --latest
codex-reader --background --latest
```

Bind the server to loopback and print the transcript URL when it is ready. Open the browser once per launch by default and support `--no-open` for manual use and testing. An invocation that uses the implicit `CODEX_THREAD_ID` selector defaults to background mode and returns control once the transcript is ready. Explicit selectors default to foreground mode. Use `--foreground` or `--background` to override the default. Ctrl-C stops a foreground server.

The first background launch starts a detached server for the local user. Later launches use a Unix socket in a private per-user application directory to open a rollout on the same server. On macOS the socket lives at `~/Library/Application Support/codex-reader/control.sock`. Startup is serialized so concurrent launches share one server. The CLI uses the same socket for `codex-reader stop`, which shuts down the shared server and ends live updates in all its tabs. Closing a tab leaves the server running.

## First-release verification

- Install from the public GitHub URL in the README without a local checkout and render a fixture using only the installed tool's environment. Verify that the documented update command also uses the Git source.
- Use two rollout fixtures and confirm that writes to the other rollout leave the selected reader on its original thread. Verify clear errors for a missing ID, a missing file, and duplicate matches.
- Write an incomplete line and then complete it. Include an unfamiliar record and confirm that later messages still appear.
- In a real browser, verify that the reader follows at the bottom and preserves its position when scrolled up. Exercise any controls that ship while an update arrives.
- Launch from an active Codex composer, confirm it returns control, and keep chatting while the browser updates. Open another rollout in background mode and check that both tabs follow their own conversation on the same server. Verify a foreground launch, `--no-open`, shutdown, relaunch, and loopback-only serving.

## Decisions to revisit

- Revisit the thread picker's placement and directory organization after using it across projects.
- Revisit polling if updates feel slow in use. Server-sent events can deliver changes sooner after a rollout write or App Server event. Evaluate App Server history separately if Reader needs to support another Codex storage backend.

## Prior art

- A prototype run from the Codex composer verified that `CODEX_THREAD_ID` matched the active session's rollout filename on Codex CLI 0.179.0. It rendered a 203-event rollout and opened the HTML snapshot in the default browser. The snapshot rendered successfully despite an unfamiliar record. [Codex user-shell implementation](https://github.com/openai/codex/blob/rust-v0.179.0/codex-rs/core/src/tasks/user_shell.rs#L159-L162)
- Use the snapshot viewer as the main design reference for readable turns, navigation, search, and collapsible tool output. Evaluate its parser against rollout fixtures before deciding what to reuse. [codex-transcript-viewer](https://github.com/masonc15/codex-transcript-viewer)
- The live viewer is a reference for tailing updates and inspecting individual events. [codex-jsonl-viewer](https://github.com/willerhehehe/codex-jsonl-viewer)
