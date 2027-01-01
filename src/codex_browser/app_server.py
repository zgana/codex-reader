"""Observe assistant messages on a shared Codex App Server."""

import asyncio
import json
from collections.abc import Awaitable, Callable
from contextlib import suppress
from dataclasses import dataclass
from importlib.metadata import version
from logging import DEBUG, INFO
from pathlib import Path
from typing import Any, Literal

from websockets.asyncio.client import ClientConnection, unix_connect
from websockets.exceptions import WebSocketException

_REQUEST_TIMEOUT = 5
_RETRY_DELAY = 5


@dataclass(frozen=True)
class AssistantEvent:
    """Carry text with the source item identity used for streaming and its final reply."""

    kind: Literal["started", "delta", "completed"]
    turn_id: str
    item_id: str
    text: str


@dataclass(frozen=True)
class TurnEnded:
    """Close a turn's activity and identify an unfinished reply as interrupted."""

    turn_id: str
    interrupted: bool


# None indicates a transport break that invalidates the prefix for unfinished items.
type AppServerEvent = AssistantEvent | TurnEnded | None


class _AttachmentError(ValueError):
    """Explain why the selected App Server could not serve this attachment."""


async def observe_app_server(
    socket_path: Path,
    thread_id: str,
    *,
    on_event: Callable[[AppServerEvent], Awaitable[None]],
    on_status: Callable[[int, str], None],
    active_only: bool = False,
) -> None:
    """Follow a thread independently of file reads, and release it on cancellation.

    Automatic attachment requires an active turn and releases the subscription
    at turn end. Each retry checks the server again before resuming.
    """
    last_status: str | None = None

    def report(level: int, message: str) -> None:
        nonlocal last_status
        if level == DEBUG or last_status != message:
            last_status = message
            on_status(level, message)

    while True:
        try:
            async with unix_connect(
                socket_path,
                proxy=None,
                open_timeout=_REQUEST_TIMEOUT,
                close_timeout=1,
                max_size=8 * 1024 * 1024,
            ) as connection:
                turn_ended = await _Attachment(connection, thread_id, on_event).follow(
                    report, active_only=active_only
                )
                if turn_ended:
                    return
        except (OSError, WebSocketException, _AttachmentError) as error:
            await on_event(None)
            detail = str(error).splitlines()
            reason = detail[0] if detail else "connection timed out"
            report(
                INFO,
                f"App Server attachment unavailable ({reason}). Reading the rollout while retrying.",
            )
        await asyncio.sleep(_RETRY_DELAY)


