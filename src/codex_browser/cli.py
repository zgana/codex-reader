"""Open a Codex transcript from a shell."""

import os
from pathlib import Path
from typing import Annotated

import typer
import uvicorn

from .discovery import find_latest_rollout, find_rollout
from .server import create_app

app = typer.Typer(add_completion=False)


@app.command()
def read_transcript(
    rollout_path: Annotated[
        Path | None, typer.Option("--file", help="Path to a saved Codex rollout.")
    ] = None,
    thread_id: Annotated[
        str | None, typer.Option("--thread", metavar="THREAD_ID", help="Codex thread ID.")
    ] = None,
    latest: Annotated[
        bool, typer.Option("--latest", help="Open the most recently modified Codex rollout.")
    ] = False,
) -> None:
    """Serve a transcript on a local URL. With no flags, use CODEX_THREAD_ID."""
    if sum((rollout_path is not None, thread_id is not None, latest)) > 1:
        raise typer.BadParameter("Choose one of --file, --thread, or --latest.")

    selector = "--file"
    try:
        if latest:
            selector = "--latest"
            rollout_path = find_latest_rollout()
        elif rollout_path is None:
            selector = "--thread" if thread_id is not None else "CODEX_THREAD_ID"
            if thread_id is None:
                thread_id = os.environ.get("CODEX_THREAD_ID")
            if not thread_id:
                raise typer.BadParameter(
                    "Supply --file, --thread, or --latest, or set CODEX_THREAD_ID."
                )
            rollout_path = find_rollout(thread_id)
        reader_app = create_app(rollout_path)
    except (OSError, ValueError) as error:
        raise typer.BadParameter(str(error), param_hint=selector) from error

    uvicorn.run(reader_app, host="127.0.0.1", port=0, access_log=False)
