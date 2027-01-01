# Improve tool call displays and navigation

Make tool-heavy turns easy to scan while Codex works and compact once the reply arrives. Show what ran or changed, keep the details available on demand, and let readers navigate and fold tool activity with the same reading cursor they use for messages and code fences. Readers can also set the detail level for all tool activity in one keystroke.

## Tasks

1. [Fold tool activity when a turn ends](task-20270101-fold-tool-activity-when-a-turn-ends.md)
2. [Fold tool activity when a final reply starts](task-20270101-fold-tool-activity-when-a-final-reply-starts.md)
3. [Summarize shell activity](task-20270101-summarize-shell-activity.md)
4. [Show short patch previews](task-20270101-show-short-patch-previews.md)
5. [Reduce noise from exec wrappers](task-20270101-reduce-noise-from-exec-wrappers.md)
6. [Navigate and fold tool activity with the keyboard](task-20270101-navigate-and-fold-tool-activity-with-the-keyboard.md)
7. [Set the folding depth for all tool activity](task-20270101-set-the-folding-depth-for-all-tool-activity.md)

The Codex TUI is a reference for action labels, short diffs, and the handoff from tools to the reply. [Command summaries](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/tui/src/exec_cell/render.rs#L285) · [Patch previews](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/tui/src/history_cell/patches.rs#L43) · [Turn folding](https://github.com/openai/codex/blob/rust-v0.180.0/codex-rs/tui/src/transcript_view/turn_details.rs#L265)
