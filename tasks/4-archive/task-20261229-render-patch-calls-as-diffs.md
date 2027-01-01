# Render patch calls as diffs

Show recognized `apply_patch` calls as unified diffs from the recorded patch text. Use Jinja for the layout and Pygments for syntax highlighting. Keep the recorded result visible alongside the patch so readers can tell whether it applied.

## Done when

- A recorded multi-file patch shows file names and hunks with readable additions, deletions, and context. Check add, update, delete, and move operations, and keep long lines scrollable inside the diff.
- Syntax highlighting and row shading are legible with the reader's light and dark appearances.
- A rejected patch still shows its proposed changes and the recorded failure. The Raw fold keeps the original arguments and response. Unrecognized or incomplete patch text remains readable in the original call view.
