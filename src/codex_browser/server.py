"""Serve live transcript pages for one or more open rollouts."""

import sqlite3
from collections.abc import Awaitable, Callable
from pathlib import Path
from socket import socket
from threading import Lock
from time import monotonic
from typing import Annotated
from uuid import uuid4

import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles

from .render import DEFAULT_TRANSCRIPT_TITLE, render_entry, render_transcript
from .rollout import RolloutReader
from .settings import SettingsStore, is_supported_setting, state_directory
from .thread_names import ThreadNames

_NO_CACHE = {"Cache-Control": "no-store"}
_TITLE_CHECK_INTERVAL = 5.0


class ReaderServer(uvicorn.Server):
    """Run a loopback server and report its address once it can accept requests."""

    def __init__(self, app: FastAPI, on_ready: Callable[[str], Awaitable[None]]) -> None:
        super().__init__(uvicorn.Config(app, host="127.0.0.1", port=0, access_log=False))
        self._on_ready = on_ready

    async def startup(self, sockets: list[socket] | None = None) -> None:
        """Notify the launcher after Uvicorn binds the HTTP socket."""
        await super().startup(sockets=sockets)
        if self.started:
            host, port = self.servers[0].sockets[0].getsockname()[:2]
            await self._on_ready(f"http://{host}:{port}")


class _OpenTranscript:
    """Keep a rollout's reader and change log consistent across requests."""

    def __init__(self, path: Path, thread_names: ThreadNames) -> None:
        self.reader = RolloutReader(path)
        self.reader.read_appended()
        self.lock = Lock()
        self._thread_names = thread_names
        self._title = DEFAULT_TRANSCRIPT_TITLE
        self._next_title_check = float("-inf")

    def current_title(self) -> str:
        """Check for a title change at most once per interval across open tabs."""
        now = monotonic()
        thread_id = self.reader.thread_id
        if thread_id is not None and now >= self._next_title_check:
            self._title = self._thread_names.find(thread_id) or DEFAULT_TRANSCRIPT_TITLE
            self._next_title_check = now + _TITLE_CHECK_INTERVAL
        return self._title


class TranscriptRegistry:
    """Reuse the same transcript ID and reader for each resolved rollout path."""

    def __init__(self) -> None:
        self._ids_by_path: dict[Path, str] = {}
        self._transcripts: dict[str, _OpenTranscript] = {}
        self._lock = Lock()

    def open_rollout(self, rollout_path: Path, *, thread_names: ThreadNames | None = None) -> str:
        """Open a rollout and return its ID for page and update URLs.

        Read before registering so open failures reach the caller. Read outside
        the registry lock so existing transcripts can still respond. If two
        callers open the same path together, both use the first registered ID.
        """
        path = rollout_path.resolve()
        with self._lock:
            existing_id = self._ids_by_path.get(path)
        if existing_id is not None:
            return existing_id

        transcript = _OpenTranscript(path, thread_names or ThreadNames.from_environment())
        with self._lock:
            transcript_id = self._ids_by_path.setdefault(path, uuid4().hex)
            self._transcripts.setdefault(transcript_id, transcript)
            return transcript_id

    def get(self, transcript_id: str) -> _OpenTranscript | None:
        """Find the reader and lock for a transcript URL."""
        with self._lock:
            return self._transcripts.get(transcript_id)


def _refresh(reader: RolloutReader) -> None:
    """Read new records and report read failures to the browser."""
    try:
        reader.read_appended()
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


def create_app(
    rollout_path: Path | None = None,
    *,
    transcripts: TranscriptRegistry | None = None,
    settings_path: Path | None = None,
) -> FastAPI:
    """Serve the open transcripts, with an optional initial transcript at the root.

    A caller that opens rollouts after startup can share its registry with the
    app and use the transcript_page route to build URLs from the returned IDs.
    """
    registry = transcripts if transcripts is not None else TranscriptRegistry()
    settings = SettingsStore(settings_path or state_directory() / "settings.sqlite3")
    selected_id = registry.open_rollout(rollout_path) if rollout_path is not None else None
    app = FastAPI(openapi_url=None)
    app.mount("/static", StaticFiles(directory=Path(__file__).with_name("static")), name="static")

    def find_transcript(transcript_id: str) -> _OpenTranscript:
        transcript = registry.get(transcript_id)
        if transcript is None:
            raise HTTPException(status_code=404, detail="Transcript not found.")
        return transcript

    @app.get("/transcripts/{transcript_id}", response_class=HTMLResponse)
    def transcript_page(transcript_id: str) -> HTMLResponse:
        transcript = find_transcript(transcript_id)
        saved_settings, settings_notice = settings.read()
        with transcript.lock:
            reader = transcript.reader
            _refresh(reader)
            url = app.url_path_for("transcript_updates", transcript_id=transcript_id)
            page = render_transcript(
                reader.turns,
                title=transcript.current_title(),
                updates_url=url,
                cursor=len(reader.changes),
                saved_settings=saved_settings,
                settings_notice=settings_notice,
                settings_url=app.url_path_for("save_settings"),
            )
        return HTMLResponse(page, headers=_NO_CACHE)

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        if selected_id is None:
            raise HTTPException(status_code=404, detail="Transcript not found.")
        return transcript_page(selected_id)

    @app.patch("/settings", status_code=204, response_class=Response)
    def save_settings(values: dict[str, str], missing_only: bool = False) -> None:
        if not values or any(
            not is_supported_setting(name, value) for name, value in values.items()
        ):
            raise HTTPException(status_code=422, detail="Unsupported reader settings.")
        try:
            settings.write(values, missing_only=missing_only)
        except (OSError, sqlite3.Error) as error:
            raise HTTPException(
                status_code=503, detail="Could not save reader settings."
            ) from error

    @app.get("/transcripts/{transcript_id}/updates")
    def transcript_updates(transcript_id: str, after: Annotated[int, Query(ge=0)]) -> JSONResponse:
        transcript = find_transcript(transcript_id)
        with transcript.lock:
            reader = transcript.reader
            if after > len(reader.changes):
                raise HTTPException(
                    status_code=400, detail="Update cursor is ahead of this transcript."
                )
            _refresh(reader)
            # A client may have missed both the call and its result. Keep the
            # call's position and send its latest contents once.
            changes = {change.entry.id: change for change in reader.changes[after:]}
            updates = [
                {
                    "turn_id": change.turn_id,
                    "entry_id": entry_id,
                    "html": render_entry(change.entry),
                }
                for entry_id, change in changes.items()
            ]
            cursor = len(reader.changes)
            title = transcript.current_title()
        return JSONResponse(
            {"cursor": cursor, "entries": updates, "title": title}, headers=_NO_CACHE
        )

    return app
