"""Find the local rollout for a Codex thread."""

import os
from pathlib import Path


def find_rollout(thread_id: str) -> Path:
    """Find a single rollout in the Codex sessions directory for the given thread.

    A thread with zero or multiple matching files needs an explicit file selection.
    """
    codex_home = os.environ.get("CODEX_HOME")
    sessions = (Path(codex_home) if codex_home else Path.home() / ".codex") / "sessions"
    suffix = f"-{thread_id}.jsonl"
    matches = sorted(
        path
        for path in sessions.rglob("rollout-*.jsonl")
        if path.name.endswith(suffix) and path.is_file()
    )
    if not matches:
        raise ValueError(f"No rollout found for thread {thread_id!r} under {sessions}.")
    if len(matches) > 1:
        paths = "\n".join(str(path) for path in matches)
        raise ValueError(
            f"Multiple rollouts match thread {thread_id!r}. Choose one with --file.\n{paths}"
        )
    return matches[0]
