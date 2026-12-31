# Prototype opt-in attachment to a shared CLI App Server

Connect Reader explicitly to the App Server that owns an already loaded CLI thread. Check the loaded thread before resuming it, send no configuration overrides, and release the subscription on close. Keep the original CLI responsible for input and approvals. [App Server evaluation](../3-done/task-20261231-evaluate-app-server-integration.md)

## Done when

- Reader receives assistant deltas and the authoritative final item from a turn started in the CLI. Test joining mid-turn and reconnecting, and record what the source can recover. Verify that input and an approval can still be handled in the CLI while Reader is attached.
- Verify the explicit Unix socket and check a managed daemon setup when available. An unavailable endpoint, an unloaded thread, or a disconnect leaves the file-backed transcript usable. Document any limitations, including the race between checking that a thread is loaded and resuming it.
