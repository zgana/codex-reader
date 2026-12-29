# Render patch calls as diffs

Show recognized `apply_patch` calls as diffs from the recorded patch text. Make it easy to see which files and lines the patch proposes to change. Keep the recorded result visible alongside the patch so readers can tell whether it applied.

## Done when

- A recorded multi-file patch shows file names and hunks with readable additions, deletions, and context. Check the add, update, delete, and move forms found in real rollouts.
- A rejected patch still shows its proposed changes and the recorded failure. Unrecognized or incomplete patch text remains readable in the original call view.
