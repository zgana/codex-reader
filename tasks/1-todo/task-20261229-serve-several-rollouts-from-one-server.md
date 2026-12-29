# Serve several rollouts from one server

Give the FastAPI server a way to open a resolved rollout path and return its transcript URL. Keep one reader and lock per path. Each transcript URL serves the initial page and identifies the transcript used for update requests.

## Done when

- Opening the same file through equivalent paths returns the same transcript URL for the lifetime of the server.
- Two rollout files can be open on one server. Writing to either updates only its transcript. Two tabs on the same transcript can poll with independent cursors.
- A rollout that fails to open reports the error and leaves existing transcripts usable.
- A foreground launch still opens directly to its selected transcript.
