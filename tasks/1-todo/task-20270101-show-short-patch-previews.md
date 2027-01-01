# Show short patch previews

Show file names, change counts where available, and a short excerpt of changed lines while following patch activity. Use the recorded diff and existing highlighting so expansion leads directly to the full available change.

## Done when

- A patch preview shows up to three changed lines across the call. A multi-file patch indicates the scope of the edit and when more files or lines are available.
- Direct patch calls, recognized literal patches inside `exec`, and structured file changes show the same compact information when their records support it. A patch with incomplete diff data still shows the recorded file and status information available.
- Patch failures remain visible in compact summaries. Expansion makes the full recorded diff, output, and Raw disclosure reachable.
