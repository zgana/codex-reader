# Codex Reader

Codex Reader opens Codex conversations in your browser. Follow a live thread while you work in Codex, or open a saved transcript. The reader runs locally and leaves your transcripts untouched.

## Install

With [uv installed](https://docs.astral.sh/uv/getting-started/installation/), run this from any directory. The reader requires Python 3.14 or later, which uv can install if needed.

```sh
uv tool install git+https://github.com/zgana/codex-reader.git
codex-reader --help
```

If your shell can’t find `codex-reader`, run `uv tool update-shell` and open a new terminal.

## Open a conversation

In a separate terminal, run `codex-reader --latest` to follow the most recently updated Codex conversation. Open the local URL printed in the terminal. Leave the command running while you read and press Ctrl-C to stop it.

Use `codex-reader --thread THREAD_ID` to open a specific conversation, or `codex-reader --file /path/to/rollout.jsonl` to open a saved transcript.

To have Codex walk you through setup, give it the [GitHub repository URL](https://github.com/zgana/codex-reader) and ask it to follow this README.

## Update

```sh
uv tool install --upgrade git+https://github.com/zgana/codex-reader.git
```
