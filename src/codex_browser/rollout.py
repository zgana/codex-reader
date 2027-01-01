"""Read conversations and tool activity from saved or growing Codex rollouts."""

import json
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from os import fsencode
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath
from sys import maxsize
from time import time
from typing import Any, BinaryIO
from urllib.parse import quote_from_bytes

from .app_server import AppServerEvent, AssistantEvent
from .commands import RecordedCommand, command_results, recorded_commands
from .completions import completed_tool
from .patches import patch_output, recorded_patch
from .rollout_files import (
    CompressedRolloutError,
    is_compressed_rollout,
    is_session_rollout,
    open_rollout_stream,
    plain_rollout_path,
    resolve_session_rollout,
    rollout_id,
    rollout_paths,
)
from .streaming import AssistantStream
from .transcript import Message, ToolActivity, Turn, TurnStatus

_MAX_HEADER_BYTES = 512 * 1024
_TURN_QUIET_SECONDS = 120


class _MalformedRecord(ValueError):
    """Identify a line that cannot be decoded as a rollout record."""


@dataclass(frozen=True)
class HistoryBase:
    """Keep the physical source ID and the exclusive bounds recorded by Codex."""

    rollout_id: str | None
    end_ordinal: int | None
    byte_offset: int | None

    @classmethod
    def from_value(cls, value: object) -> HistoryBase | None:
        """Distinguish a missing base from an invalid reference."""
        if value is None:
            return None
        if not isinstance(value, dict):
            return cls(None, None, None)
        end = value.get("end_ordinal_exclusive")
        offset = value.get("end_byte_offset")
        return cls(
            _session_text(value.get("thread_id")),
            end if type(end) is int and end > 0 else None,
            offset if type(offset) is int and offset > 0 else None,
        )


@dataclass(frozen=True)
class SessionMetadata:
    """Identify a thread, its starting working directory, and its review status."""

    thread_id: str | None = None
    cwd: PurePath | None = None
    guardian_review: bool = False
    history_base: HistoryBase | None = None

    @classmethod
    def from_record(cls, record: dict[str, Any] | None) -> SessionMetadata:
        """Read the session metadata when a record is the rollout header."""
        if (
            record is not None
            and record.get("type") == "session_meta"
            and isinstance(payload := record.get("payload"), dict)
        ):
            return cls.from_payload(payload)
        return cls()

    @classmethod
    def from_payload(cls, payload: dict[str, Any]) -> SessionMetadata:
        """Read optional session fields in the same way for the list and reader."""
        thread_id = (_session_text(payload.get("id")) or "").strip()
        cwd = _session_text(payload.get("cwd"))
        return cls(
            thread_id or None,
            _working_directory(cwd),
            _is_guardian_review(payload),
            HistoryBase.from_value(payload.get("history_base")),
        )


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
    with open_rollout_stream(path) as source:
        line = source.readline(_MAX_HEADER_BYTES)
    if len(line) == _MAX_HEADER_BYTES and not line.endswith(b"\n"):
        return SessionMetadata()
    try:
        return SessionMetadata.from_record(_decode_record(path, 1, line))
    except _MalformedRecord:
        return SessionMetadata()


def parse_rollout(path: str | Path) -> list[Turn]:
    """Read a saved rollout in conversation order.

    Accept a valid final record even if the saved file ends without a newline.
    Report invalid JSON on lines that end with a newline.
    """
    reader = RolloutReader(path)
    reader.read_appended(saved=True)
    if reader._record_errors:
        raise ValueError(reader._record_errors[0])
    return reader.turns


@dataclass(frozen=True)
class EntryChange:
    """Identify an entry that was inserted or updated in its turn."""

    turn_id: str
    entry: Message | ToolActivity


@dataclass(frozen=True)
class _PendingToolCall:
    """Keep the original entry and its command print order until the result arrives."""

    turn_id: str
    entry: ToolActivity
    commands: tuple[RecordedCommand, ...]


