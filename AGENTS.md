# Working on Codex Reader

Start with [ARCHITECTURE.md](ARCHITECTURE.md) for the current design and first-release verification steps. Discuss uncertain architecture choices before building on them.

## Python

- Run Python with `uv run` or the repo's `.venv/bin/python`. Avoid the system `python` and `python3`.
- Use the system or Homebrew `ruff` for formatting. Apply the repo's `ruff.toml` after Python edits if it exists.
- Start docstrings with the purpose in plain language. Explain any meaningful design tradeoffs, then give technical details. Lead with notation when it is the clearest way to describe a shape or layout.
