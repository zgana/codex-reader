# Persist reader settings

Save preferences in the reader's per-user application state so they survive a server restart and are shared by foreground and background launches. Restore recognized values, use current defaults for missing or invalid values, and show a notice in Settings for saved values the reader skips.

## Done when

- Appearance and Theme restore before the transcript paints after a server restart on a different port. Import valid browser values from the current origin when the settings are absent from the local store.
- A change to one preference preserves other saved values, including unrecognized keys. Future preferences can use the same store when their controls are added.
- The settings pane shows which saved preferences were skipped, or reports a read or write failure. The controls work for the current page if the store is unavailable.