class _Attachment:
    """Own one subscription and read notifications even while an RPC is in flight."""

    def __init__(
        self,
        connection: ClientConnection,
        thread_id: str,
        on_event: Callable[[AppServerEvent], Awaitable[None]],
    ) -> None:
        self._connection = connection
        self._thread_id = thread_id
        self._on_event = on_event
        self._request_id = 0
        self._subscribing = False
        self._turn_ended = False

    async def follow(self, report: Callable[[int, str], None], *, active_only: bool) -> bool:
        """Check the thread before resuming and report whether an observed turn ended."""
        await self._request(
            "initialize",
            {
                "clientInfo": {
                    "name": "codex_reader",
                    "title": "Codex Reader",
                    "version": version("codex-browser"),
                }
            },
        )
        await self._connection.send(json.dumps({"method": "initialized"}))
        thread = {"threadId": self._thread_id}
        if active_only:
            result = await self._request("thread/read", thread)
            current = result.get("thread")
            if not isinstance(current, dict) or current.get("id") != self._thread_id:
                return False
            status = current.get("status")
            if not isinstance(status, dict) or status.get("type") != "active":
                return False
        elif not await self._is_loaded():
            raise _AttachmentError("the selected thread is not loaded")

        self._subscribing = True
        try:
            result = await self._request("thread/resume", {**thread, "excludeTurns": True})
            resumed = result.get("thread")
            if not isinstance(resumed, dict) or resumed.get("id") != self._thread_id:
                raise _AttachmentError("App Server returned a different thread on resume")
            report(DEBUG, "Attached to the loaded Codex thread.")
            while not (active_only and self._turn_ended):
                await self._dispatch(await self._receive())
            return True
        finally:
            self._subscribing = False
            # Even a timed-out resume might have subscribed before its reply arrived.
            with suppress(OSError, WebSocketException, _AttachmentError):
                result = await self._request("thread/unsubscribe", thread)
                if result.get("status") == "unsubscribed":
                    report(DEBUG, "Detached from the Codex thread.")

    async def _is_loaded(self) -> bool:
        """Check all pages of the loaded set without opening a saved thread."""
        params: dict[str, str] = {}
        cursors: set[str] = set()
        async with asyncio.timeout(_REQUEST_TIMEOUT):
            while True:
                result = await self._request("thread/loaded/list", params)
                ids = result.get("data")
                if not isinstance(ids, list):
                    raise _AttachmentError("invalid loaded-thread list")
                if self._thread_id in ids:
                    return True
                cursor = result.get("nextCursor")
                if cursor is None:
                    return False
                if not isinstance(cursor, str) or cursor in cursors:
                    raise _AttachmentError("invalid loaded-thread cursor")
                cursors.add(cursor)
                params = {"cursor": cursor}

    async def _request(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        self._request_id += 1
        request_id = self._request_id
        async with asyncio.timeout(_REQUEST_TIMEOUT):
            await self._connection.send(
                json.dumps({"method": method, "id": request_id, "params": params})
            )
            while True:
                message = await self._receive()
                if "method" in message or message.get("id") != request_id:
                    await self._dispatch(message)
                    continue
                result = message.get("result")
                if not isinstance(result, dict) or "error" in message:
                    error = message.get("error")
                    code = error.get("code") if isinstance(error, dict) else None
                    suffix = f" ({code})" if type(code) is int else ""
                    raise _AttachmentError(f"App Server rejected {method}{suffix}")
                return result

    async def _receive(self) -> dict[str, Any]:
        raw = await self._connection.recv()
        try:
            message = json.loads(raw)
        except (ValueError, RecursionError) as error:
            raise _AttachmentError("App Server sent invalid JSON") from error
        if not isinstance(message, dict):
            raise _AttachmentError("App Server sent an invalid message")
        return message

    async def _dispatch(self, message: dict[str, Any]) -> None:
        """Forward assistant and turn lifecycle notifications for the selected thread."""
        params = message.get("params")
        if (
            not self._subscribing
            or "id" in message
            or not isinstance(params, dict)
            or params.get("threadId") != self._thread_id
        ):
            return
        method = message.get("method")
        if method == "thread/closed":
            raise _AttachmentError("the selected thread closed")
        if method == "turn/completed":
            turn = params.get("turn")
            if isinstance(turn, dict) and isinstance(turn_id := turn.get("id"), str):
                self._turn_ended = True
                await self._on_event(
                    TurnEnded(turn_id, turn.get("status") in ("interrupted", "failed"))
                )
            return
        turn_id = params.get("turnId")
        if not isinstance(turn_id, str):
            return
        if method == "item/agentMessage/delta":
            item_id, delta = params.get("itemId"), params.get("delta")
            if isinstance(item_id, str) and isinstance(delta, str):
                await self._on_event(AssistantEvent("delta", turn_id, item_id, delta))
        elif method in ("item/started", "item/completed"):
            item = params.get("item")
            if isinstance(item, dict) and item.get("type") == "agentMessage":
                item_id, text = item.get("id"), item.get("text")
                if isinstance(item_id, str) and isinstance(text, str):
                    kind = "started" if method == "item/started" else "completed"
                    await self._on_event(AssistantEvent(kind, turn_id, item_id, text))
