"""Locate and open plain and compressed rollout files."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO

_ROLLOUT_PATTERN = "rollout-*.jsonl"


class CompressedRolloutError(ValueError):
    """Report a compressed file that Reader could not decode."""


def is_compressed_rollout(path: Path) -> bool:
    """Identify Codex's saved Zstandard representation."""
    return path.name.endswith(".jsonl.zst")


def plain_rollout_path(path: Path) -> Path:
    """Use one filename for the two representations of a rollout."""
    return path.with_suffix("") if is_compressed_rollout(path) else path


def is_session_rollout(path: Path) -> bool:
    """Recognize Codex rollout filenames in either representation."""
    return plain_rollout_path(path).match(_ROLLOUT_PATTERN)


def rollout_paths(directory: Path, *, recursive: bool = True) -> Iterator[Path]:
    """Find candidates, preferring a plain file when both siblings exist."""
    glob = directory.rglob if recursive else directory.glob
    for path in glob(f"{_ROLLOUT_PATTERN}*"):
        if not is_session_rollout(path):
            continue
        if not is_compressed_rollout(path):
            yield path
            continue
        plain = plain_rollout_path(path)
        try:
            if plain.is_symlink():
                plain = resolve_session_rollout(directory, plain.relative_to(directory))
            if plain.is_file():
                continue
        except OSError, ValueError, RecursionError:
            pass
        yield path


def resolve_session_rollout(directory: Path, relative: Path) -> Path:
    """Resolve a physical rollout within its configured directory."""
    if relative.is_absolute() or ".." in relative.parts or not is_session_rollout(relative):
        raise ValueError("Invalid session rollout path.")
    root = directory.resolve(strict=True)
    path = (root / relative).resolve(strict=True)
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("Session rollout is unavailable.")
    return path


def rollout_id(path: Path, thread_id: str | None) -> str | None:
    """Read the physical ID from a filename when the logical ID is known."""
    if thread_id is None or not is_session_rollout(path):
        return None
    _, separator, suffix = plain_rollout_path(path).stem.rpartition(f"-{thread_id}")
    if not separator:
        return None
    if not suffix:
        return thread_id
    continuation = suffix.removeprefix("_")
    return continuation if suffix != continuation and continuation else None


@contextmanager
def open_rollout_stream(path: Path) -> Iterator[BinaryIO]:
    """Read the chosen physical file as JSONL bytes without extracting it to disk."""
    if not is_compressed_rollout(path):
        with path.open("rb") as source:
            yield source
        return
    try:
        from compression import zstd
    except ImportError as error:
        raise CompressedRolloutError(
            f"Cannot read compressed rollout {path}: Python lacks Zstandard support."
        ) from error
    try:
        with zstd.open(path, "rb") as source:
            yield source
    except (EOFError, zstd.ZstdError) as error:
        raise CompressedRolloutError(f"Cannot read compressed rollout {path}: {error}") from error
