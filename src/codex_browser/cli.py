"""Open a Codex transcript from a shell."""

import asyncio
import os
import webbrowser
from pathlib import Path
from typing import Annotated

import typer

from .daemon import DaemonError, open_background, stop_background
from .discovery import find_latest_rollout, find_rollout
from .rollout import read_session_header
from .server import ReaderServer, create_app

app = typer.Typer(add_completion=False)


@app.callback(invoke_without_command=True)
def read_transcript(
    context: typer.Context,
    rollout_path: Annotated[
        Path | None, typer.Option("--file", help="Path to a saved Codex rollout.")
    ] = None,
    thread_id: Annotated[
        str | None, typer.Option("--thread", metavar="THREAD_ID", help="Codex thread ID.")
    ] = None,
    latest: Annotated[
        bool, typer.Option("--latest", help="Open the most recently active Codex thread.")
    ] = False,
    background: Annotated[
        bool, typer.Option("--background", help="Use the shared background server.")
    ] = False,
    foreground: Annotated[
        bool, typer.Option("--foreground", help="Run the server in this terminal.")
    ] = False,
    app_server_socket: Annotated[
        Path | None,
        typer.Option(
            "--app-server-socket", help="Observe a loaded thread on this Codex Unix socket."
        ),
    ] = None,
    no_open: Annotated[
        bool, typer.Option("--no-open", help="Print the URL without opening the browser.")
    ] = False,
) -> None:
    """Open a transcript locally. With no selector, use CODEX_THREAD_ID."""
    if context.invoked_subcommand is not None:
        return
    selectors = sum((rollout_path is not None, thread_id is not None, latest))
    if selectors > 1:
        raise typer.BadParameter("Choose one of --file, --thread, or --latest.")
    if background and foreground:
        raise typer.BadParameter("Choose one of --background or --foreground.")
    if app_server_socket is not None:
        if background or rollout_path is not None:
            raise typer.BadParameter(
                "App Server attachment requires a logical thread and runs in the foreground.",
                param_hint="--app-server-socket",
            )
        app_server_socket = app_server_socket.expanduser().absolute()

    selector = "--file"
    try:
        if latest:
            selector = "--latest"
            rollout_path = find_latest_rollout()
            thread_id = read_session_header(rollout_path).thread_id
        elif rollout_path is None:
            selector = "--thread" if thread_id is not None else "CODEX_THREAD_ID"
            if thread_id is None:
                thread_id = os.environ.get("CODEX_THREAD_ID")
            if not thread_id:
                raise typer.BadParameter(
                    "Supply --file, --thread, or --latest, or set CODEX_THREAD_ID."
                )
            rollout_path = find_rollout(thread_id)
        if app_server_socket is not None and thread_id is None:
            raise typer.BadParameter(
                "The selected rollout has no logical thread ID.", param_hint="--app-server-socket"
            )
        if background or (not foreground and selectors == 0 and app_server_socket is None):
            _show_url(open_background(rollout_path, thread_id=thread_id), no_open=no_open)
            return
        reader_app = create_app(
            rollout_path, thread_id=thread_id, app_server_socket=app_server_socket
        )
    except DaemonError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    except (OSError, ValueError) as error:
        raise typer.BadParameter(str(error), param_hint=selector) from error

    async def on_ready(url: str) -> None:
        await asyncio.to_thread(_show_url, url, no_open=no_open)

    ReaderServer(reader_app, on_ready).run()


@app.command()
def stop() -> None:
    """Stop the shared background reader."""
    try:
        stopped = stop_background()
    except DaemonError as error:
        typer.echo(str(error), err=True)
        raise typer.Exit(1) from error
    typer.echo("Background reader stopped." if stopped else "No background reader is running.")


def _show_url(url: str, *, no_open: bool) -> None:
    """Print the ready URL and open the default browser when requested."""
    typer.echo(url)
    if no_open:
        return
    try:
        if webbrowser.open(url):
            return
    except OSError, webbrowser.Error:
        pass
    typer.echo("Could not open the default browser. Open the URL above.", err=True)
