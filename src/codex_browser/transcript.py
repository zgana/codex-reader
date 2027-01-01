"""Represent the conversation independently of how Codex records it."""

from dataclasses import dataclass, field
from pathlib import PurePath
from typing import Literal

type TurnStatus = Literal["idle", "active", "unknown"]


@dataclass
class Message:
    """A user prompt or assistant reply shown in the transcript."""

    id: str
    role: Literal["user", "assistant"]
    text: str
    cwd: PurePath | None = None
    state: Literal["final", "draft", "interrupted"] = "final"


@dataclass
class CommandResult:
    """Show a recorded shell command with the output that belongs to it."""

    command: str
    output: str | None
    status: str | None = None


@dataclass(frozen=True)
class PatchLine:
    """Keep a recorded change marker and the exact code that follows it."""

    marker: Literal[" ", "+", "-", "\\"]
    text: str


@dataclass(frozen=True)
class PatchHunk:
    """Show recorded lines together with their optional context anchor."""

    anchor: str | None
    lines: tuple[PatchLine, ...]
    end_of_file: bool = False


@dataclass(frozen=True)
class FilePatch:
    """Show the proposed or recorded changes for one file."""

    operation: Literal["Add", "Update", "Delete", "Move"]
    path: str
    hunks: tuple[PatchHunk, ...] = ()
    destination: str | None = None
    raw_diff: str | None = None


@dataclass
class ToolActivity:
    """A tool call whose result can be attached when it arrives."""

    id: str
    name: str
    arguments: str
    output: str | None = None
    command_label: str | None = None
    command_results: tuple[CommandResult, ...] = ()
    patch_files: tuple[FilePatch, ...] = ()
    patch_output: str | None = None
    patch_status: str | None = None
    completion_record: str | None = None
    script_preview: bool = False


@dataclass
class Turn:
    """Keep messages and tool calls together in the order they began."""

    id: str
    entries: list[Message | ToolActivity] = field(default_factory=list)
