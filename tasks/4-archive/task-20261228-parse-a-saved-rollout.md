# Parse a saved rollout

Read a saved Codex JSONL rollout into a model of turns, messages, and tool activity. Use a small representative fixture and keep rollout-specific record handling in the parser.

## Done when

- The fixture yields user prompts, assistant replies, and related tool activity in conversation order.
- Parsing the same fixture twice gives the same entry IDs.
- An unfamiliar record leaves the surrounding known entries readable and in order.
