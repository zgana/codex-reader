# Add a collapsible reader settings pane

Move the existing Appearance and Theme pickers from the header into a right-side settings pane. Start with the pane collapsed. Use an overlay at narrow widths so the transcript has room to wrap.

## Done when

- The settings toggle works by mouse and keyboard and exposes whether the pane is open. The controls are reachable when the pane is open, and keyboard users can return to the toggle when it closes.
- Opening and closing the pane keeps the reader at the same part of the transcript. The pane is usable alongside the transcript in a wide window and over it in a narrow window.
- Previously saved Appearance and Theme selections are restored on reload. Both controls still work independently and apply to live entries.
