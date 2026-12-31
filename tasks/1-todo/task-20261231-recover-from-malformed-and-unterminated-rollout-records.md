# Recover from malformed and unterminated rollout records

Keep the transcript readable when a complete line is malformed. Accept a valid final record in saved history when the file ends without a newline, and retain partial bytes while following a growing file. [Rollout compatibility review](../3-done/task-20261231-review-rollout-compatibility.md)

## Done when

- A complete malformed line yields a diagnostic with its location. Later valid records appear once, including after polling again.
- A valid final record without a newline appears when opening saved history through Reader. On a growing input, a record split across appends, including inside a UTF-8 character, appears once after its newline arrives.
