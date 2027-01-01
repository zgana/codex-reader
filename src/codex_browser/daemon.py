"""Start, reuse, and stop the local reader over a private Unix socket."""

import asyncio
import json
import os
import socket
import subprocess
import sys
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from functools import partial
from pathlib import Path
from stat import S_ISDIR, S_ISSOCK
from time import monotonic, sleep
from typing import BinaryIO

from .server import ReaderServer, TranscriptRegistry, create_app
from .settings import state_directory
from .thread_names import ThreadNames

_START_TIMEOUT = 10
_REQUEST_TIMEOUT = 30
_STOP_TIMEOUT = 10
_POLL_INTERVAL = 0.05


class DaemonError(RuntimeError):
    """Report a failure to reach, start, or stop the shared reader."""


def open_background(rollout_path: Path, *, thread_id: str | None = None) -> str:
    """Open a thread or a specific file on the shared server."""
    path = rollout_path.absolute()
    directory = state_directory()
    try:
        with _lifecycle_lock(directory) as lock:
            control_path = directory / "control.sock"
            connection = _connect(control_path)
            if connection is None:
                connection = _start_daemon(control_path, lock)
            with connection:
                thread_names = ThreadNames.from_environment()
                request = {
                    "command": "open",
                    "path": str(path),
                    "index_path": str(thread_names.index_path),
                    "database_path": str(thread_names.database_path),
                }
                if thread_id is not None:
                    request.update(command="open_thread", thread_id=thread_id)
                try:
                    response = _request(connection, request)
                except ValueError as error:
                    if thread_id is not None and str(error) == "Unknown background reader command.":
                        raise DaemonError(
                            "Run codex-reader stop, then reopen the thread to use the new reader."
                        ) from error
                    raise
    except OSError as error:
        raise DaemonError(f"Could not contact the background reader: {error}") from error
    url = response.get("url")
    if not isinstance(url, str):
        raise DaemonError("The background reader returned no transcript URL.")
    return url


def stop_background() -> bool:
    """Stop the shared server and wait for it to close its listener."""
    directory = state_directory()
    try:
        with _lifecycle_lock(directory):
            control_path = directory / "control.sock"
            connection = _connect(control_path)
            if connection is None:
                return False
            with connection:
                _request(connection, {"command": "stop"})
            deadline = monotonic() + _STOP_TIMEOUT
            while control_path.exists():
                if monotonic() >= deadline:
                    raise DaemonError("The background reader did not stop in time.")
                sleep(_POLL_INTERVAL)
    except (OSError, ValueError) as error:
        raise DaemonError(f"Could not stop the background reader: {error}") from error
    return True


