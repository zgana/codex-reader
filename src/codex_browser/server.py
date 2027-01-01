"""Serve live transcript pages for one or more open rollouts."""

import asyncio
import logging
import sqlite3
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager, suppress
from pathlib import Path
from socket import socket
from threading import Event, Lock
from time import monotonic
from typing import Annotated
from urllib.parse import urlencode
from uuid import uuid4

import uvicorn
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response
from fastapi.staticfiles import StaticFiles

from .app_server import AppServerEvent, AssistantEvent, observe_app_server
from .discovery import find_thread_rollout
from .render import DEFAULT_TRANSCRIPT_TITLE, render_entry, render_transcript, render_turns
from .rollout import RolloutReader
from .rollout_files import CompressedRolloutError, resolve_session_rollout
from .settings import SettingsStore, is_supported_setting, state_directory
from .thread_names import ThreadNames
from .threads import list_threads

_NO_CACHE = {"Cache-Control": "no-store"}
_SOURCE_CHECK_INTERVAL = 5.0
_TITLE_CHECK_INTERVAL = 5.0
_STREAM_CHECK_INTERVAL = 1.0
_VIEWER_TIMEOUT = 10.0
_LOGGER = logging.getLogger("uvicorn.error")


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
    """Share the reader and source checks across tabs viewing the same history."""

    def __init__(
        self, path: Path, thread_names: ThreadNames, thread_id: str | None, *, force_stream: bool
    ) -> None:
        self.reader = RolloutReader(path, streaming=thread_id is not None)
        self.reader.read_appended(saved=thread_id is None)
        self.lock = Lock()
        self.thread_names = thread_names
        self.sessions = thread_names.sessions
        self.revision = 0
        self.force_stream = force_stream
        self.automatic_stream = False
        self.active_view_until = float("-inf")
        self._path = path
        self.thread_id = thread_id
        self._next_source_check = monotonic() + _SOURCE_CHECK_INTERVAL
        self._title = DEFAULT_TRANSCRIPT_TITLE
        self._next_title_check = float("-inf")

    def refresh(self, *, check_source: bool = False) -> None:
        """Read new records and replace the reader when the logical thread moves."""
        now = monotonic()
        if self.thread_id is not None and (check_source or now >= self._next_source_check):
            self._next_source_check = now + _SOURCE_CHECK_INTERVAL
            try:
                path = find_thread_rollout(
                    self.sessions, self.thread_names.database_path, self.thread_id
                ).resolve()
            except OSError, ValueError, RecursionError:
                # A continuation can temporarily leave the current path unresolved.
                path = self._path
            if path != self._path:
                reader = RolloutReader(path, streaming=True)
                reader.read_appended()
                if reader.thread_id == self.thread_id:
                    self.reader = reader
                    self._path = path
                    self.revision += 1
                    return
        self.reader.read_appended()

    def observe_assistant(self, event: AppServerEvent, stopped: Event | None = None) -> None:
        """Load available turn history before placing a live reply in that turn."""
        with self.lock:
            if stopped is not None and stopped.is_set():
                return
            if isinstance(event, AssistantEvent) and event.kind != "delta":
                with suppress(OSError, ValueError):
                    self.refresh(check_source=event.kind == "started")
            self.reader.observe_assistant(event)

    def current_title(self) -> str:
        """Check for a title change at most once per interval across open tabs."""
        now = monotonic()
        thread_id = self.thread_id or self.reader.thread_id
        if thread_id is not None and now >= self._next_title_check:
            self._title = self.thread_names.find(thread_id) or DEFAULT_TRANSCRIPT_TITLE
            self._next_title_check = now + _TITLE_CHECK_INTERVAL
        return self._title


class TranscriptRegistry:
    """Share a URL for each logical thread or explicitly selected rollout file."""

    def __init__(self) -> None:
        self._ids_by_source: dict[Path | tuple[ThreadNames, str], str] = {}
        self._transcripts: dict[str, _OpenTranscript] = {}
        self._lock = Lock()

    def open_rollout(
        self,
        rollout_path: Path,
        *,
        thread_names: ThreadNames | None = None,
        thread_id: str | None = None,
        force_stream: bool = False,
    ) -> str:
        """Open a rollout and return its ID for page and update URLs.

        Read before registering so open failures reach the caller. Read outside
        the registry lock so existing transcripts can still respond. If two
        callers open the same source together, both use the first registered ID.
        """
        path = rollout_path.resolve()
        names = thread_names or ThreadNames.from_environment()
        source = (names, thread_id) if thread_id is not None else path
        with self._lock:
            existing_id = self._ids_by_source.get(source)
        if existing_id is not None:
            return existing_id

        transcript = _OpenTranscript(path, names, thread_id, force_stream=force_stream)
        with self._lock:
            transcript_id = self._ids_by_source.setdefault(source, uuid4().hex)
            self._transcripts.setdefault(transcript_id, transcript)
            return transcript_id

    def get(self, transcript_id: str) -> _OpenTranscript | None:
        """Find the reader and lock for a transcript URL."""
        with self._lock:
            return self._transcripts.get(transcript_id)

    def active_viewers(self) -> list[_OpenTranscript]:
        """Use recent polls to track viewed active turns across all browser tabs."""
        now = monotonic()
        with self._lock:
            return [
                transcript
                for transcript in self._transcripts.values()
                if transcript.thread_id is not None
                and not transcript.force_stream
                and transcript.active_view_until > now
            ]


