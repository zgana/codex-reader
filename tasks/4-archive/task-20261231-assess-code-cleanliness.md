# Assess code cleanliness

Look for repetition and nesting that make Codex Reader harder to change. Start with rollout event dispatch, late tool-result matching, and browser updates that mix tool patching with transcript order and reading position.

## Done when

- Record the smallest refactors worth doing, with code references and the behavior each would make easier to change.
- Identify the regression checks needed to preserve selection, scroll position, and expanded tool details during live updates in both sort orders.

## Findings and recommended scope

- **Rollout dispatch.** Make `_apply_record` a short dispatcher for session metadata, turn context, lifecycle events, and response items. Move model-visible tool output into a dedicated handler. This gives start, complete, and abort handling a clear place to report turn activity and keeps result matching out of record dispatch. Keep both saved and growing rollouts on the shared parser. [Rollout parser](../../src/codex_browser/rollout.py#L142)
- **Tool-result matching.** Keep the two lookups explicit in the tool handlers. The pending-call lookup pairs raw output with a call ID and consumes the match. The operation lookup uses an exact ID and tool name to reconcile structured completions in either arrival order. Put the precedence rule next to the handlers so it is easy to see that structured output controls the formatted view and model-visible output stays available in Raw. Keep the original turn and entry ID when updating an existing call. [Tool matching](../../src/codex_browser/rollout.py#L205) · [Structured completion tests](../../tests/test_structured_completions.py#L118)
- **Browser updates.** Give insertion, patching an existing entry, and preserving the viewport clear boundaries. In `applyEntry`, resolve the sort direction once per insertion and reuse the same edge insertion for turns, runs, and messages. A newest-first tool call still goes after its run summary. In `updateToolParts`, isolate command fold matching and make each branch identify the node it kept or inserted. The patcher relies on uniquely named sibling sections and should preserve existing disclosures, summaries, and unchanged diffs. Make the tool-only patch path explicit before introducing assistant message updates. [DOM updates](../../src/codex_browser/static/transcript.js#L289) · [Tool markup](../../src/codex_browser/templates/entry.html#L54)
- **Scope.** The reading model already sits between file parsing and HTML, initial and live entries share a template, and the server coalesces each poll by entry ID while keeping the first change's position. The targeted refactors above are enough for a follow-up. Do the parser cleanup alongside turn feedback and do the browser cleanup before adding in-place assistant text updates. [Reading model](../../src/codex_browser/transcript.py) · [Shared entry rendering](../../src/codex_browser/render.py#L127) · [Polling response](../../src/codex_browser/server.py#L207)

## Regression checks for implementation

- Replay a legacy prompt-led turn and a marked turn, including completion and abort, and check grouping and working-directory fallback. Exercise raw output before and after structured completion, duplicate completions, and a completion targeting an earlier turn. Compare saved parsing with incremental reads and check stable turn and entry IDs. [Rollout tests](../../tests/test_rollout.py) · [Structured completion tests](../../tests/test_structured_completions.py)
- In a real browser, repeat with oldest first and newest first. Append messages and tool calls both at the live edge and while reading earlier content. At the edge, follow the new activity. Away from it, keep the outlined message or fence at its viewport position and preserve native text selection elsewhere. Check that a new tool run starts after a message, consecutive calls share a run in the right order, and the third call reveals its summary without closing it.
- Expand a tool run and its call, Raw, Script preview, and command folds where present. Deliver a late result to an earlier turn and check that the same entry updates, folds stay open, and the unchanged diff node survives. Compare order and grouping with a reload, allowing for the initial page's historical fold defaults. Also check a title-only poll at the top and retry after a failed poll.

## Verification

All 43 unit tests, Ruff lint and format checks, and syntax checks for both browser scripts passed. An in-process check of the page and polling endpoint confirmed that a call and its result arrive once in the call's original position, and that polling again at the returned cursor yields no entries. The existing code-fence verification covered Chrome follow and anchor behavior in both sort orders. A fresh browser run was blocked by the sandbox denying loopback binding and headless Chrome exiting during startup. [Prior browser verification](task-20261230-verify-and-document-code-fence-navigation.md)