class RolloutReader:
    """Replay inherited history and follow writes to the selected rollout.

    Hold partial lines from a growing file until the next read. A compressed
    archive is saved history, so decode it once and reuse its parsed contents.
    """

    def __init__(self, path: str | Path, *, streaming: bool = False) -> None:
        self.changes: list[EntryChange] = []
        self._ancestry_notice: str | None = None
        self._record_errors: list[str] = []
        self._path = Path(path)
        self._compressed = is_compressed_rollout(self._path)
        self._finished = False
        self._has_read = False
        self._streaming = streaming
        self._parser = _RolloutParser(self._path, streaming=streaming)
        self._offset = 0
        self._line_number = 0
        self._partial_line = b""
        self._awaiting_saved_newline = False

    @property
    def history_notice(self) -> str | None:
        """Explain missing history and locate any skipped rollout records."""
        notices = [self._ancestry_notice] if self._ancestry_notice else []
        notices.extend(self._record_errors)
        return "\n".join(notices) or None

    @property
    def turns(self) -> list[Turn]:
        """Expose the current transcript, which the reader updates in place."""
        return self._parser.turns

    @property
    def thread_id(self) -> str | None:
        """Identify the thread even if the rollout file was moved or renamed."""
        return self._parser.thread_id

    @property
    def turn_status(self) -> TurnStatus:
        """Report current turn activity even when no bytes have been appended."""
        return self._parser.turn_status

    def read_appended(self, *, saved: bool = False) -> None:
        """Apply newly finished records, reading from the last byte seen.

        On the initial read of saved history, also accept a valid record at
        EOF. If the file later grows, its closing newline belongs to that
        record and must not advance the physical line number again.
        """
        if self._finished:
            return
        accept_saved_tail = self._compressed or (saved and self._offset == 0)
        observed_at = time() if self._has_read else None
        with open_rollout_stream(self._path) as source:
            if self._offset:
                source.seek(self._offset)
            for appended in source:
                line = self._partial_line + appended
                if not line.endswith(b"\n"):
                    self._partial_line = line
                    self._offset += len(appended)
                    break
                if self._awaiting_saved_newline:
                    self._awaiting_saved_newline = False
                    if line.strip(b" \t\r\n"):
                        self._record_errors.append(
                            f"Unexpected data after a saved record at {self._path}:{self._line_number}."
                        )
                else:
                    self._read_line(line, terminated=True, observed_at=observed_at)
                self._partial_line = b""
                self._offset += len(appended)
            if (
                accept_saved_tail
                and self._partial_line
                and self._read_line(self._partial_line, terminated=False)
            ):
                self._partial_line = b""
                self._awaiting_saved_newline = not self._compressed
        self._finished = self._compressed
        self._has_read = True
        self.changes.extend(self._parser.assistant_changes())

    def observe_assistant(self, event: AppServerEvent) -> None:
        """Publish stream updates through the same cursor as rollout records."""
        self._parser.observe_assistant(event)
        self.changes.extend(self._parser.assistant_changes())

    def _read_line(
        self, line: bytes, *, terminated: bool, observed_at: float | None = None
    ) -> bool:
        """Consume a finished line and remember a diagnostic if it is malformed."""
        number = self._line_number + 1
        try:
            record = _decode_record(self._path, number, line)
        except _MalformedRecord as error:
            if not terminated:
                return False
            self._record_errors.append(f"Skipped malformed rollout record at {error}")
            record = None
        if record is None and not terminated:
            return False
        if number == 1:
            self._read_history(SessionMetadata.from_record(record))
        if record is not None:
            change = self._parser.read_record(record, number, observed_at=observed_at)
            if change is not None:
                self.changes.append(change)
        self._line_number = number
        return True

    def _read_history(self, header: SessionMetadata) -> None:
        """Read ancestor prefixes once and keep later ranges if an older one fails."""
        if header.history_base is None:
            return
        prefixes, self._ancestry_notice = _history_prefixes(self._path, header.history_base)
        for prefix in reversed(prefixes):
            try:
                self._read_prefix(prefix)
            except (OSError, ValueError, RecursionError) as error:
                self._ancestry_notice = f"Partial history. {error}"
                self._parser = _RolloutParser(self._path, streaming=self._streaming)
                self.changes.clear()
        self._parser.start_segment(self._path)
        self._parser.thread_id = header.thread_id

    def _read_prefix(self, prefix: _HistoryPrefix) -> None:
        """Apply records only when their byte and ordinal bounds agree."""
        self._parser.start_segment(prefix.path)
        with open_rollout_stream(prefix.path) as source:
            for number, (line, ordinal) in enumerate(prefix.records(source), start=1):
                record = _decode_record(prefix.path, number, line)
                recorded = record.get("ordinal") if record is not None else None
                if type(recorded) is not int or recorded != ordinal:
                    raise ValueError(
                        f"Invalid history cutoff in {prefix.path.name} at line {number}. "
                        f"Expected ordinal {ordinal}."
                    )
                assert record is not None
                if (change := self._parser.read_record(record, number)) is not None:
                    self.changes.append(change)