@contextmanager
def _lifecycle_lock(directory: Path) -> Iterator[BinaryIO]:
    """Serialize startup and shutdown across independent CLI invocations."""
    if os.name != "posix":
        raise DaemonError("Background mode requires a Unix system. Use --foreground.")
    import fcntl

    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    state = directory.lstat()
    if not S_ISDIR(state.st_mode) or state.st_uid != os.getuid() or state.st_mode & 0o077:
        raise DaemonError(f"The background reader needs a private directory at {directory}.")
    with (directory / "lifecycle.lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield lock


def _connect(path: Path) -> socket.socket | None:
    """Connect to the daemon if its socket has a listener."""
    connection = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    connection.settimeout(_REQUEST_TIMEOUT)
    try:
        connection.connect(str(path))
    except FileNotFoundError, ConnectionRefusedError:
        connection.close()
        return None
    except OSError:
        connection.close()
        raise
    return connection


def _start_daemon(control_path: Path, lock: BinaryIO) -> socket.socket:
    """Start a detached process and connect once HTTP and control are ready."""
    with suppress(FileNotFoundError):
        if not S_ISSOCK(control_path.lstat().st_mode):
            raise DaemonError(f"The control socket path is already in use: {control_path}")
        control_path.unlink()
    log_path = control_path.with_name("reader.log")
    lock_fd = lock.fileno()
    with log_path.open("w") as log:
        process = subprocess.Popen(
            [sys.executable, "-m", "codex_browser.daemon", str(control_path), str(lock_fd)],
            stdin=subprocess.DEVNULL,
            stdout=log,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            pass_fds=(lock_fd,),
            umask=0o077,
        )

    deadline = monotonic() + _START_TIMEOUT
    while monotonic() < deadline:
        connection = _connect(control_path)
        if connection is not None:
            return connection
        if process.poll() is not None:
            raise DaemonError(f"The background reader could not start. See {log_path}.")
        sleep(_POLL_INTERVAL)
    process.kill()
    process.wait()
    raise DaemonError(f"The background reader did not start in time. See {log_path}.")


def _request(connection: socket.socket, request: dict[str, str]) -> dict[str, object]:
    """Send one control command and read its result or error."""
    with connection.makefile("rwb") as stream:
        stream.write(json.dumps(request).encode() + b"\n")
        stream.flush()
        try:
            response = json.loads(stream.readline())
        except ValueError as error:
            raise DaemonError("The background reader closed without a valid response.") from error
    if not isinstance(response, dict):
        raise DaemonError("The background reader returned an invalid response.")
    if "error" in response:
        raise ValueError(str(response["error"]))
    return response


async def _handle_control(
    reader: asyncio.StreamReader,
    writer: asyncio.StreamWriter,
    *,
    server: ReaderServer,
    open_url: Callable[[Path, ThreadNames | None, str | None], str],
) -> None:
    """Answer one control command, leaving file reads off the HTTP event loop."""
    try:
        try:
            line = await asyncio.wait_for(reader.readline(), timeout=_REQUEST_TIMEOUT)
            if not line:
                return
            request = json.loads(line)
            if request == {"command": "stop"}:
                server.should_exit = True
                response = {"ok": True}
            elif isinstance(request, dict) and request.get("command") in ("open", "open_thread"):
                path = Path(request["path"])
                if not path.is_absolute():
                    raise ValueError("The rollout path must be absolute.")
                thread_names = None
                if "index_path" in request or "database_path" in request:
                    index_path = Path(request["index_path"])
                    database_path = Path(request["database_path"])
                    if not (index_path.is_absolute() and database_path.is_absolute()):
                        raise ValueError("The Codex metadata paths must be absolute.")
                    thread_names = ThreadNames(index_path, database_path)
                thread_id = None
                if request["command"] == "open_thread":
                    thread_id = request["thread_id"]
                    if not isinstance(thread_id, str) or not thread_id:
                        raise ValueError("The logical thread ID is required.")
                response = {"url": await asyncio.to_thread(open_url, path, thread_names, thread_id)}
            else:
                raise ValueError("Unknown background reader command.")
        except (KeyError, OSError, TypeError, ValueError) as error:
            response = {"error": str(error)}
        with suppress(ConnectionError):
            writer.write(json.dumps(response).encode() + b"\n")
            await writer.drain()
    finally:
        writer.close()
        with suppress(ConnectionError):
            await writer.wait_closed()


async def _run_daemon(control_path: Path, startup_lock: BinaryIO) -> None:
    """Serve browser traffic and accept control commands from local CLI processes."""
    transcripts = TranscriptRegistry()
    app = create_app(transcripts=transcripts)
    control: asyncio.Server | None = None

    async def on_ready(base_url: str) -> None:
        nonlocal control

        def open_url(path: Path, thread_names: ThreadNames | None, thread_id: str | None) -> str:
            transcript_id = transcripts.open_rollout(
                path, thread_names=thread_names, thread_id=thread_id
            )
            page = app.url_path_for("transcript_page", transcript_id=transcript_id)
            return f"{base_url}{page}"

        handle = partial(_handle_control, server=server, open_url=open_url)
        control = await asyncio.start_unix_server(handle, path=control_path)
        # This descriptor keeps the startup lock held if the launcher exits early.
        startup_lock.close()

    server = ReaderServer(app, on_ready)
    try:
        await server.serve()
    finally:
        if control is not None:
            control.close()
            control.close_clients()
            await control.wait_closed()


if __name__ == "__main__":
    with os.fdopen(int(sys.argv[2]), "rb") as startup_lock:
        asyncio.run(_run_daemon(Path(sys.argv[1]), startup_lock))