def _refresh(transcript: _OpenTranscript, *, check_source: bool = False) -> None:
    """Read new records and report read failures to the browser."""
    try:
        transcript.refresh(check_source=check_source)
    except (OSError, ValueError) as error:
        raise HTTPException(status_code=503, detail=str(error)) from error


def _report_assistant_event(event: AssistantEvent) -> None:
    """Report receipt of streamed text without printing its contents to the terminal."""
    if event.kind == "delta":
        _LOGGER.debug("App Server delivered an assistant delta (%d characters).", len(event.text))
    elif event.kind == "completed":
        _LOGGER.debug(
            "App Server delivered a complete assistant item (%d characters).", len(event.text)
        )


async def _follow_transcript(
    transcript: _OpenTranscript, socket_path: Path, *, active_only: bool = False
) -> None:
    """Follow assistant events and invalidate partial prefixes when observation stops."""
    assert transcript.thread_id is not None
    stopped = Event()

    async def on_event(event: AppServerEvent) -> None:
        await asyncio.to_thread(transcript.observe_assistant, event, stopped)
        if isinstance(event, AssistantEvent):
            _report_assistant_event(event)

    transcript.automatic_stream = active_only
    try:
        await observe_app_server(
            socket_path,
            transcript.thread_id,
            on_event=on_event,
            on_status=_LOGGER.log,
            active_only=active_only,
        )
    finally:
        # A worker already reading the rollout may outlive the cancelled await.
        stopped.set()
        transcript.automatic_stream = False
        await asyncio.to_thread(transcript.observe_assistant, None)


async def _follow_viewed_threads(
    registry: TranscriptRegistry, settings: SettingsStore, setting_changed: asyncio.Event
) -> None:
    """Maintain one subscription task per enabled thread with recent active polls."""

    def targets() -> dict[_OpenTranscript, Path]:
        viewers = registry.active_viewers()
        if not viewers or settings.read()[0].get("streaming") != "on":
            return {}
        return {
            transcript: path
            for transcript in viewers
            if (path := transcript.thread_names.app_server_socket).is_socket()
        }

    tasks: dict[_OpenTranscript, asyncio.Task[None]] = {}
    async with asyncio.TaskGroup() as group:
        while True:
            setting_changed.clear()
            desired = await asyncio.to_thread(targets)
            if setting_changed.is_set():
                continue
            for transcript, task in tuple(tasks.items()):
                if task.done():
                    del tasks[transcript]
                elif transcript not in desired and not task.cancelling():
                    task.cancel()
            for transcript, path in desired.items():
                if transcript not in tasks:
                    tasks[transcript] = group.create_task(
                        _follow_transcript(transcript, path, active_only=True)
                    )
            with suppress(TimeoutError):
                await asyncio.wait_for(setting_changed.wait(), _STREAM_CHECK_INTERVAL)


