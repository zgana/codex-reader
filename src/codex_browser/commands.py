"""Recognize shell calls whose rollout outputs can be paired with their commands."""

import json
import re
from dataclasses import dataclass
from typing import Any, Literal, TypeGuard

from .transcript import CommandResult

_IDENTIFIER = r"[A-Za-z_$][A-Za-z0-9_$]*"
_STRING = r'"(?:[^"\\\r\n]|\\[^\r\n])*"'
_TEMPLATE = r"`(?:[^`\\$]|\$(?!\{)|\\[^\r\n])*`"
_KEY = rf"(?:{_IDENTIFIER}|{_STRING})"
_VALUE = rf"(?:{_STRING}|{_TEMPLATE}|-?\d+(?:\.\d+)?|true|false|null)"
_OPTION = rf"{_KEY}\s*:\s*{_VALUE}"
_TOOL_CALL = (
    rf"tools\.exec_command\s*\(\s*\{{\s*"
    rf"(?P<options>{_OPTION}(?:\s*,\s*{_OPTION})*)\s*,?\s*\}}\s*\)"
)
_CALL = re.compile(_TOOL_CALL)
_OPTIONS = re.compile(rf"(?P<key>{_KEY})\s*:\s*(?P<value>{_VALUE})")
_INLINE = re.compile(rf"text\s*\(\s*await\s+(?P<call>{_TOOL_CALL})\s*\)\s*;?")
_ASSIGNED = re.compile(
    rf"const\s+(?P<result>{_IDENTIFIER})\s*=\s*await\s+(?P<call>{_TOOL_CALL})"
    r"(?:\s*;\s*|[^\S\n]*\n\s*)text\s*\(\s*(?P=result)(?P<output>\.output)?\s*\)\s*;?"
)
_PROMISE = r"await\s+Promise\.(?P<mode>allSettled|all)\s*\(\s*\[(?P<calls>[\s\S]+)\]\s*\)"
_PRINT = r"\s*text\s*\(\s*(?P=value)\s*\)\s*;?"
_PARALLEL = (
    re.compile(
        rf"const\s+(?P<results>{_IDENTIFIER})\s*=\s*{_PROMISE}"
        rf"\s*;?\s*for\s*\(\s*const\s+(?P<value>{_IDENTIFIER})\s+of\s+(?P=results)\s*\){_PRINT}"
    ),
    re.compile(rf"for\s*\(\s*const\s+(?P<value>{_IDENTIFIER})\s+of\s+{_PROMISE}\s*\){_PRINT}"),
)
_EXEC_HEADER = re.compile(r"Script completed\nWall time \d+(?:\.\d+)? seconds\nOutput:\n")
_TEMPLATE_ESCAPE = re.compile(r'\\[^\r\n]|["\x00-\x1f]')
_SURROGATE = re.compile(r"[\ud800-\udfff]")


@dataclass(frozen=True)
class RecordedCommand:
    """Remember how an accepted command call prints its result."""

    command: str
    format: Literal["direct", "exec", "settled", "output"]


def recorded_commands(name: str, arguments: str) -> tuple[RecordedCommand, ...]:
    """Accept scripts that print exactly one result for each command in call order.

    Treat the JavaScript as text. Recognize literal shell calls printed in
    sequence or iterated from a Promise result array, whose order comes from the
    input array. Computed arguments and other scripts keep their generic view.
    """
    if name == "exec_command":
        options = _json_object(arguments)
        command = options.get("cmd") if options else None
        return (RecordedCommand(command, "direct"),) if _has_command(command) else ()
    if name != "exec":
        return ()

    source = arguments.strip()
    if source.startswith("// @exec:"):
        source = source.partition("\n")[2].lstrip()

    for pattern in _PARALLEL:
        if match := pattern.fullmatch(source):
            result_format = "settled" if match["mode"] == "allSettled" else "exec"
            return _parallel_commands(match["calls"], result_format)

    commands = []
    while source:
        inline = _INLINE.match(source)
        match = inline or _ASSIGNED.match(source)
        if not match or not (command := _command_option(match["options"])):
            return ()
        result_format = "output" if inline is None and match["output"] else "exec"
        commands.append(RecordedCommand(command, result_format))
        source = source[match.end() :].lstrip()
    return tuple(commands)


