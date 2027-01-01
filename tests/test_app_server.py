import asyncio
import json
from contextlib import asynccontextmanager, suppress
from logging import DEBUG, INFO
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from codex_browser.app_server import AssistantEvent, TurnEnded, observe_app_server
from codex_browser.server import create_app


class _Socket:
    """Exercise the observer's wire messages without binding a local socket."""

    def __init__(
        self, *events: dict, loaded: bool = True, disconnect: bool = False, status: str = "idle"
    ) -> None:
        self.events = events
        self.loaded = loaded
        self.disconnect = disconnect
        self.status = status
        self.sent: list[dict] = []
        self.incoming = asyncio.Queue()

    async def send(self, data: str) -> None:
        message = json.loads(data)
        self.sent.append(message)
        method = message["method"]
        if method == "initialized":
            return
        result = {}
        if method == "thread/loaded/list":
            next_page = message["params"].get("cursor") == "second-page"
            result = {
                "data": ["target" if next_page else "other"],
                "nextCursor": "second-page" if self.loaded and not next_page else None,
            }
        elif method == "thread/read":
            result = {"thread": {"id": "target", "status": {"type": self.status}}}
        elif method == "thread/resume":
            result = {"thread": {"id": "target"}}
            for event in self.events:
                self.incoming.put_nowait(json.dumps(event))
        elif method == "thread/unsubscribe":
            if self.disconnect:
                raise ConnectionResetError("disconnected")
            result = {"status": "unsubscribed"}
        self.incoming.put_nowait(json.dumps({"id": message["id"], "result": result}))
        if method == "thread/resume" and self.disconnect:
            self.incoming.put_nowait(ConnectionResetError("disconnected"))

    async def recv(self) -> str:
        data = await self.incoming.get()
        if isinstance(data, Exception):
            raise data
        return data


