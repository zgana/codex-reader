"""Serve the transcript page for the rollout selected at launch."""

from pathlib import Path
from threading import Lock
from typing import Annotated
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .render import render_entry, render_transcript
from .rollout import RolloutReader

_NO_CACHE = {"Cache-Control": "no-store"}


def create_app(rollout_path: Path) -> FastAPI:
    """Serve a live view of the selected rollout.

    Read once before startup so file errors reach the CLI. Serialize later
    reads and rendering so each response matches its cursor.
    """
    reader = RolloutReader(rollout_path)
    reader.read_appended()
    lock = Lock()
    selected_id = uuid4().hex
    app = FastAPI(openapi_url=None)
    app.mount("/static", StaticFiles(directory=Path(__file__).with_name("static")), name="static")

    def refresh() -> None:
        try:
            reader.read_appended()
        except (OSError, ValueError) as error:
            raise HTTPException(status_code=503, detail=str(error)) from error

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        with lock:
            refresh()
            url = app.url_path_for("transcript_updates", transcript_id=selected_id)
            page = render_transcript(reader.turns, updates_url=url, cursor=len(reader.changes))
        return HTMLResponse(page, headers=_NO_CACHE)

    @app.get("/transcripts/{transcript_id}/updates")
    def transcript_updates(transcript_id: str, after: Annotated[int, Query(ge=0)]) -> JSONResponse:
        if transcript_id != selected_id:
            raise HTTPException(status_code=404, detail="Transcript not found.")
        with lock:
            if after > len(reader.changes):
                raise HTTPException(
                    status_code=400, detail="Update cursor is ahead of this transcript."
                )
            refresh()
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
        return JSONResponse({"cursor": cursor, "entries": updates}, headers=_NO_CACHE)

    return app
