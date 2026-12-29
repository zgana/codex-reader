# Manage the shared background server

Start a detached server on the first background launch and reuse it on later launches. Use a Unix socket in a private per-user application directory for open and stop requests, with the browser served separately over loopback HTTP. On macOS, use `~/Library/Application Support/codex-reader/control.sock`.

## Done when

- Two simultaneous first launches use one server. The server keeps running after the launching commands exit.
- An open request returns a usable transcript URL after the server is ready. Startup failures are reported to the caller.
- A stop request shuts down the shared server. Stopping when it is already down does not start a server.
- A later launch can start a fresh server after normal shutdown or after an unexpected exit leaves a stale socket.