@dataclass(frozen=True)
class _HistoryPrefix:
    """Describe the part of one ancestor inherited by the selected rollout."""

    path: Path
    start_ordinal: int
    end_ordinal: int
    byte_offset: int

    def records(self, source: BinaryIO) -> Iterator[tuple[bytes, int]]:
        """Stop at the recorded offset in the decoded JSONL stream."""
        remaining = self.byte_offset
        if self.start_ordinal < self.end_ordinal:
            for ordinal in range(self.start_ordinal, self.end_ordinal):
                line = source.readline(min(remaining, maxsize))
                if not line.endswith(b"\n"):
                    break
                remaining -= len(line)
                yield line, ordinal
            else:
                if remaining == 0:
                    return
        raise ValueError(f"Invalid history cutoff in {self.path.name}.")


def _history_prefixes(
    path: Path, base: HistoryBase | None
) -> tuple[list[_HistoryPrefix], str | None]:
    """Find each physical ancestor near the selected file, newest first."""
    path = path.resolve()
    managed = {"sessions", "archived_sessions"}
    root = next((parent for parent in path.parents if parent.name in managed), None)
    roots = sorted(root.with_name(name) for name in managed) if root else [path.parent]
    paths = [
        (directory, candidate)
        for directory in roots
        for candidate in rollout_paths(directory, recursive=root is not None)
    ]
    prefixes = []
    seen = {plain_rollout_path(path)}
    while base is not None:
        if base.rollout_id is None or base.end_ordinal is None or base.byte_offset is None:
            return prefixes, "Partial history. Invalid history cutoff in the continuation header."
        matches: dict[Path, SessionMetadata] = {}
        compressed_error = None
        suffixes = (f"-{base.rollout_id}.jsonl", f"_{base.rollout_id}.jsonl")
        for directory, candidate in paths:
            if not plain_rollout_path(candidate).name.endswith(suffixes):
                continue
            try:
                source = resolve_session_rollout(directory, candidate.relative_to(directory))
                session = read_session_header(source)
            except CompressedRolloutError as error:
                compressed_error = error
            except OSError, ValueError, RecursionError:
                continue
            else:
                if rollout_id(source, session.thread_id) == base.rollout_id:
                    matches[source] = session
        if not matches:
            if compressed_error is not None:
                return prefixes, f"Partial history. {compressed_error}"
            return prefixes, f"Partial history. Missing source rollout {base.rollout_id}."
        if len(matches) > 1:
            return prefixes, f"Partial history. Multiple source rollouts match {base.rollout_id}."
        ancestor, session = next(iter(matches.items()))
        identity = plain_rollout_path(ancestor)
        if identity in seen:
            return [], f"Partial history. Cycle in rollout ancestry at {ancestor.name}."
        seen.add(identity)
        parent = session.history_base
        start = parent.end_ordinal if parent is not None else 0
        if start is None:
            return prefixes, f"Partial history. Invalid history cutoff in {ancestor.name}."
        prefixes.append(_HistoryPrefix(ancestor, start, base.end_ordinal, base.byte_offset))
        base = parent
    return prefixes, None


@dataclass
class _ActiveTurn:
    """Track the latest marked turn and when Reader last saw progress for it."""

    turn: Turn
    protocol_id: str | None
    last_progress: float = float("-inf")

    def observe(self, timestamp: object, observed_at: float | None) -> None:
        """Use recorded time, or observation time for an undated live append."""
        when = observed_at
        if isinstance(timestamp, str):
            try:
                recorded = datetime.fromisoformat(timestamp)
            except ValueError:
                pass
            else:
                if recorded.tzinfo is not None:
                    when = min(recorded.timestamp(), time())
        if when is not None:
            self.last_progress = max(self.last_progress, when)


