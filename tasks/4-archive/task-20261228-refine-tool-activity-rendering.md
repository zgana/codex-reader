# Refine tool activity rendering

Make tool-heavy turns easier to scan. Give each call a useful collapsed label and offer one fold for runs of three or more consecutive calls within a turn. Keep shorter runs as individual rows. A visible message or a new turn starts a new run.

## Rollout evidence

- In the fixture and sampled sessions, tool call records carry a name and `arguments` or `input`. The result shares the call's `call_id`. The sampled call records have no general-purpose summary field.
- In the live rollout, `item_completed` events can carry a `CommandExecution` item with a `command` and a `parsed_cmd` list, including actions such as `read`, `search`, and `list_files`. One `exec` call can run several commands, and the sampled command events have their own IDs without an explicit link to that call. Defer folding those events under `exec` until the rollout provides a reliable association.
- Across 12 saved repository rollouts, folding runs of three or more removed 168 rows. Including pairs removed 10 more rows and added 10 more disclosure controls. A Chrome comparison using a real turn's run sizes of five and eight confirmed that two folds preserved message order, reduced height at both tested widths, and kept a child call open when its parent fold was closed and reopened.

## Behavior

- Label each call with its tool name and an explicit description from the call data where available. Otherwise try a short, escaped preview of its recorded arguments or input. Fall back to the name for an empty input. Each row expands to the full call and its result.
- Label each group by its count of recorded calls. On initial load, start groups collapsed except for a group at the end of the transcript. When live updates create a group, start it open. Preserve the reader's choice as the group grows or a later message arrives.
- Keep each call's identity stable. A late result fills the original call in place. Adding the third call makes the group control available while preserving existing open call details and the reader's position.

## Done when

- In a real transcript with repeated calls to the same tool, the collapsed summaries help readers find the call they want.
- One toggle opens or closes an individual call's full arguments and result, including long results. A result arriving later leaves an open call open.
- In the browser, check a pair of calls, a live run that grows from two calls to three, a turn with messages between groups, and an `exec` that runs multiple commands. Check that the count reflects recorded calls, messages stay in order, and results still reach an individual call when its group is closed.
