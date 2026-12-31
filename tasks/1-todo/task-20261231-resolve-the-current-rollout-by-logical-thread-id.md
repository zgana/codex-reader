# Resolve the current rollout by logical thread ID

Use the logical thread identity to select the current rollout when Codex has created a continuation with a separate rollout ID. Use Codex's state index when it identifies the current file and define how selection works when that index is missing or stale. [Rollout compatibility review](../3-done/task-20261231-review-rollout-compatibility.md)

## Done when

- For an interrupted and retried thread, `--thread`, the implicit `CODEX_THREAD_ID` selector, and the picker resolve the same current rollout. When that thread is the most recent, `--latest` opens the same file. The picker shows it once.
- Cover legacy single-file threads and a directory copied without its state index. Report unresolved or ambiguous selections clearly. An explicit `--file` continues to honor the physical file the user chose.
