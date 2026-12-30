"""Represent the conversation independently of how Codex records it."""

from dataclasses import dataclass, field
from pathlib import PurePath
from typing import Literal


@dataclass
class Message:
    """A user prompt or assistant reply shown in the transcript."""

    id: str
    role: Literal["user", "assistant"]
    text: str
    cwd: PurePath | None = None


@dataclass
class ToolActivity:
    """A tool call whose result can be attached when it arrives."""

    id: str
    name: str
    arguments: str
    output: str | None = None


@dataclass
class Turn:
    """Keep messages and tool calls together in the order they began."""

    id: str
    entries: list[Message | ToolActivity] = field(default_factory=list)