class AppServerTests(IsolatedAsyncioTestCase):
    async def test_automatic_attachment_requires_active_status_and_leaves_at_turn_end(self) -> None:
        ended = {
            "method": "turn/completed",
            "params": {"threadId": "target", "turn": {"id": "turn", "status": "completed"}},
        }
        idle = _Socket()
        active = _Socket(ended, status="active")
        connections = iter([idle, active])
        events = []
        reports = []

        @asynccontextmanager
        async def connect(*args, **kwargs):
            yield next(connections)

        async def receive(event):
            events.append(event)

        with (
            patch("codex_browser.app_server.unix_connect", connect),
            patch("codex_browser.app_server._RETRY_DELAY", 0),
        ):
            await asyncio.wait_for(
                observe_app_server(
                    Path("fixture.sock"),
                    "target",
                    on_event=receive,
                    on_status=lambda level, message: reports.append((level, message)),
                    active_only=True,
                ),
                2,
            )

        self.assertEqual(events, [TurnEnded("turn", interrupted=False)])
        self.assertEqual(
            reports,
            [
                (DEBUG, "Attached to the loaded Codex thread."),
                (DEBUG, "Detached from the Codex thread."),
            ],
        )
        self.assertEqual([message["method"] for message in idle.sent[2:]], ["thread/read"])
        self.assertEqual(
            [message["method"] for message in active.sent[2:]],
            ["thread/read", "thread/resume", "thread/unsubscribe"],
        )

    async def test_rechecks_loaded_thread_after_disconnect_and_keeps_only_its_assistant_events(
        self,
    ) -> None:
        delta = {
            "method": "item/agentMessage/delta",
            "params": {
                "threadId": "target",
                "turnId": "turn",
                "itemId": "reply",
                "delta": " after join",
            },
        }
        unrelated = {**delta, "params": {**delta["params"], "threadId": "other"}}
        approval = {
            "method": "item/commandExecution/requestApproval",
            "id": 4,
            "params": {"threadId": "target", "turnId": "turn"},
        }
        completed = {
            "method": "item/completed",
            "params": {
                "threadId": "target",
                "turnId": "turn",
                "item": {
                    "id": "reply",
                    "type": "agentMessage",
                    "text": "Full reply after reconnect.",
                },
            },
        }
        snapshot = {
            "method": "item/started",
            "params": {
                **completed["params"],
                "item": {"id": "reply", "type": "agentMessage", "text": "Full reply"},
            },
        }
        first = _Socket(unrelated, approval, delta, disconnect=True)
        ended = {
            "method": "turn/completed",
            "params": {"threadId": "target", "turn": {"id": "turn", "status": "interrupted"}},
        }
        second = _Socket(snapshot, completed, ended)
        connections = iter([first, second])
        connected = asyncio.Event()
        events = []
        reports = []

        @asynccontextmanager
        async def connect(path, **kwargs):
            self.assertEqual(path, Path("fixture.sock"))
            self.assertIsNone(kwargs["proxy"])
            yield next(connections)

        def report(level, status):
            reports.append((level, status))
            if len(reports) == 3:
                connected.set()

        async def receive(event):
            events.append(event)

        with (
            patch("codex_browser.app_server.unix_connect", connect),
            patch("codex_browser.app_server._RETRY_DELAY", 0),
        ):
            task = asyncio.create_task(
                observe_app_server(
                    Path("fixture.sock"),
                    "target",
                    on_event=receive,
                    on_status=report,
                )
            )
            try:
                await asyncio.wait_for(connected.wait(), 2)
            finally:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task

        self.assertEqual(
            events,
            [
                AssistantEvent("delta", "turn", "reply", " after join"),
                None,
                AssistantEvent("started", "turn", "reply", "Full reply"),
                AssistantEvent("completed", "turn", "reply", "Full reply after reconnect."),
                TurnEnded("turn", interrupted=True),
            ],
        )
        self.assertEqual([level for level, _ in reports], [DEBUG, INFO, DEBUG, DEBUG])
        self.assertIn("Reading the rollout", reports[1][1])
        self.assertIn("Detached", reports[-1][1])
        for connection in (first, second):
            self.assertEqual(
                [message["method"] for message in connection.sent],
                [
                    "initialize",
                    "initialized",
                    "thread/loaded/list",
                    "thread/loaded/list",
                    "thread/resume",
                    "thread/unsubscribe",
                ],
            )
            self.assertEqual(
                connection.sent[-2]["params"], {"threadId": "target", "excludeTurns": True}
            )
            self.assertEqual(connection.sent[-1]["params"], {"threadId": "target"})

    async def test_attachment_failures_leave_rollout_routes_usable(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            reader_app = create_app(
                Path(__file__).parent / "fixtures" / "saved-rollout.jsonl",
                thread_id="target",
                app_server_socket=root / "missing.sock",
                settings_path=root / "settings.sqlite3",
            )
            index = next(route.endpoint for route in reader_app.routes if route.path == "/")
            for socket in (None, _Socket(loaded=False), _Socket(disconnect=True)):
                with self.subTest(socket=socket):
                    checked = asyncio.Event()

                    @asynccontextmanager
                    async def connect(*args, connection=socket, **kwargs):
                        if connection is None:
                            raise FileNotFoundError("endpoint missing")
                        yield connection

                    def report(level, status, ready=checked):
                        if level == INFO and "Reading the rollout" in status:
                            ready.set()

                    with (
                        patch("codex_browser.app_server.unix_connect", connect),
                        patch("codex_browser.server._LOGGER.log", side_effect=report),
                    ):
                        async with reader_app.router.lifespan_context(reader_app):
                            await asyncio.wait_for(checked.wait(), 2)
                            page = index()
                            self.assertEqual(page.status_code, 200)
                            self.assertIn(b"Which notes are ready?", page.body)
                    if socket is not None and not socket.loaded:
                        self.assertEqual(socket.sent[-1]["method"], "thread/loaded/list")
