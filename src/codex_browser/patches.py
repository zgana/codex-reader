"""Read proposed file changes from apply_patch calls in the rollout."""

import re
from itertools import dropwhile

from .exec_script import (
    EXEC_OUTPUT,
    JS_STRING,
    JS_TEMPLATE,
    decode_js_string,
    exec_source,
    output_blocks,
)
from .transcript import FilePatch, PatchHunk, PatchLine

_PATCH_SCRIPT = re.compile(
    rf"text\s*\(\s*await\s+tools\.apply_patch\s*\(\s*({JS_STRING}|{JS_TEMPLATE})\s*,?\s*\)\s*\)\s*;?"
)
_FILE_HEADER = re.compile(r"\*\*\* (Add|Update|Delete) File: (.+)")
_MOVE = "*** Move to: "
_EOF = "*** End of File"
_ENVIRONMENT = "*** Environment ID: "


def recorded_patch(name: str, arguments: str) -> tuple[FilePatch, ...]:
    """Recognize direct calls and standalone literal exec wrappers."""
    if name == "apply_patch":
        return _parse_patch(arguments)
    if (
        name == "exec"
        and (call := _PATCH_SCRIPT.fullmatch(exec_source(arguments)))
        and (patch := decode_js_string(call[1]))
    ):
        return _parse_patch(patch)
    return ()


def patch_output(name: str, raw_output: object, output: str) -> str:
    """Show the response without exec metadata when its result is identifiable."""
    if name == "exec":
        blocks = output_blocks(raw_output)
        if blocks and (header := EXEC_OUTPUT.fullmatch(blocks[0])):
            if header["status"] == "completed" and blocks[1:] == ["{}"]:
                return "Patch call completed."
            if header["status"] == "failed":
                return "\n\n".join(blocks[1:]).strip() or "Patch call failed."
    return output if output.strip() else "No output"


def completed_files(changes: object) -> tuple[FilePatch, ...]:
    """Translate recorded file changes, including the tool's numbered unified hunks."""
    if not isinstance(changes, dict):
        return ()
    files = []
    for path, change in changes.items():
        if not isinstance(path, str) or not isinstance(change, dict):
            continue
        match change.get("type"):
            case "add" | "delete":
                added = change["type"] == "add"
                content = change.get("content")
                hunks = ()
                if isinstance(content, str) and content:
                    lines = tuple(
                        PatchLine("+" if added else "-", line)
                        for line in content.removesuffix("\n").split("\n")
                    )
                    hunks = (PatchHunk(None, lines),)
                files.append(FilePatch("Add" if added else "Delete", path, hunks))
            case "update":
                destination = change.get("move_path")
                destination = destination if isinstance(destination, str) and destination else None
                diff = change.get("unified_diff")
                hunks = ()
                if isinstance(diff, str) and diff:
                    lines = diff.removesuffix("\n").split("\n")
                    if (
                        len(lines) >= 2
                        and lines[0].startswith("--- ")
                        and lines[1].startswith("+++ ")
                    ):
                        lines = lines[2:]
                    hunks = _update_hunks(lines, unified=True)
                files.append(
                    FilePatch(
                        "Move" if destination else "Update",
                        path,
                        hunks,
                        destination,
                        diff if not hunks and isinstance(diff, str) and diff else None,
                    )
                )
    return tuple(files)


def _parse_patch(source: str) -> tuple[FilePatch, ...]:
    """Parse the recorded patch as written, without looking up file contents."""
    lines = source.strip().replace("\r\n", "\n").split("\n")
    if len(lines) < 3 or lines[0] != "*** Begin Patch" or lines[-1] != "*** End Patch":
        return ()

    sections: list[tuple[int, re.Match[str]]] = []
    first_file = 2 if lines[1].startswith(_ENVIRONMENT) else 1
    for index in range(first_file, len(lines) - 1):
        line = lines[index]
        if match := _FILE_HEADER.fullmatch(line):
            sections.append((index, match))
        elif not sections and line.strip():
            return ()
    if not sections:
        return ()

    files = []
    ends = [index for index, _ in sections[1:]] + [len(lines) - 1]
    for (index, header), end in zip(sections, ends, strict=True):
        operation, path = header.groups()
        if (
            not path.strip()
            or (file := _file_patch(operation, path, lines[index + 1 : end])) is None
        ):
            return ()
        files.append(file)
    return tuple(files)


def _file_patch(operation: str, path: str, body: list[str]) -> FilePatch | None:
    if operation == "Delete":
        return None if any(line.strip() for line in body) else FilePatch("Delete", path)
    if operation == "Add":
        added = []
        for line in body:
            if line.startswith("+"):
                added.append(PatchLine("+", line[1:]))
            elif line.strip():
                return None
        hunks = (PatchHunk(None, tuple(added)),) if added else ()
        return FilePatch("Add", path, hunks)

    body = list(dropwhile(lambda line: not line, body))
    destination = None
    if body and body[0].startswith(_MOVE):
        destination = body[0][len(_MOVE) :]
        if not destination.strip():
            return None
        body = body[1:]
    if destination and not any(line.strip() for line in body):
        return FilePatch("Move", path, destination=destination)
    if not (hunks := _update_hunks(body)):
        return None
    return FilePatch("Move" if destination else "Update", path, hunks, destination)


def _update_hunks(body: list[str], *, unified: bool = False) -> tuple[PatchHunk, ...]:
    hunks = []
    lines: list[PatchLine] = []
    anchor = None
    at_end = False
    for line in body:
        if line == "@@" or line.startswith("@@ "):
            if anchor is not None and not lines:
                return ()
            if lines:
                hunks.append(PatchHunk(anchor, tuple(lines), at_end))
            anchor = line
            lines = []
            at_end = False
        elif unified and line == r"\ No newline at end of file" and lines:
            lines.append(PatchLine("\\", line[1:]))
        elif not unified and line == _EOF and lines and not at_end:
            at_end = True
        elif line == "" and (at_end or (anchor is None and not lines)):
            continue
        elif at_end:
            return ()
        else:
            match line[:1]:
                case "+":
                    lines.append(PatchLine("+", line[1:]))
                case "-":
                    lines.append(PatchLine("-", line[1:]))
                case "" | " ":
                    lines.append(PatchLine(" ", line[1:]))
                case _:
                    return ()
    if not lines:
        return ()
    hunks.append(PatchHunk(anchor, tuple(lines), at_end))
    return tuple(hunks)
