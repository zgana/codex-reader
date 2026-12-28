# Serve a saved transcript from the CLI

Add the `codex-reader` entry point to the existing Python package. Accept `--file PATH`, load the selected rollout, and serve its page with FastAPI and Uvicorn on loopback. Print the URL when the page is ready.

## Done when

- From the project checkout, `uv run codex-reader --file PATH` prints a loopback URL that opens the fixture in a browser.
- A missing file produces an error that names the requested path, and the server does not start.
