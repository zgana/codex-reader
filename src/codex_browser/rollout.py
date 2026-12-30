"""Read conversations and tool activity from saved or growing Codex rollouts."""

import json
from dataclasses import dataclass
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath
from typing import Any

from .commands import RecordedCommand, command_results, recorded_commands
from .completions import completed_tool
from .patches import patch_output, recorded_patch
from .transcript import Message, ToolActivity, Turn

_MAX_HEADER_BYTES = 512 * 1024


@dataclass(frozen=True)
class SessionMetadata:
    """Identify a thread, its starting working directory, and its review status."""

    thread_id: str | None = None
    cwd: PurePath | None = None
    guardian_review: bool = False

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> SessionMetadata:
        """Read optional session fields in the same way for the list and reader."""
        thread_id = (_session_text(payload.get("id")) or "").strip()
        cwd = _session_text(payload.get("cwd"))
        return cls(thread_id or None, _working_directory(cwd), _is_guardian_review(payload))


def _is_guardian_review(payload: dict[str, Any]) -> bool:
    """Recognize Guardian reviews from their recorded source metadata."""
    if payload.get("thread_source") == "guardian_review":
        return True
    source = payload.get("source")
    subagent = source.get("subagent") if isinstance(source, dict) else None
    return isinstance(subagent, dict) and subagent.get("other") == "guardian"


def _session_text(value: object) -> str | None:
    """Ignore malformed metadata that cannot be passed to SQLite or the browser."""
    if isinstance(value, str):
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            return None
        return value
    return None


def read_session_header(path: Path) -> SessionMetadata:
    """Read the opening session metadata without scanning the transcript.

    Bound the read so a large first record only affects the available metadata.
    """
    with path.open("rb") as source:
        line = source.readline(_MAX_HEADER_BYTES)
    if len(line) == _MAX_HEADER_BYTES and not line.endswith(b"\n"):
        return SessionMetadata()
    record = _decode_record(path, 1, line)
    if (
        record is not None
        and record.get("type") == "session_meta"
        and isinstance(payload := record.get("payload"), dict)
    ):
        return SessionMetadata.from_payload(payload)
    return SessionMetadata()


def parse_rollout(path: str | Path) -> list[Turn]:
    """Read a saved rollout in conversation order.

    Accept a valid final record even if the saved file ends without a newline.
    Report invalid JSON on lines that end with a newline.
    """
    path = Path(path)
    parser = _RolloutParser(path)
    with path.open("rb") as source:
        for line in source:
            parser.read_line(line)
    return parser.turns


@dataclass(frozen=True)
class EntryChange:
    """Identify an entry that was inserted or gained a tool result."""

    turn_id: str
    entry: Message | ToolActivity


@dataclass(frozen=True)
class _PendingToolCall:
    """Keep the original entry and its command print order until the result arrives."""

    turn_id: str
    entry: ToolActivity
    commands: tuple[RecordedCommand, ...]


class RolloutReader:
    """Keep a transcript current as records are appended to a single rollout.

    Hold the last partial line as bytes so a write split inside a UTF-8 character
    can finish on a later read. Open the file only while reading it.
    """

    def __init__(self, path: str | Path) -> None:
        self.changes: list[EntryChange] = []
        self._path = Path(path)
        self._parser = _RolloutParser(self._path)
        self._offset = 0
        self._partial_line = b""

    @property
    def turns(self) -> list[Turn]:
        """Expose the current transcript, which the reader updates in place."""
        return self._parser.turns

    @property
    def thread_id(self) -> str | None:
        """Identify the thread even if the rollout file was moved or renamed."""
        return self._parser.thread_id

    def read_appended(self) -> None:
        """Apply newly finished records, reading from the last byte seen."""
        with self._path.open("rb") as source:
            source.seek(self._offset)
            for appended in source:
                line = self._partial_line + appended
                if line.endswith(b"\n"):
                    change = self._parser.read_line(line)
                    if change is not None:
                        self.changes.append(change)
                    self._partial_line = b""
                else:
                    self._partial_line = line
                self._offset += len(appended)


