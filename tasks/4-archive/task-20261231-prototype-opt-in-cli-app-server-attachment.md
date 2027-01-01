# Prototype opt-in attachment to a shared CLI App Server

Connect Reader explicitly to the App Server that owns an already loaded CLI thread. Check the loaded thread before resuming it, send no configuration overrides, and release the subscription on close. Keep the original CLI responsible for input and approvals. [App Server evaluation](task-20261231-evaluate-app-server-integration.md)

## Done when

- Reader receives assistant deltas and the authoritative final item from a turn started in the CLI. Test joining mid-turn and reconnecting, and record what the source can recover. Verify that input and an approval can still be handled in the CLI while Reader is attached.
- Verify the explicit Unix socket and check a managed daemon setup when available. An unavailable endpoint, an unloaded thread, or a disconnect leaves the file-backed transcript usable. Document any limitations, including the race between checking that a thread is loaded and resuming it.

## Verification

- Codex CLI 0.180.0 passed with an explicit Unix socket and with a managed daemon in separate temporary Codex homes. A CLI turn used a loopback model fixture. On mid-turn join and again after a forced disconnect, the server sent an `item/started` snapshot containing the text generated so far. New deltas and the full `item/completed` used the same item ID. The browser showed the finished message from the rollout. Treat the snapshot as available when the server sends it and use the completed item as authoritative.
- A separate interactive CLI run submitted a prompt and accepted approval for a fixture command that printed a string. The command exited successfully and Reader received the final assistant item while attached. Protocol tests verify that Reader sends no reply to approval requests and asks to unsubscribe on close.
- Automated checks cover a missing endpoint, an unloaded thread, and a dropped connection while the rollout page stays usable. The foreground launch, retry behavior, and loaded-check race are described in the [README](../../README.md#stream-assistant-replies-from-a-shared-app-server).
