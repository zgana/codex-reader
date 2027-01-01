"""Find physical rollout files without following paths outside their directory."""

from collections.abc import Iterator
from pathlib import Path

_ROLLOUT_PATTERN = "rollout-*.jsonl"


def rollout_paths(directory: Path, *, recursive: bool = True) -> Iterator[Path]:
    """Find candidate rollout paths in a directory tree."""
    return directory.rglob(_ROLLOUT_PATTERN) if recursive else directory.glob(_ROLLOUT_PATTERN)


def resolve_session_rollout(directory: Path, relative: Path) -> Path:
    """Resolve a physical rollout within its configured directory."""
    if relative.is_absolute() or ".." in relative.parts or not relative.match(_ROLLOUT_PATTERN):
        raise ValueError("Invalid session rollout path.")
    root = directory.resolve(strict=True)
    path = (root / relative).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Session rollout is unavailable.")
    return path


def rollout_id(path: Path, thread_id: str | None) -> str | None:
    """Read the physical ID from a filename when the logical ID is known."""
    if thread_id is None or not path.match(_ROLLOUT_PATTERN):
        return None
    _, separator, suffix = path.stem.rpartition(f"-{thread_id}")
    if not separator:
        return None
    if not suffix:
        return thread_id
    continuation = suffix.removeprefix("_")
    return continuation if suffix != continuation and continuation else None
