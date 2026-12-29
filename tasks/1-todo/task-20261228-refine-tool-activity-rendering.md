# Refine tool activity rendering

Make tool-heavy turns easier to scan. Give individual calls useful collapsed labels and try a single optional fold for consecutive calls within a turn. Compare the grouped view with individual rows on a real rollout before choosing whether to keep the group.

## Rollout evidence

- In the fixture and sampled sessions, tool call records carry a name and `arguments` or `input`. The result shares the call's `call_id`. The sampled call records have no general-purpose summary field.
- In the live rollout, `event_msg` records with `payload.type` of `item_completed` can carry a `CommandExecution` item. It has a `command` and a `parsed_cmd` list with actions such as `read`, `search`, and `list_files`. Use those structured actions when summarizing command events. For other calls, use an explicit label from the call data when available, with the tool name as a fallback.
- One `exec` call can run several commands. The sampled command events have their own IDs and no explicit link to the enclosing call. Keep that `exec` call and its result together as one call in any count or fold based on call records. Any nested command display needs a reliable recorded association.

## Done when

- In a real transcript with repeated calls to the same tool, the collapsed summaries help readers find the call they want.
- One toggle opens or closes an individual call's full arguments and result, including long results. A result arriving later leaves an open call open.
- Compare grouping on a turn with repeated calls, a turn with messages interspersed, and a call that runs multiple commands. Keep a group fold only if it makes those turns easier to skim. Group labels count recorded calls, and messages stay in conversation order.
