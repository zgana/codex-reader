# Render streamed assistant replies in place

Show assistant text from the opt-in CLI connection as it arrives. Grow one draft bubble per source item and finish it with the authoritative Markdown in the same bubble. [Live turn feedback review](../3-done/task-20261231-evaluate-live-turn-feedback.md) · [App Server evaluation](../3-done/task-20261231-evaluate-app-server-integration.md)

## Done when

- Partial text renders safely as text. The final item produces one message even when the same reply later appears in JSONL. After a late join or reconnect with a missing prefix, show turn activity while waiting for a complete snapshot or final item. If the turn aborts before a final item, mark the visible draft interrupted.
- In both sort orders, a growing reply and its final Markdown follow the live edge when the reader is there. While reading earlier content, preserve the reading anchor, selection in unchanged content, and open tool folds.