def _parallel_commands(
    source: str, result_format: Literal["exec", "settled"]
) -> tuple[RecordedCommand, ...]:
    commands = []
    source = source.lstrip()
    while source:
        if not (match := _CALL.match(source)) or not (command := _command_option(match["options"])):
            return ()
        commands.append(RecordedCommand(command, result_format))
        source = source[match.end() :].lstrip()
        if source and not source.startswith(","):
            return ()
        source = source[1:].lstrip()
    return tuple(commands)


def _command_option(options: str) -> str | None:
    commands = [
        match["value"]
        for match in _OPTIONS.finditer(options)
        if match["key"] == "cmd" or _read_json(match["key"]) == "cmd"
    ]
    if len(commands) != 1:
        return None
    literal = commands[0]
    if literal.startswith("`"):
        body = literal[1:-1].replace("\r\n", "\n").replace("\r", "\n")
        literal = '"' + _TEMPLATE_ESCAPE.sub(_template_escape_as_json, body) + '"'
    value = _read_json(literal)
    return value if _has_command(value) else None


def _template_escape_as_json(match: re.Match[str]) -> str:
    value = match[0]
    if value in (r"\`", r"\$"):
        return value[1:]
    return value if value.startswith("\\") else json.dumps(value)[1:-1]


def _has_command(value: object) -> TypeGuard[str]:
    return isinstance(value, str) and bool(value.strip()) and not _SURROGATE.search(value)


def command_results(
    commands: tuple[RecordedCommand, ...], raw_output: object, output: str
) -> tuple[CommandResult, ...]:
    """Pair complete result blocks, falling back for missing or unexpected blocks."""
    if not commands:
        return ()
    blocks = _output_blocks(raw_output)
    if commands[0].format == "direct":
        if isinstance(raw_output, str) or blocks:
            return (CommandResult(commands[0].command, output),)
        return ()
    if len(blocks) != len(commands) + 1 or not _EXEC_HEADER.fullmatch(blocks[0]):
        return ()

    results = []
    for call, block in zip(commands, blocks[1:], strict=True):
        if call.format == "output":
            results.append(CommandResult(call.command, block))
        elif result := _exec_result(call, block):
            results.append(result)
        else:
            return ()
    return tuple(results)


def _output_blocks(output: object) -> list[str]:
    """Keep result boundaries and reject formats that would lose a block."""
    if not isinstance(output, list):
        return []
    texts = []
    for block in output:
        if not isinstance(block, dict) or block.get("type") not in ("input_text", "output_text"):
            return []
        if not isinstance(text := block.get("text"), str):
            return []
        texts.append(text)
    return texts


def _exec_result(call: RecordedCommand, block: str) -> CommandResult | None:
    result = _json_object(block)
    if result is None:
        return None
    if call.format == "settled":
        if result.get("status") == "rejected" and "reason" in result:
            reason = result["reason"]
            return CommandResult(call.command, json.dumps(reason, indent=2), "Call failed")
        if result.get("status") != "fulfilled" or not isinstance(result.get("value"), dict):
            return None
        result = result["value"]

    output = result.get("output")
    if (
        not isinstance(output, str)
        or _SURROGATE.search(output)
        or not isinstance(result.get("chunk_id"), str)
    ):
        return None
    if type(exit_code := result.get("exit_code")) is int:
        return CommandResult(call.command, output, f"Exit {exit_code}")
    if type(session_id := result.get("session_id")) is int:
        return CommandResult(call.command, output, f"Started session {session_id}")
    return None


def _read_json(source: str) -> object:
    try:
        return json.loads(source)
    except ValueError, RecursionError:
        return None


def _json_object(source: str) -> dict[str, Any] | None:
    value = _read_json(source)
    return value if isinstance(value, dict) else None
