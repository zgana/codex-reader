# Fold tool activity when a final reply starts

Fold a turn's default tool previews as soon as its visible reply is identified as the final answer. Carry the recorded message phase through rollout and App Server updates where it is available. Use the existing turn-end fold as the fallback when a reply's phase is unavailable.

## Done when

- A visible reply with a confirmed final-answer phase folds the preceding tool activity for its own turn. With streaming, this can happen while the reply grows if the phase is available then. Without streaming, the recorded final answer can trigger the fold when it appears.
- Commentary, empty starts, and deltas with unknown phase leave previews alone. If the phase becomes known later, apply the fold at that point or when the matching turn ends, whichever comes first.
- Verify with streaming enabled and disabled, including a turn with commentary between tool runs. Reply updates and turn completion preserve manually opened details and the reading position.
