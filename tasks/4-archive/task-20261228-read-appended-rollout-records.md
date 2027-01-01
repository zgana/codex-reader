# Read appended rollout records

Keep the read position and parsed state for each open rollout. Read only appended bytes after the initial load, retain incomplete trailing lines until their newline arrives, and use the same record handling for saved and live reads.

## Done when

- An incomplete appended line appears once after completion. An unfamiliar record leaves existing entries readable and later records still appear.
- A tool result appended in a later read updates the original call and retains its entry ID.
