# Reduce noise from exec wrappers

Give recorded shell commands and file changes prominence in tool-heavy runs. Keep `exec` orchestration scripts and their output available through a secondary disclosure when structured activity is present. Keep a useful summary for an `exec` call whose output or script is the only account of its work.

## Done when

- A paginated rollout with `exec` wrappers and separate command or patch completions shows the operations as the primary activity. A reader can still find each wrapper's recorded script and output.
- Older script-only rollouts keep the existing interpreted commands and patches where supported. An opaque or mixed script has a compact label and accessible output, including output produced by the wrapper itself.
- Explicit recorded identity governs any association between wrappers and operations. Distinct IDs and late completions stay traceable to their original entries and turns.
