"""Find a local rollout by thread ID or modification time."""

import os
from pathlib import Path
from stat import S_ISREG

_ROLLOUT_PATTERN = "rollout-*.jsonl"


def find_rollout(thread_id: str) -> Path:
    """Find a single rollout in the Codex sessions directory for the given thread.

    A thread with zero or multiple matching files needs an explicit file selection.
    """
    sessions = _sessions_directory()
    suffix = f"-{thread_id}.jsonl"
    matches = sorted(
        path
        for path in sessions.rglob(_ROLLOUT_PATTERN)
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


def find_latest_rollout() -> Path:
    """Find the rollout edited most recently, using its path to break ties."""
    sessions = _sessions_directory()
    latest: tuple[int, Path] | None = None
    for path in sessions.rglob(_ROLLOUT_PATTERN):
        try:
            info = path.stat()
        except FileNotFoundError:
            continue
        if S_ISREG(info.st_mode):
            candidate = (info.st_mtime_ns, path)
            if latest is None or candidate > latest:
                latest = candidate

    if latest is None:
        raise ValueError(f"No rollout files found under {sessions}.")
    return latest[1]


def _sessions_directory() -> Path:
    """Locate the sessions directory for the configured Codex home."""
    return codex_home_directory() / "sessions"


def codex_home_directory() -> Path:
    """Locate the Codex home used for sessions and their metadata."""
    codex_home = os.environ.get("CODEX_HOME")
    return Path(codex_home) if codex_home else Path.home() / ".codex"
