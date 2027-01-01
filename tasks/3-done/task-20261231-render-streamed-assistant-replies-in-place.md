# Render streamed assistant replies in place

Show assistant text from the opt-in CLI connection as it arrives. Grow one draft bubble per source item and finish it with the authoritative Markdown in the same bubble. [Live turn feedback review](task-20261231-evaluate-live-turn-feedback.md) · [App Server evaluation](task-20261231-evaluate-app-server-integration.md)

## Done when

- Partial text renders safely as text. The final item produces one message even when the same reply later appears in JSONL. After a late join or reconnect with a missing prefix, show turn activity while waiting for a complete snapshot or final item. If the turn aborts before a final item, mark the visible draft interrupted.
- In both sort orders, a growing reply and its final Markdown follow the live edge when the reader is there. While reading earlier content, preserve the reading anchor, selection in unchanged content, and open tool folds.

## Verification

- Codex CLI 0.180.0 and a loopback model fixture produced intermediate draft responses through Reader's HTTP endpoint, then final Markdown under the same entry ID. The later rollout contained the message once. The same run confirmed that a forced reconnect received a fresh prefix snapshot before subsequent deltas.
- Automated tests cover untrusted draft text, a missing prefix, snapshot recovery, socket and rollout aborts, and reconciliation in either source arrival order. A DOM test exercised both sort orders, entry and text node identity, live-edge following, reading position, and tool disclosures.
- The maintainer tried live reply streaming in the browser and reported that it looked good.
