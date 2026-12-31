# Simplify browser entry updates

Separate new entry insertion, updates to existing tool entries, and viewport preservation. Share the sort-direction insertion logic so streamed messages can gain their own update path. [Code cleanliness review](../3-done/task-20261231-assess-code-cleanliness.md)

## Done when

- Initial and live rendering agree on turn, message, and tool-run order in both sort orders. A late tool result updates its original entry and preserves open disclosures and an unchanged diff.
- In a browser, appends follow the live edge in both sort orders. While reading earlier content, the selected message or fence and its viewport offset, native text selection in unchanged content, and open tool folds survive updates.
