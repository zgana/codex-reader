"""Open a saved Codex transcript from a shell."""

from pathlib import Path
from typing import Annotated

import typer
import uvicorn

from .server import create_app

app = typer.Typer(add_completion=False)


@app.command()
def read_transcript(
    rollout_path: Annotated[Path, typer.Option("--file", help="Path to a saved Codex rollout.")],
) -> None:
    """Serve a saved transcript on a local URL until stopped."""
    try:
        reader_app = create_app(rollout_path)
    except (OSError, ValueError) as error:
        raise typer.BadParameter(str(error), param_hint="--file") from error

    uvicorn.run(reader_app, host="127.0.0.1", port=0)
