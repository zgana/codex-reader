import asyncio
import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

from codex_browser.app_server import AssistantEvent, TurnEnded
from codex_browser.server import create_app


class StreamedRepliesTests(IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        root = Path(self.enterContext(TemporaryDirectory()))
        self.path = root / "rollout.jsonl"
        self.path.write_bytes(b'{"type":"session_meta","payload":{"id":"thread"}}\n')
        ready = asyncio.Event()

        async def observe(_socket, _thread, *, on_event, on_status):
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
