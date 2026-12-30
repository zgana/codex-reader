# Persist reader settings

Decide how long reader preferences should last, then give Appearance, Theme, turn order, and width a shared way to save and restore their values. Appearance and Theme already use browser storage, which is scoped to the current browser origin. The reader asks for a free loopback port at startup, so a relaunch can use a different origin and miss those values.

Start with browser storage if preferences only need to last across reloads and transcript opens on the same origin. Consider a local settings file managed by the reader backend if preferences should carry across server restarts or separate foreground launches.

## Done when

- Agree on which launches share preferences and verify that the chosen storage matches that lifetime.
- Appearance and Theme restore before the transcript paints. Use previously saved browser values where available when adopting the chosen storage.
- Turn order and width can use the same persistence as their controls are added. If settings are missing, invalid, or unavailable, the reader uses defaults and the controls still work for the current page.
