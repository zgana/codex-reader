import asyncio
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from codex_browser.app_server import AssistantEvent, TurnEnded
from codex_browser.server import TranscriptRegistry, create_app
from codex_browser.thread_names import ThreadNames


class StreamedRepliesTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        root = Path(self.enterContext(TemporaryDirectory()))
        self.path = root / "rollout.jsonl"
        self.path.write_bytes(b'{"type":"session_meta","payload":{"id":"thread"}}\n')
        ready = asyncio.Event()

        async def observe(_socket, _thread, *, on_event, on_status, active_only):
            self.assertFalse(active_only)
            self.observe = on_event
            ready.set()
            await asyncio.Future()

        self.enterContext(patch("codex_browser.server.observe_app_server", observe))
        app = create_app(
            self.path,
            thread_id="thread",
            app_server_socket=root / "app.sock",
            settings_path=root / "settings.sqlite3",
        )
        self.index = next(route.endpoint for route in app.routes if route.path == "/")
        self.updates = next(
            route.endpoint
            for route in app.routes
            if route.path == "/transcripts/{transcript_id}/updates"
        )
        await self.enterAsyncContext(app.router.lifespan_context(app))
        await asyncio.wait_for(ready.wait(), 2)
        match = re.search(rb'data-updates-url="/transcripts/([^/]+)/updates"', self.index().body)
        assert match is not None
        self.transcript_id = match[1].decode()
        self.cursor = 0

    def append(self, record_type: str, **payload: object) -> None:
        with self.path.open("ab") as source:
            source.write((json.dumps({"type": record_type, "payload": payload}) + "\n").encode())

    def start_turn(self, turn_id: str = "turn") -> None:
        self.append("event_msg", type="task_started", turn_id=turn_id)
        self.append(
            "response_item",
            type="message",
            role="user",
            content=[{"type": "input_text", "text": f"Prompt for {turn_id}"}],
        )

    def poll(self) -> dict:
        response = self.updates(self.transcript_id, self.cursor, 0)
        update = json.loads(response.body)
        self.cursor = update["cursor"]
        return update

    async def test_snapshot_delta_reconnect_and_final_share_one_safe_bubble(self) -> None:
        await self.observe(AssistantEvent("delta", "turn", "item", "suffix without prefix"))
        waiting = self.poll()
        self.assertEqual(waiting["entries"], [])
        self.assertEqual(waiting["turn_status"], "active")

        await self.observe(AssistantEvent("started", "turn", "item", "<b>Draft"))
        self.assertEqual(self.poll()["entries"], [])
        self.start_turn()
        prompt, draft = self.poll()["entries"]
        self.assertEqual(draft["entry_id"], "assistant-turn/item")
        self.assertEqual(draft["turn_id"], prompt["turn_id"])
        self.assertIn('data-message-state="draft"', draft["html"])
        self.assertIn("&lt;b&gt;Draft", draft["html"])
        self.assertNotIn("<b>Draft", draft["html"])

        await self.observe(AssistantEvent("delta", "turn", "item", " grows"))
        (grown,) = self.poll()["entries"]
        self.assertEqual(grown["entry_id"], draft["entry_id"])
        self.assertIn("&lt;b&gt;Draft grows", grown["html"])

        await self.observe(None)
        await self.observe(AssistantEvent("started", "turn", "item", ""))
        await self.observe(AssistantEvent("delta", "turn", "item", "missing middle"))
        self.assertEqual(self.poll()["entries"], [])
        await self.observe(AssistantEvent("started", "turn", "item", "Recovered prefix"))
        await self.observe(AssistantEvent("delta", "turn", "item", " and suffix"))
        (recovered,) = self.poll()["entries"]
        self.assertIn("Recovered prefix and suffix", recovered["html"])
        self.assertNotIn("Draft grows", recovered["html"])

        await self.observe(AssistantEvent("completed", "turn", "item", "**Final reply**"))
        (final,) = self.poll()["entries"]
        self.assertEqual(final["entry_id"], draft["entry_id"])
        self.assertNotIn("data-message-state", final["html"])
        self.assertIn("<strong>Final reply</strong>", final["html"])
        self.append(
            "response_item",
            type="message",
            role="assistant",
            id="item",
            content=[{"type": "output_text", "text": "**Final reply**"}],
            internal_chat_message_metadata_passthrough={"turn_id": "turn"},
        )
        self.append("event_msg", type="task_complete", turn_id="turn")
        settled = self.poll()
        self.assertEqual(settled["entries"], [])
        self.assertEqual(settled["turn_status"], "idle")
        self.assertEqual(self.index().body.count(b'id="assistant-turn/item"'), 1)

    async def test_rollout_and_socket_aborts_mark_only_their_own_drafts(self) -> None:
        self.start_turn("first")
        await self.observe(AssistantEvent("started", "first", "item", "First draft"))
        self.poll()
        self.append("event_msg", type="turn_aborted", turn_id="first")
        self.start_turn("second")
        await self.observe(AssistantEvent("started", "second", "item", "Second draft"))
        await self.observe(TurnEnded("first", interrupted=True))
        update = self.poll()
        entries = {entry["entry_id"]: entry["html"] for entry in update["entries"]}
        self.assertIn('data-message-state="interrupted"', entries["assistant-first/item"])
        self.assertIn('data-message-state="draft"', entries["assistant-second/item"])
        self.assertEqual(update["turn_status"], "active")

        await self.observe(TurnEnded("second", interrupted=True))
        await self.observe(AssistantEvent("delta", "second", "item", "late text"))
        update = self.poll()
        (entry,) = update["entries"]
        self.assertIn('data-message-state="interrupted"', entry["html"])
        self.assertIn("Second draft", entry["html"])
        self.assertNotIn("late text", entry["html"])
        self.assertEqual(update["turn_status"], "idle")

    async def test_matching_file_entry_can_arrive_before_socket_completion(self) -> None:
        self.start_turn()
        await self.observe(AssistantEvent("delta", "turn", "item", "incomplete suffix"))
        self.append(
            "response_item",
            type="message",
            role="assistant",
            id="item",
            content=[{"type": "output_text", "text": "Saved reply"}],
        )
        _, saved = self.poll()["entries"]
        self.assertEqual(saved["entry_id"], "assistant-turn/item")
        self.assertIn("Saved reply", saved["html"])
        await self.observe(AssistantEvent("completed", "turn", "item", "*Authoritative reply*"))
        (final,) = self.poll()["entries"]
        self.assertEqual(final["entry_id"], saved["entry_id"])
        self.assertIn("<em>Authoritative reply</em>", final["html"])
        self.assertEqual(self.index().body.count(b'id="assistant-turn/item"'), 1)