def create_app(
    rollout_path: Path | None = None,
    *,
    thread_id: str | None = None,
    app_server_socket: Path | None = None,
    transcripts: TranscriptRegistry | None = None,
    settings_path: Path | None = None,
) -> FastAPI:
    """Serve the open transcripts, with an optional initial transcript at the root.

    A caller can share its registry with the app to open rollouts after startup.
    An explicit App Server attachment follows only the initial logical thread.
    """
    registry = transcripts if transcripts is not None else TranscriptRegistry()
    settings = SettingsStore(settings_path or state_directory() / "settings.sqlite3")
    streaming_setting_changed = asyncio.Event()
    selected_id = (
        registry.open_rollout(
            rollout_path, thread_id=thread_id, force_stream=app_server_socket is not None
        )
        if rollout_path is not None
        else None
    )
    if app_server_socket is not None and (selected_id is None or thread_id is None):
        raise ValueError("App Server attachment requires a file-backed logical thread.")

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        async with asyncio.TaskGroup() as group:
            automatic = group.create_task(
                _follow_viewed_threads(registry, settings, streaming_setting_changed)
            )
            attachment = None
            if app_server_socket is not None:
                assert selected_id is not None
                transcript = registry.get(selected_id)
                assert transcript is not None
                attachment = group.create_task(_follow_transcript(transcript, app_server_socket))
            try:
                yield
            finally:
                if attachment is not None:
                    attachment.cancel()
                automatic.cancel()

    app = FastAPI(openapi_url=None, lifespan=lifespan)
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
            _refresh(transcript, check_source=True)
            reader = transcript.reader
            url = app.url_path_for("transcript_updates", transcript_id=transcript_id)
            page = render_transcript(
                reader.turns,
                title=transcript.current_title(),
                updates_url=url,
                cursor=len(reader.changes),
                revision=transcript.revision,
                saved_settings=saved_settings,
                settings_notice=settings_notice,
                history_notice=reader.history_notice,
                turn_status=reader.turn_status,
                force_stream=transcript.force_stream,
                streaming=transcript.force_stream
                or (transcript.automatic_stream and saved_settings.get("streaming") == "on"),
                settings_url=app.url_path_for("save_settings"),
                threads_url=app.url_path_for("thread_list", transcript_id=transcript_id),
            )
        return HTMLResponse(page, headers=_NO_CACHE)

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        if selected_id is None:
            raise HTTPException(status_code=404, detail="Transcript not found.")
        return transcript_page(selected_id)

    @app.get("/transcripts/{transcript_id}/threads")
    def thread_list(transcript_id: str) -> JSONResponse:
        transcript = find_transcript(transcript_id)
        open_url = app.url_path_for("open_thread", transcript_id=transcript_id)
        rows = []
        for thread in list_threads(transcript.sessions, transcript.thread_names):
            relative = thread.path.relative_to(transcript.sessions).as_posix()
            try:
                query = urlencode(
                    {"thread_id": thread.thread_id}
                    if thread.thread_id is not None
                    else {"rollout": relative}
                )
            except UnicodeEncodeError:
                continue
            rows.append(
                {
                    "title": thread.title,
                    "cwd": str(thread.cwd) if thread.cwd is not None else None,
                    "thread_id": thread.thread_id,
                    "rollout": relative,
                    "activity_ms": thread.activity_ns // 1_000_000,
                    "guardian_review": thread.guardian_review,
                    "url": f"{open_url}?{query}",
                }
            )
        return JSONResponse({"threads": rows}, headers=_NO_CACHE)

    @app.get("/transcripts/{transcript_id}/threads/open")
    def open_thread(
        transcript_id: str,
        request: Request,
        rollout: str | None = None,
        thread_id: str | None = None,
    ) -> Response:
        transcript = find_transcript(transcript_id)
        if (rollout is None) == (thread_id is None):
            raise HTTPException(status_code=400, detail="Select one thread or rollout.")
        if thread_id is not None:
            try:
                selected = find_thread_rollout(
                    transcript.sessions, transcript.thread_names.database_path, thread_id
                )
                rollout = selected.relative_to(transcript.sessions).as_posix()
            except ValueError as error:
                raise HTTPException(status_code=404, detail=str(error).splitlines()[0]) from error
        assert rollout is not None
        try:
            path = resolve_session_rollout(transcript.sessions, Path(rollout))
            opened_id = registry.open_rollout(
                path, thread_names=transcript.thread_names, thread_id=thread_id
            )
        except CompressedRolloutError as error:
            raise HTTPException(status_code=404, detail=str(error)) from error
        except (OSError, ValueError, RecursionError) as error:
            raise HTTPException(status_code=404, detail="This thread is unavailable.") from error

        url = str(app.url_path_for("transcript_page", transcript_id=opened_id))
        if request.headers.get("accept") == "application/json":
            return JSONResponse({"url": url}, headers=_NO_CACHE)
        return RedirectResponse(url, status_code=303, headers=_NO_CACHE)

    @app.patch("/settings", status_code=204, response_class=Response)
    async def save_settings(values: dict[str, str], missing_only: bool = False) -> None:
        if not values or any(
            not is_supported_setting(name, value) for name, value in values.items()
        ):
            raise HTTPException(status_code=422, detail="Unsupported reader settings.")
        try:
            await asyncio.to_thread(settings.write, values, missing_only=missing_only)
        except (OSError, sqlite3.Error) as error:
            raise HTTPException(
                status_code=503, detail="Could not save reader settings."
            ) from error
        if "streaming" in values:
            streaming_setting_changed.set()

    @app.get("/transcripts/{transcript_id}/updates")
    def transcript_updates(
        transcript_id: str,
        after: Annotated[int, Query(ge=0)],
        revision: Annotated[int, Query(ge=0)] = 0,
    ) -> JSONResponse:
        transcript = find_transcript(transcript_id)
        streaming_on = settings.read()[0].get("streaming") == "on"
        with transcript.lock:
            _refresh(transcript)
            reader = transcript.reader
            current_revision = transcript.revision
            changes = {}
            replacement = None
            if revision != current_revision:
                replacement = render_turns(reader.turns)
            else:
                if after > len(reader.changes):
                    raise HTTPException(
                        status_code=400, detail="Update cursor is ahead of this transcript."
                    )
                # A client may have missed both the call and its result. Keep
                # the call's position and send its latest contents once.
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
            history_notice = reader.history_notice
            turn_status = reader.turn_status
            transcript.active_view_until = (
                monotonic() + _VIEWER_TIMEOUT if turn_status == "active" else float("-inf")
            )
        return JSONResponse(
            {
                "cursor": cursor,
                "revision": current_revision,
                "replacement": replacement,
                "entries": updates,
                "title": title,
                "history_notice": history_notice,
                "turn_status": turn_status,
                "streaming_enabled": streaming_on,
                "streaming": transcript.force_stream
                or (streaming_on and transcript.automatic_stream),
            },
            headers=_NO_CACHE,
        )

    return app
