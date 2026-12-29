# Launch and stop the reader from the CLI

Use the existing rollout selectors for both modes. Default to background when the launch uses the implicit `CODEX_THREAD_ID` selector, and default to foreground for explicit selectors. Allow `--background` and `--foreground` overrides. Add `codex-reader stop` to stop the shared server.

## Done when

- `!codex-reader` opens the current conversation and returns control to the composer after the transcript is ready.
- The command prints the ready URL and opens it in the default browser once per launch. `--no-open` prints the URL without opening the browser.
- All existing selectors work in both modes, with clear errors for invalid selections and rollout failures. Ctrl-C stops a foreground launch.
- `codex-reader stop` works from a separate shell without a thread selector or a PID. Shutting down the shared server ends live updates in all its tabs.