class _RolloutParser:
    """Build turns and keep pending tool calls available for later results.

    Use the rollout filename and physical line number to identify records.
    A continuation can retain anchors into an ancestor without reusing the
    identities of records it replaced.
    """

    def __init__(self, path: Path, *, streaming: bool) -> None:
        self.turns: list[Turn] = []
        self.thread_id: str | None = None
        self.start_segment(path)
        self._session_cwd: PurePath | None = None
        self._pending_calls: dict[str, _PendingToolCall] = {}
        self._protocol_turns: dict[str, Turn] = {}
        self._operations: dict[tuple[str, str], EntryChange] = {}
        self._paginated_history = False
        self._assistant_stream = AssistantStream() if streaming else None

    def start_segment(self, path: Path) -> None:
        """Start a physical file with its own entry IDs and turn context."""
        self._source_prefix = ""
        if is_session_rollout(path):
            stem = plain_rollout_path(path).stem.removeprefix("rollout-")
            filename = quote_from_bytes(fsencode(stem), safe="")
            self._source_prefix = f"{filename}-"
        self._turn: Turn | None = None
        self._active_turn: _ActiveTurn | None = None
        self._turn_cwd: PurePath | None = None

    @property
    def turn_status(self) -> TurnStatus:
        """Distinguish a quiet unfinished turn from a finished turn."""
        stream = self._assistant_stream
        if self._active_turn is None:
            if stream is None or stream.current_turn is None:
                return "idle"
            last_progress = stream.last_progress
        else:
            if stream is not None and self._active_turn.protocol_id in stream.ended_turns:
                return "idle"
            last_progress = self._active_turn.last_progress
        return "active" if time() - last_progress < _TURN_QUIET_SECONDS else "unknown"

    def observe_assistant(self, event: AppServerEvent) -> None:
        """Track streaming activity even if there is no complete prefix to display."""
        stream = self._assistant_stream
        if stream is None:
            return
        observed_at = time()
        stream.receive(event, observed_at)
        if (
            isinstance(event, AssistantEvent)
            and self._active_turn is not None
            and self._active_turn.protocol_id == event.turn_id
        ):
            self._active_turn.observe(None, observed_at)

    def assistant_changes(self) -> Iterator[EntryChange]:
        """Place new replies inside their recorded turn as soon as it is available."""
        if self._assistant_stream is None:
            return
        for protocol_id, message, already_visible in self._assistant_stream.changes(
            self._protocol_turns.keys()
        ):
            turn = self._protocol_turns[protocol_id]
            if already_visible:
                yield EntryChange(turn.id, message)
            else:
                turn_cwd = self._turn_cwd if self._turn is turn else None
                message.cwd = turn_cwd or self._session_cwd
                yield self._append_entry(message, message.id, turn)

    def read_record(
        self, record: dict[str, Any], line_number: int, *, observed_at: float | None = None
    ) -> EntryChange | None:
        """Process a record and report any change to the displayed transcript."""
        position = f"{self._source_prefix}{line_number}"
        payload = record.get("payload")
        if not isinstance(payload, dict):
            return None

        record_type = record.get("type")
        item_type = payload.get("type")
        turn_id = payload.get("turn_id")
        if not isinstance(turn_id, str) or not turn_id:
            turn_id = None
        if record_type == "session_meta":
            session = SessionMetadata.from_payload(payload)
            if self.thread_id is None:
                self.thread_id = session.thread_id
            self._session_cwd = session.cwd
            self._paginated_history = payload.get("history_mode") == "paginated"
            return None
        if record_type == "event_msg" and item_type in (
            "task_started",
            "task_complete",
            "turn_aborted",
        ):
            self._apply_lifecycle(
                item_type, turn_id, position, record.get("timestamp"), observed_at
            )
            return None

        change = None
        if record_type == "turn_context":
            if self._active_turn is None or self._matches_active_turn(turn_id):
                self._turn_cwd = _working_directory(payload.get("cwd"))
        elif record_type == "event_msg" and item_type == "item_completed":
            change = self._apply_completion(payload, position)
        elif record_type == "response_item":
            change = self._apply_response(payload, position)
        if self._active_turn is not None and self._is_turn_progress(
            record_type, item_type, turn_id, change
        ):
            self._active_turn.observe(record.get("timestamp"), observed_at)
        return change

    def _apply_lifecycle(
        self,
        event: str,
        turn_id: str | None,
        position: str,
        timestamp: object,
        observed_at: float | None,
    ) -> None:
        """Let the latest start own turn grouping and activity until it ends."""
        if event == "task_started":
            self._turn = Turn(id=f"turn-{position}")
            self._active_turn = _ActiveTurn(self._turn, turn_id)
            self._active_turn.observe(timestamp, observed_at)
            if turn_id is not None:
                self._protocol_turns[turn_id] = self._turn
            self._turn_cwd = None
        else:
            if self._assistant_stream is not None:
                ended_id = turn_id or (self._active_turn.protocol_id if self._active_turn else None)
                if ended_id is not None:
                    self._assistant_stream.finish_turn(
                        ended_id, interrupted=event == "turn_aborted"
                    )
            if self._active_turn is None or self._matches_active_turn(turn_id):
                self._turn = None
                self._active_turn = None
                self._turn_cwd = None

    def _matches_active_turn(self, turn_id: str | None) -> bool:
        """Associate legacy records without a turn ID with the current marked turn."""
        assert self._active_turn is not None
        return turn_id is None or turn_id == self._active_turn.protocol_id

    def _is_turn_progress(
        self,
        record_type: object,
        item_type: object,
        turn_id: str | None,
        change: EntryChange | None,
    ) -> bool:
        """Keep late tool results and records for earlier turns out of the activity clock."""
        assert self._active_turn is not None
        if turn_id is not None:
            return self._matches_active_turn(turn_id)
        if change is not None:
            return change.turn_id == self._active_turn.turn.id
        return (
            record_type == "turn_context"
            or (record_type == "response_item" and item_type == "reasoning")
            or (
                record_type == "event_msg"
                and item_type in ("token_count", "raw_response_completed")
            )
        )

    def _apply_response(self, payload: dict[str, Any], position: str) -> EntryChange | None:
        """Add a model-visible entry or attach a result to its original call."""
        call_id = payload.get("call_id")
        if payload.get("type") in ("function_call_output", "custom_tool_call_output"):
            return self._apply_tool_output(call_id, payload.get("output"))

        entry = _parse_entry(
            payload, entry_id=f"entry-{position}", cwd=self._turn_cwd or self._session_cwd
        )
        if entry is None:
            return None
        if isinstance(entry, Message) and entry.role == "user" and self._active_turn is None:
            self._turn = None
        if isinstance(entry, ToolActivity):
            return self._start_tool(entry, call_id, position)
        if entry.role == "assistant" and self._assistant_stream is not None:
            return self._record_assistant(entry, payload, position)
        return self._append_entry(entry, position)

    def _record_assistant(
        self, entry: Message, payload: dict[str, Any], position: str
    ) -> EntryChange | None:
        """Use the same turn and item IDs as the live source when the rollout has them."""
        assert self._assistant_stream is not None
        metadata = payload.get("internal_chat_message_metadata_passthrough")
        turn_id = _session_text(payload.get("turn_id"))
        if turn_id is None and isinstance(metadata, dict):
            turn_id = _session_text(metadata.get("turn_id"))
        if turn_id is None and self._active_turn is not None:
            turn_id = self._active_turn.protocol_id
        item_id = _session_text(payload.get("id"))
        turn = self._protocol_turns.get(turn_id) if turn_id is not None else None
        if turn_id is None or item_id is None or turn is None:
            return self._append_entry(entry, position)
        message = self._assistant_stream.record(turn_id, item_id, entry)
        return self._append_entry(message, position, turn) if message is not None else None

    def _apply_tool_output(self, call_id: object, output: object) -> EntryChange | None:
        """Keep model-visible output while preferring structured results in the preview."""
        pending = self._pending_calls.pop(call_id, None) if isinstance(call_id, str) else None
        if pending is None:
            return None
        call = pending.entry
        call.output = output if isinstance(output, str) else _text_blocks(output)
        if call.completion_record is None:
            call.command_results = command_results(pending.commands, output, call.output)
            if call.patch_files:
                call.patch_output = patch_output(call.name, output, call.output)
        return EntryChange(pending.turn_id, call)

    def _start_tool(self, entry: ToolActivity, call_id: object, position: str) -> EntryChange:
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
        change = self._append_entry(entry, position)
        if isinstance(call_id, str):
            self._pending_calls[call_id] = _PendingToolCall(change.turn_id, entry, commands)
            if key and entry.name in ("exec_command", "apply_patch"):
                self._operations[key] = change
        return change

    def _apply_completion(self, payload: dict[str, Any], position: str) -> EntryChange | None:
        """Join an exact tool ID, or leave the operation at turn level."""
        if not (parsed := completed_tool(payload.get("item"), f"entry-{position}")):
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
        change = self._append_entry(completion, position, turn)
        self._operations[key] = change
        return change

    def _append_entry(
        self, entry: Message | ToolActivity, position: str, turn: Turn | None = None
    ) -> EntryChange:
        if turn is None:
            if self._turn is None:
                self._turn = Turn(id=f"turn-{position}")
            turn = self._turn
        if not turn.entries:
            self.turns.append(turn)
        turn.entries.append(entry)
        return EntryChange(turn.id, entry)


def _decode_record(path: Path, line_number: int, line: bytes) -> dict[str, Any] | None:
    """Decode one JSON object and locate any decoding error."""
    if not line.strip():
        return None
    try:
        record = json.loads(line.decode("utf-8"))
    except (ValueError, RecursionError) as error:
        raise _MalformedRecord(f"{path}:{line_number}: invalid JSON: {error}") from error
    if not isinstance(record, dict):
        raise _MalformedRecord(f"{path}:{line_number}: expected a JSON object.")
    return record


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
