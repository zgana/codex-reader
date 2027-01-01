"""Join App Server replies to their matching messages in the rollout."""

from collections.abc import Collection, Iterator
from dataclasses import dataclass
from urllib.parse import quote

from .app_server import AppServerEvent, TurnEnded
from .transcript import Message


@dataclass
class _Reply:
    message: Message
    visible: bool = False
    completed_on_socket: bool = False
    needs_snapshot: bool = False


class AssistantStream:
    """Keep a single bubble for each turn and assistant item seen on either source."""

    def __init__(self) -> None:
        self._replies: dict[str, dict[str, _Reply]] = {}
        self._changed: dict[tuple[str, str], _Reply] = {}
        self._known_prefixes: set[tuple[str, str]] = set()
        self.ended_turns: set[str] = set()
        self.current_turn: str | None = None
        self.last_progress = float("-inf")

    def _reply(self, turn_id: str, item_id: str) -> _Reply:
        items = self._replies.setdefault(turn_id, {})
        if item_id not in items:
            entry_id = f"assistant-{quote(turn_id, safe='')}/{quote(item_id, safe='')}"
            items[item_id] = _Reply(Message(entry_id, "assistant", "", state="draft"))
        return items[item_id]

    def receive(self, event: AppServerEvent, observed_at: float) -> None:
        """Use a start snapshot as the prefix and a completed item as the final text."""
        if event is None:
            for turn_id, item_id in self._known_prefixes:
                self._replies[turn_id][item_id].needs_snapshot = True
            self._known_prefixes.clear()
            return
        if isinstance(event, TurnEnded):
            self.finish_turn(event.turn_id, interrupted=event.interrupted)
            return
        if event.turn_id in self.ended_turns and event.kind != "completed":
            return
        if event.turn_id not in self.ended_turns:
            self.current_turn = event.turn_id
            self.last_progress = observed_at
        key = (event.turn_id, event.item_id)
        reply = self._reply(*key)
        message = reply.message
        if event.kind == "completed":
            self._known_prefixes.discard(key)
            reply.completed_on_socket = True
            if message.state == "final" and message.text == event.text:
                return
            message.text = event.text
            message.state = "final"
        elif message.state != "draft":
            return
        elif event.kind == "delta" and key not in self._known_prefixes:
            reply.needs_snapshot = True
            return
        elif event.kind == "started":
            if reply.needs_snapshot and not event.text:
                return
            reply.needs_snapshot = False
            self._known_prefixes.add(key)
            if message.text == event.text:
                return
            message.text = event.text
        else:
            message.text += event.text
        self._changed[key] = reply

    def finish_turn(self, turn_id: str, *, interrupted: bool) -> None:
        """Keep visible drafts from an aborted turn and mark them as interrupted."""
        self.ended_turns.add(turn_id)
        if self.current_turn == turn_id:
            self.current_turn = None
        for item_id, reply in self._replies.get(turn_id, {}).items():
            key = (turn_id, item_id)
            self._known_prefixes.discard(key)
            if reply.message.state != "draft":
                continue
            if interrupted and reply.message.text:
                reply.message.state = "interrupted"
                self._changed[key] = reply

    def record(self, turn_id: str, item_id: str, recorded: Message) -> Message | None:
        """Place a new saved message or reconcile it with the existing bubble."""
        key = (turn_id, item_id)
        reply = self._reply(*key)
        message = reply.message
        text = message.text if reply.completed_on_socket else recorded.text
        if reply.visible and (message.text, message.cwd, message.state) != (
            text,
            recorded.cwd,
            "final",
        ):
            self._changed[key] = reply
        message.text = text
        message.cwd = recorded.cwd
        message.state = "final"
        self._known_prefixes.discard(key)
        if reply.visible:
            return None
        self._changed.pop(key, None)
        reply.visible = True
        return message

    def changes(self, known_turns: Collection[str]) -> Iterator[tuple[str, Message, bool]]:
        """Release visible changes once the file has identified their turn."""
        for key in tuple(self._changed):
            if key[0] not in known_turns:
                continue
            reply = self._changed.pop(key)
            if reply.message.text or reply.visible:
                already_visible = reply.visible
                reply.visible = True
                yield key[0], reply.message, already_visible
