"""Read the completed operations Codex records for its UI."""

import json
import shlex
from pathlib import PureWindowsPath
from typing import Any

from .patches import completed_files
from .transcript import CommandResult, ToolActivity


def completed_tool(item: object, entry_id: str) -> tuple[str, ToolActivity] | None:
    """Build an operation from recorded facts without assigning it to a script."""
    if not isinstance(item, dict) or not isinstance(item_id := item.get("id"), str) or not item_id:
        return None
    status = item.get("status")
    status = status.replace("_", " ").capitalize() if isinstance(status, str) else None
    if item.get("type") == "CommandExecution":
        argv = item.get("command")
        if not isinstance(argv, list) or not argv or not all(isinstance(arg, str) for arg in argv):
            return None
        command = _display_command(argv)
        output = item.get("aggregated_output")
        if type(exit_code := item.get("exit_code")) is int:
            status = f"Exit {exit_code}"
        result = CommandResult(command, output if isinstance(output, str) else None, status)
        entry = ToolActivity(
            entry_id, "exec_command", "", command_label=command, command_results=(result,)
        )
    elif item.get("type") == "FileChange":
        entry = ToolActivity(
            entry_id,
            "apply_patch",
            "",
            patch_files=completed_files(item.get("changes")),
            patch_output=_patch_output(item),
            patch_status=status,
        )
    else:
        return None
    entry.completion_record = json.dumps(item, indent=2)
    return item_id, entry


def _display_command(argv: list[str]) -> str:
    """Show the script passed to a standard shell, or the full argument vector."""
    if (
        len(argv) == 3
        and argv[1] in ("-c", "-lc")
        and PureWindowsPath(argv[0]).name in ("bash", "zsh", "sh", "dash", "ksh")
    ):
        return argv[2]
    return shlex.join(argv)


def _patch_output(item: dict[str, Any]) -> str | None:
    """Keep both output streams when the file-change item contains them."""
    return (
        "\n\n".join(
            text for key in ("stdout", "stderr") if isinstance(text := item.get(key), str) and text
        )
        or None
    )
