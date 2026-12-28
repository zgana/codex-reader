"""Serve the transcript page for the rollout selected at launch."""

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from .render import render_transcript
from .rollout import parse_rollout


def create_app(rollout_path: Path) -> FastAPI:
    """Serve a snapshot of the selected rollout.

    Prepare the page up front so file errors surface before the server starts.
    """
    page = render_transcript(parse_rollout(rollout_path))
    app = FastAPI(openapi_url=None)

    @app.get("/", response_class=HTMLResponse)
    def index() -> str:
        return page

    return app
