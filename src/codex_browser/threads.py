"""Summarize available local threads for browsing."""

from dataclasses import dataclass
from pathlib import Path, PurePath
from stat import S_ISREG

from .discovery import resolve_session_rollout, rollout_paths
from .rollout import SessionMetadata, read_session_header
from .thread_names import ThreadNames


@dataclass(frozen=True)
class LocalThread:
    """Describe a rollout without opening its transcript in the reader."""

    path: Path
    thread_id: str | None
    title: str | None
    cwd: PurePath | None
    activity_ns: int
    guardian_review: bool


def list_threads(sessions: Path, thread_names: ThreadNames) -> list[LocalThread]:
    """List readable rollouts newest first, using the same clock as --latest.

    Read only the session header of each file and look up names in bulk. A
    rollout can still appear when its header has no thread ID or workdir.
    """
    candidates: list[tuple[int, Path, SessionMetadata]] = []
    for path in rollout_paths(sessions):
        try:
            source = (
                resolve_session_rollout(sessions, path.relative_to(sessions))
                if path.is_symlink()
                else path
            )
            info = source.stat()
            if S_ISREG(info.st_mode):
                candidates.append((info.st_mtime_ns, path, read_session_header(source)))
        except OSError, ValueError, RecursionError:
            continue

    names = thread_names.find_many(
        session.thread_id for _, _, session in candidates if session.thread_id is not None
    )
    candidates.sort(key=lambda candidate: candidate[:2], reverse=True)
    return [
        LocalThread(
            path=path,
            thread_id=session.thread_id,
            title=names.get(session.thread_id) if session.thread_id is not None else None,
            cwd=session.cwd,
            activity_ns=activity_ns,
            guardian_review=session.guardian_review,
        )
        for activity_ns, path, session in candidates
    ]
