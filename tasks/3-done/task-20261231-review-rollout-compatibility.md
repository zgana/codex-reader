# Review rollout compatibility

Assess which saved and growing rollouts Reader can discover and display today. Use representative legacy and paginated logs to check discovery, initial display, and appended updates.

## Done when

- Record the behavior for compressed history, reverted threads with a separate rollout ID, malformed complete records, and valid saved records without a final newline.
- Identify which gaps to address in the file reader and which could be handled through a Codex API for thread discovery and history.

## Findings

- Codex 0.180.0 wrote two paginated rollout files for the same logical thread after an interrupted turn. The turn was started on hotel Wi-Fi before signing in through the captive portal, manually interrupted, then retried over a mobile hotspot. The continuation uses the `<thread-id>_<rollout-id>` filename and declares a `history_base`. Its byte and ordinal cutoff points to the start of the interrupted turn in the original rollout. Replaying the bounded prefix followed by the continuation recovered the four prompts present at the time of the check, with the retried prompt appearing once. [Codex rollout lineage](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/thread-store/src/local/rollout_lineage.rs)
- `--latest` selected the continuation, which Reader displayed from its first local prompt. `--thread` selected the original file because it looks for a filename ending in the logical thread ID. Codex's state database pointed to the continuation. The history projection checkpoint matched the original file's end, with two completed turns and the interrupted turn. A separate App Server with copies of the two JSONL files and a fresh SQLite projection found the thread by ID and returned an empty `thread/turns/list` page. History from the server that owns the session remains to be checked. [Reader discovery](../../src/codex_browser/discovery.py) · [App Server history API](https://learn.chatgpt.com/docs/app-server#list-thread-turns)
- A legacy fixture rendered through the app and accepted an appended record once its newline arrived. A complete malformed line blocked later records even after repeated reads. A valid final record without a newline appeared in the saved parser but was absent from the app page. Both selectors skipped a compressed-only `.jsonl.zst` file, and direct file input yielded no messages for it. All 43 existing tests passed. [Reader tailing and parsing](../../src/codex_browser/rollout.py) · [Codex compressed rollouts](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/rollout/src/compression.rs)

## Recommended follow-up

- Prioritize resolving the current rollout by logical thread ID and reading its bounded ancestry. Use a small synthetic two-file fixture with an interrupted tail and a retried prompt. Verify that `--latest`, `--thread`, the implicit selector, and the picker reach the same complete history. Define what happens when a base is missing or when a thread switches rollout files while the reader is already open.
- Handle compression, malformed-line recovery, and unterminated saved records in the direct file reader. Use App Server history and discovery as a possible alternative for indexed local threads and compare it against the same continuation case before depending on it.
