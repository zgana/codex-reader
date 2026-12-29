# Document and verify the installed reader

Make the GitHub README the setup guide for users and Codex agents. Include prerequisites, the Git-backed install and update commands, getting the executable on PATH, and how to launch and stop the reader from Codex and a terminal.

## Done when

- From outside a checkout, `uv tool install git+https://github.com/zgana/codex-reader.git` installs a working command with its templates and browser assets. The installed command renders a fixture and serves live updates.
- The README's update command refreshes the tool from the same GitHub repository. A user or Codex agent starting at the repository landing page can follow the README through install, launch, and shutdown.
- From an active Codex composer, the installed command returns control and the browser continues to receive new messages. Opening a second conversation reuses the server and leaves the first tab on its original conversation.
- The installed command supports a foreground launch and Ctrl-C, `--no-open`, stopping the shared server, and relaunching after stop. The HTTP server binds only to loopback.