class AutomaticStreamingTests(IsolatedAsyncioTestCase):
    async def test_shared_reader_toggles_one_subscription_and_keeps_its_draft(self) -> None:
        root = Path(self.enterContext(TemporaryDirectory()))
        names = ThreadNames(root / "custom-home/session_index.jsonl", root / "state.sqlite3")
        names.sessions.mkdir(parents=True)
        path = names.sessions / "rollout-2027-01-01T10-00-00-thread.jsonl"
        path.write_bytes(b'{"type":"session_meta","payload":{"id":"thread"}}\n')
        registry = TranscriptRegistry()
        settings_path = root / "settings.sqlite3"
        app = create_app(transcripts=registry, settings_path=settings_path)
        routes = {route.name: route.endpoint for route in app.routes if hasattr(route, "endpoint")}
        connected, released = asyncio.Queue(), asyncio.Queue()

        async def observe(socket, thread, *, on_event, on_status, active_only):
            self.assertEqual(socket, names.app_server_socket)
            self.assertEqual(thread, "thread")
            self.assertTrue(active_only)
            connected.put_nowait(on_event)
            try:
                await asyncio.Future()
            finally:
                released.put_nowait(None)

        self.enterContext(patch("codex_browser.server.observe_app_server", observe))
        self.enterContext(
            patch.object(
                Path, "is_socket", autospec=True, side_effect=lambda p: p == names.app_server_socket
            )
        )
        self.enterContext(patch("codex_browser.server._STREAM_CHECK_INTERVAL", 0.01))
        self.enterContext(patch("codex_browser.server._VIEWER_TIMEOUT", 0.25))

        async with app.router.lifespan_context(app):
            transcript_id = registry.open_rollout(path, thread_names=names, thread_id="thread")
            file_id = registry.open_rollout(path, thread_names=names)
            page = routes["transcript_page"](transcript_id).body
            self.assertIn(b"Stream live replies", page)
            self.assertIn(b"<kbd>s</kbd>", page)
            self.assertNotIn(b"data-streaming ", page)

            def append(record_type: str, **payload: object) -> None:
                with path.open("ab") as source:
                    source.write(
                        (json.dumps({"type": record_type, "payload": payload}) + "\n").encode()
                    )

            def poll(after: int = 0, selected: str = transcript_id) -> dict:
                return json.loads(routes["transcript_updates"](selected, after, 0).body)

            append("event_msg", type="task_started", turn_id="turn")
            append(
                "response_item",
                type="message",
                role="user",
                content=[{"type": "input_text", "text": "Prompt"}],
            )
            self.assertFalse(poll()["streaming_enabled"])
            await routes["save_settings"]({"streaming": "on"})
            on_event = await asyncio.wait_for(connected.get(), 2)
            self.assertTrue(poll()["streaming_enabled"])
            self.assertTrue(poll()["streaming"])
            self.assertFalse(poll(selected=file_id)["streaming"])
            self.assertTrue(connected.empty())

            await on_event(AssistantEvent("started", "turn", "item", "A visible draft"))
            draft = poll()
            self.assertIn('data-message-state="draft"', draft["entries"][-1]["html"])
            await routes["save_settings"]({"streaming": "off"})
            await asyncio.wait_for(released.get(), 2)
            paused = poll(draft["cursor"])
            self.assertFalse(paused["streaming_enabled"])
            self.assertFalse(paused["streaming"])
            self.assertEqual(paused["entries"], [])

            append(
                "response_item",
                type="message",
                role="assistant",
                id="item",
                content=[{"type": "output_text", "text": "**Completed reply**"}],
            )
            final = poll(draft["cursor"])
            (entry,) = final["entries"]
            self.assertEqual(entry["entry_id"], draft["entries"][-1]["entry_id"])
            self.assertIn("<strong>Completed reply</strong>", entry["html"])

            await routes["save_settings"]({"streaming": "on"})
            await asyncio.wait_for(connected.get(), 2)
            await asyncio.wait_for(released.get(), 2)
            self.assertTrue(connected.empty())

        # A new process can read the same preference before opening a transcript.
        restarted = create_app(transcripts=registry, settings_path=settings_path)
        updates = next(
            route.endpoint for route in restarted.routes if route.name == "transcript_updates"
        )
        self.assertTrue(json.loads(updates(transcript_id, 0, 0).body)["streaming_enabled"])
