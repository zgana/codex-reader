"""Find the current physical rollout for each logical Codex thread."""

import sqlite3
from collections.abc import Collection, Iterator
from contextlib import closing
from dataclasses import dataclass
from itertools import batched
from pathlib import Path
from stat import S_ISREG

from .rollout import SessionMetadata, read_session_header
from .rollout_files import (
    CompressedRolloutError,
    plain_rollout_path,
    resolve_session_rollout,
    rollout_id,
    rollout_paths,
)
from .thread_names import ThreadNames


@dataclass(frozen=True)
class RolloutCandidate:
    """Describe a file using its modification time and opening metadata."""

    path: Path
    activity_ns: int
    session: SessionMetadata | None

    @property
    def recency(self) -> tuple[int, Path]:
        """Sort by modification time and use the file path to break ties."""
        return self.activity_ns, self.path


@dataclass(frozen=True)
class _RolloutChoice:
    """Keep an ambiguous thread visible in the picker with one representative row."""

    candidate: RolloutCandidate
    error: str | None = None

    def selected_path(self) -> Path:
        """Return the chosen file or explain why the choice requires a file path."""
        if self.error is not None:
            raise ValueError(self.error)
        return self.candidate.path


def find_rollout(thread_id: str) -> Path:
    """Find the current rollout for a thread in the configured Codex home."""
    names = ThreadNames.from_environment()
    return find_thread_rollout(names.sessions, names.database_path, thread_id)


def find_thread_rollout(sessions: Path, database_path: Path, thread_id: str) -> Path:
    """Resolve the same thread identity for the CLI and the browser."""
    candidates = list(_scan(sessions))
    matches = [
        candidate
        for candidate in candidates
        if candidate.session is not None and candidate.session.thread_id == thread_id
    ]
    if not matches:
        suffix = f"-{thread_id}.jsonl"
        matches = [
            candidate
            for candidate in candidates
            if (candidate.session is None or candidate.session.thread_id is None)
            and plain_rollout_path(candidate.path).name.endswith(suffix)
        ]
    if not matches:
        raise ValueError(f"No rollout found for thread {thread_id!r} under {sessions}.")
    indexed = (
        _indexed_paths(database_path, (thread_id,)).get(thread_id) if len(matches) > 1 else None
    )
    return _choose(thread_id, matches, indexed).selected_path()


def find_latest_rollout() -> Path:
    """Open the current rollout of the most recently active thread."""
    names = ThreadNames.from_environment()
    choices = _current_rollouts(names.sessions, names.database_path)
    if not choices:
        raise ValueError(f"No rollout files found under {names.sessions}.")
    return choices[0].selected_path()


def picker_rollouts(sessions: Path, database_path: Path) -> Iterator[RolloutCandidate]:
    """List one row per logical thread and keep readable unidentified files visible."""
    for choice in _current_rollouts(sessions, database_path):
        if choice.candidate.session is not None:
            yield choice.candidate


def _current_rollouts(sessions: Path, database_path: Path) -> list[_RolloutChoice]:
    """Rank logical threads by their selected rollout's modification time."""
    groups: dict[str, list[RolloutCandidate]] = {}
    choices = []
    for candidate in _scan(sessions):
        thread_id = candidate.session.thread_id if candidate.session is not None else None
        if thread_id is None:
            choices.append(_RolloutChoice(candidate))
        else:
            groups.setdefault(thread_id, []).append(candidate)
    indexed = _indexed_paths(
        database_path, [thread_id for thread_id, group in groups.items() if len(group) > 1]
    )
    choices.extend(
        _choose(thread_id, candidates, indexed.get(thread_id))
        for thread_id, candidates in groups.items()
    )
    return sorted(choices, key=lambda choice: choice.candidate.recency, reverse=True)


def _choose(
    thread_id: str, candidates: list[RolloutCandidate], indexed: Path | None
) -> _RolloutChoice:
    """Prefer an indexed tip and fall back to the only unsuperseded file."""
    if len(candidates) == 1:
        return _RolloutChoice(candidates[0])
    superseded = {
        base.rollout_id
        for candidate in candidates
        if candidate.session is not None
        and (base := candidate.session.history_base) is not None
        and base.rollout_id is not None
    }
    tips = [
        candidate
        for candidate in candidates
        if rollout_id(candidate.path, thread_id) not in superseded
    ]
    if len(tips) == 1:
        return _RolloutChoice(tips[0])
    if indexed is not None:
        for candidate in tips:
            try:
                if plain_rollout_path(candidate.path.resolve(strict=True)) == indexed:
                    return _RolloutChoice(candidate)
            except OSError, ValueError, RecursionError:
                continue

    unresolved = tips or candidates
    paths = "\n".join(str(path) for path in sorted(candidate.path for candidate in unresolved))
    issue = "Multiple rollouts match" if tips else "Rollout ancestry has a cycle for"
    error = f"{issue} thread {thread_id!r}. Choose one with --file.\n{paths}"
    return _RolloutChoice(max(unresolved, key=lambda candidate: candidate.recency), error)


def _scan(sessions: Path) -> Iterator[RolloutCandidate]:
    """Inspect each local rollout without reading beyond its opening record."""
    for path in rollout_paths(sessions):
        try:
            source = (
                resolve_session_rollout(sessions, path.relative_to(sessions))
                if path.is_symlink()
                else path
            )
            info = source.stat()
            if not S_ISREG(info.st_mode):
                continue
        except OSError, ValueError, RecursionError:
            continue
        try:
            session = read_session_header(source)
        except CompressedRolloutError:
            # Leave a path-based picker row that can report the decode error on open.
            session = SessionMetadata()
        except OSError, ValueError, RecursionError:
            session = None
        yield RolloutCandidate(path, info.st_mtime_ns, session)


def _indexed_paths(database_path: Path, thread_ids: Collection[str]) -> dict[str, Path]:
    """Read Codex's current-path index without creating or modifying the database."""
    if not thread_ids:
        return {}
    paths = {}
    try:
        uri = database_path.as_uri() + "?mode=ro"
        with closing(sqlite3.connect(uri, uri=True, timeout=0.1)) as database:
            for batch in batched(thread_ids, 900):
                parameters = ", ".join("?" for _ in batch)
                rows = database.execute(
                    f"SELECT id, rollout_path FROM threads WHERE id IN ({parameters})", batch
                )
                for thread_id, path in rows:
                    if isinstance(path, str):
                        try:
                            paths[thread_id] = plain_rollout_path(Path(path).resolve())
                        except OSError, ValueError, RecursionError:
                            continue
    except sqlite3.Error:
        return {}
    return paths