class _RolloutParser:
    """Build turns and keep pending tool calls available for later results.

    Derive IDs from physical line numbers so a later result can fill in a tool
    call without changing its identity.
    """

    def __init__(self, path: Path) -> None:
        self.turns: list[Turn] = []
        self.thread_id: str | None = None
        self._path = path
        self._line_number = 0
        self._turn: Turn | None = None
        self._marked_turn = False
        self._session_cwd: PurePath | None = None
        self._turn_cwd: PurePath | None = None
        self._pending_calls: dict[str, _PendingToolCall] = {}
        self._protocol_turns: dict[str, Turn] = {}
        self._operations: dict[tuple[str, str], EntryChange] = {}
        self._paginated_history = False

    def read_line(self, line: bytes) -> EntryChange | None:
        """Process a line and report any change to the displayed transcript."""
        line_number = self._line_number + 1
        record = _decode_record(self._path, line_number, line)
        change = self._apply_record(line_number, record) if record is not None else None
        self._line_number = line_number
        return change

    def _apply_record(self, line_number: int, record: dict[str, Any]) -> EntryChange | None:
        payload = record.get("payload")
        if not isinstance(payload, dict):
            return None

        record_type = record.get("type")
        item_type = payload.get("type")
        if record_type == "session_meta":
            session = SessionMetadata.from_payload(payload)
            if self.thread_id is None:
                self.thread_id = session.thread_id
            self._session_cwd = session.cwd
            self._paginated_history = payload.get("history_mode") == "paginated"
            return None
        if record_type == "turn_context":
            self._turn_cwd = _working_directory(payload.get("cwd"))
            return None
        if record_type == "event_msg":
            if item_type == "task_started":
                self._turn = Turn(id=f"turn-{line_number}")
                if isinstance(turn_id := payload.get("turn_id"), str):
                    self._protocol_turns[turn_id] = self._turn
                self._marked_turn = True
                self._turn_cwd = None
            elif item_type in ("task_complete", "turn_aborted"):
                self._turn = None
                self._marked_turn = False
                self._turn_cwd = None
            elif item_type == "item_completed":
                return self._apply_completion(payload, line_number)
            return None
        if record_type != "response_item":
            return None

        call_id = payload.get("call_id")
        if item_type in ("function_call_output", "custom_tool_call_output"):
            pending = self._pending_calls.pop(call_id, None) if isinstance(call_id, str) else None
            if pending is None:
                return None
            call = pending.entry
            output = payload.get("output")
            call.output = output if isinstance(output, str) else _text_blocks(output)
            if call.completion_record is None:
                call.command_results = command_results(pending.commands, output, call.output)
                if call.patch_files:
                    call.patch_output = patch_output(call.name, output, call.output)
            return EntryChange(pending.turn_id, call)

        entry = _parse_entry(
            payload, entry_id=f"entry-{line_number}", cwd=self._turn_cwd or self._session_cwd
        )
        if entry is None:
            return None
        if isinstance(entry, Message) and entry.role == "user" and not self._marked_turn:
            self._turn = None
        if isinstance(entry, ToolActivity):
            return self._start_tool(entry, call_id, line_number)
        return self._append_entry(entry, line_number)

    def _start_tool(self, entry: ToolActivity, call_id: object, line_number: int) -> EntryChange:
        key = (call_id, entry.name) if isinstance(call_id, str) else None
        known = self._operations.get(key) if key else None
        if known:
            assert isinstance(known.entry, ToolActivity)
            known.entry.arguments = entry.arguments
            assert isinstance(call_id, str)
            self._pending_calls[call_id] = _PendingToolCall(known.turn_id, known.entry, ())
            return known

        entry.patch_files = recorded_patch(entry.name, entry.arguments)
        commands = recorded_commands(entry.name, entry.arguments)
        if len(commands) == 1:
            entry.command_label = commands[0].command
        elif commands:
            entry.command_label = f"{len(commands)} commands"
        entry.script_preview = (
            self._paginated_history and entry.name == "exec" and bool(commands or entry.patch_files)
        )
        change = self._append_entry(entry, line_number)
        if isinstance(call_id, str):
            self._pending_calls[call_id] = _PendingToolCall(change.turn_id, entry, commands)
            if key and entry.name in ("exec_command", "apply_patch"):
                self._operations[key] = change
        return change

    def _apply_completion(self, payload: dict[str, Any], line_number: int) -> EntryChange | None:
        """Join an exact tool ID, or leave the operation at turn level."""
        if not (parsed := completed_tool(payload.get("item"), f"entry-{line_number}")):
            return None
        tool_id, completion = parsed
        key = (tool_id, completion.name)
        if known := self._operations.get(key):
            entry = known.entry
            assert isinstance(entry, ToolActivity)
            if entry.completion_record == completion.completion_record:
                return None
            entry.completion_record = completion.completion_record
            entry.command_label = completion.command_label
            entry.command_results = completion.command_results
            entry.patch_files = completion.patch_files or entry.patch_files
            entry.patch_output = completion.patch_output
            entry.patch_status = completion.patch_status
            return known

        turn_id = payload.get("turn_id")
        turn = self._protocol_turns.get(turn_id) if isinstance(turn_id, str) else None
        change = self._append_entry(completion, line_number, turn)
        self._operations[key] = change
        return change

    def _append_entry(
        self, entry: Message | ToolActivity, line_number: int, turn: Turn | None = None
    ) -> EntryChange:
        if turn is None:
            if self._turn is None:
                self._turn = Turn(id=f"turn-{line_number}")
            turn = self._turn
        if not turn.entries:
            self.turns.append(turn)
        turn.entries.append(entry)
        return EntryChange(turn.id, entry)


