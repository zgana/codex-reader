# Working on Codex Reader

Start with [ARCHITECTURE.md](ARCHITECTURE.md) for the current design and first-release verification steps. Discuss uncertain architecture choices before building on them.

Follow [tasks/README.md](tasks/README.md) when creating or moving tasks and epics.

## Python

- Run Python with `uv run` or the repo's `.venv/bin/python`. Avoid the system `python` and `python3`.
- Run Ruff with `uv run ruff`. Use `uv run ruff format` after Python edits and follow the repo's `ruff.toml` if present.
- Start docstrings with the purpose in plain language. Explain any meaningful design tradeoffs, then give technical details. Lead with notation when it is the clearest way to describe a shape or layout.

## Versioning

Use CalVer for the project version in `pyproject.toml`. The format is `YYYY.MM.patch`, as in `2026.12.0`.
