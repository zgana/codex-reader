# Resolve a rollout from a thread ID

Add `--thread THREAD_ID` to the CLI. Use `CODEX_THREAD_ID` when neither `--thread` nor `--file` is supplied. Look for `rollout-*-<thread-id>.jsonl` under `${CODEX_HOME:-$HOME/.codex}/sessions` and serve the matching file through the existing snapshot viewer.

## Done when

- An explicit thread ID and the environment fallback each open the matching rollout. `--file` still opens the requested path, including when `CODEX_THREAD_ID` is set.
- A missing selector, conflicting selectors, a missing file, and zero or multiple matches for a thread ID each produce a clear CLI error before startup.