def _decode_record(path: Path, line_number: int, line: bytes) -> dict[str, Any] | None:
    """Decode a JSON record and locate errors in finished lines."""
    if not line.strip():
        return None
    try:
        record = json.loads(line.decode("utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        if not line.endswith(b"\n"):
            return None
        raise ValueError(f"{path}:{line_number}: invalid JSON: {error}") from error
    return record if isinstance(record, dict) else None


def _working_directory(value: object) -> PurePath | None:
    """Keep an absolute workdir using the rollout's path syntax."""
    if not isinstance(value, str) or not value:
        return None
    path = PurePosixPath(value) if value.startswith("/") else PureWindowsPath(value)
    return path if path.is_absolute() else None


def _parse_entry(
    payload: dict[str, Any], entry_id: str, cwd: PurePath | None
) -> Message | ToolActivity | None:
    """Translate a response item that starts a visible transcript entry."""
    item_type = payload.get("type")
    if item_type == "message":
        role = payload.get("role")
        if role not in ("user", "assistant"):
            return None
        message = _message_text(payload)
        if not message:
            return None
        return Message(id=entry_id, role=role, text=message, cwd=cwd)
    if item_type in ("function_call", "custom_tool_call"):
        name = payload.get("name")
        if not isinstance(name, str):
            return None
        arguments = payload.get("arguments" if item_type == "function_call" else "input")
        return ToolActivity(
            id=entry_id,
            name=name,
            arguments=arguments if isinstance(arguments, str) else "",
        )
    return None


def _message_text(payload: dict[str, Any]) -> str:
    """Keep user text while skipping workspace context labeled by Codex."""
    content = payload.get("content")
    metadata = payload.get("internal_chat_message_metadata_passthrough")
    if payload.get("role") == "user" and isinstance(metadata, dict):
        kinds = metadata.get("content_item_kinds")
        if isinstance(content, list) and isinstance(kinds, list) and len(content) == len(kinds):
            content = [
                part for part, kind in zip(content, kinds, strict=True) if kind == "user.text"
            ]
    return _text_blocks(content)


def _text_blocks(content: object) -> str:
    """Join the text parts of a message or structured tool result."""
    if not isinstance(content, list):
        return ""
    return "\n\n".join(
        part["text"]
        for part in content
        if isinstance(part, dict)
        and part.get("type") in ("input_text", "output_text")
        and isinstance(part.get("text"), str)
    )
