# Document and verify the installed reader

Document how to install, launch, and stop the reader. Verify the workflows with the installed command from outside the checkout.

## Done when

- `uv tool install .` from a clean checkout installs a working command with its templates and browser assets. The installed command renders a fixture and serves live updates.
- From an active Codex composer, the installed command returns control and the browser continues to receive new messages. Opening a second conversation reuses the server and leaves the first tab on its original conversation.
- The installed command supports a foreground launch and Ctrl-C, `--no-open`, stopping the shared server, and relaunching after stop. The HTTP server binds only to loopback.
