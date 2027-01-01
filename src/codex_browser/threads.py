"""Summarize available local threads for browsing."""

from dataclasses import dataclass
from pathlib import Path, PurePath

from .discovery import picker_rollouts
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
    """List local threads newest first, using the same selection as --latest.

    Look up names in bulk. A rollout can still appear when its header has no
    thread ID or workdir.
    """
    candidates = list(picker_rollouts(sessions, thread_names.database_path))
    names = thread_names.find_many(
        session.thread_id
        for candidate in candidates
        if (session := candidate.session) is not None and session.thread_id is not None
    )
    return [
        LocalThread(
            path=candidate.path,
            thread_id=session.thread_id,
            title=names.get(session.thread_id) if session.thread_id is not None else None,
            cwd=session.cwd,
            activity_ns=candidate.activity_ns,
            guardian_review=session.guardian_review,
        )
        for candidate in candidates
        if (session := candidate.session) is not None
    ]
