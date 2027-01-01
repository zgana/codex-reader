# Show context compaction events in the transcript

Show a compact “Context compacted” entry in the transcript when the rollout
records a context compaction. This gives readers a way to see where Codex
compacted the conversation as they read across turns.

Done when recorded compactions appear once at their recorded position in both
sort orders, whether the reader opens saved history or is already following the
thread when compaction occurs. Verify with a rollout captured during `/compact`
and cover automatic compaction where it is recorded.
