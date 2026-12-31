# Read compressed rollout history

Support saved `.jsonl.zst` rollouts as direct inputs and as files discovered for a logical thread. Read compressed ancestors using the same lineage rules as uncompressed files. [Rollout compatibility review](../3-done/task-20261231-review-rollout-compatibility.md)

## Done when

- A compressed-only saved rollout appears in discovery and opens from the CLI or picker. Opening it directly with `--file` produces the same transcript as the uncompressed fixture.
- A continuation with a compressed base honors the ancestry cutoff. Discovery presents a single choice when both representations of the same rollout are present, and Reader reports unreadable compressed data clearly.
