"""Read the conversation and tool activity out of a saved Codex rollout."""

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from .transcript import Message, ToolActivity, Turn


def parse_rollout(path: str | Path) -> list[Turn]:
    """Read a saved rollout in conversation order.

    Use record line numbers for IDs so appending a result can fill in a tool
    call without changing its identity. Skip unfamiliar records and an
    unfinished final line. Report invalid JSON on a complete line.
    """
    turns: list[Turn] = []
    turn: Turn | None = None
    marked_turn = False
    pending_calls: dict[str, ToolActivity] = {}

    for line_number, record in _iter_rollout_records(path):
        payload = record.get("payload")
        if not isinstance(payload, dict):
            continue

        record_type = record.get("type")
        item_type = payload.get("type")
        if record_type == "event_msg":
            if item_type == "task_started":
                turn = Turn(id=f"turn-{line_number}")
                marked_turn = True
            elif item_type in ("task_complete", "turn_aborted"):
                turn = None
                marked_turn = False
            continue
        if record_type != "response_item":
            continue

        call_id = payload.get("call_id")
        if item_type in ("function_call_output", "custom_tool_call_output"):
            call = pending_calls.pop(call_id, None) if isinstance(call_id, str) else None
            if call is not None:
                output = payload.get("output")
                call.output = output if isinstance(output, str) else _text_blocks(output)
            continue

        entry = _parse_entry(payload, entry_id=f"entry-{line_number}")
        if entry is None:
            continue
        if isinstance(entry, ToolActivity) and isinstance(call_id, str):
            pending_calls[call_id] = entry
        if isinstance(entry, Message) and entry.role == "user" and not marked_turn:
            turn = None
        if turn is None:
            turn = Turn(id=f"turn-{line_number}")
        if not turn.entries:
            turns.append(turn)
        turn.entries.append(entry)

    return turns


def _iter_rollout_records(path: str | Path) -> Iterator[tuple[int, dict[str, Any]]]:
    """Yield decoded records with their source line numbers."""
    with Path(path).open("rb") as source:
        for line_number, line in enumerate(source, start=1):
            if not line.strip():
                continue
            try:
                record = json.loads(line.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError) as error:
                if not line.endswith(b"\n"):
                    break
                raise ValueError(f"{path}:{line_number}: invalid JSON: {error}") from error
            if isinstance(record, dict):
                yield line_number, record


def _parse_entry(payload: dict[str, Any], entry_id: str) -> Message | ToolActivity | None:
    """Translate a response item that starts a visible transcript entry."""
    item_type = payload.get("type")
    if item_type == "message":
        role = payload.get("role")
        if role not in ("user", "assistant"):
            return None
        message = _message_text(payload)
        if not message:
            return None
        return Message(id=entry_id, role=role, text=message)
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
