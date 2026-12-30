# Add a collapsible reader settings pane

Move the existing Appearance and Theme pickers from the header into a settings popup that starts closed. Open it from a hamburger button in the upper-right corner.

## Done when

- The settings toggle works by mouse and keyboard and exposes whether the pane is open. The controls are reachable when the pane is open, and keyboard users can return to the toggle when it closes.
- The popup floats above the page at wide and narrow widths. Opening and closing it preserves the transcript's position, width, and scroll offset.
- Previously saved Appearance and Theme selections are restored on reload. Both controls still work independently and apply to live entries.
