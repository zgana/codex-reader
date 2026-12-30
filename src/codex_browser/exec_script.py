"""Read the literal inputs and output blocks recorded by functions.exec."""

import json
import re

JS_STRING = r'"(?:[^"\\\r\n]|\\[^\r\n])*"'
JS_TEMPLATE = r"`(?:[^`\\$]|\$(?!\{)|\\[^\r\n])*`"
EXEC_OUTPUT = re.compile(
    r"Script (?P<status>completed|failed)\nWall time \d+(?:\.\d+)? seconds\nOutput:\n"
)
_TEMPLATE_ESCAPE = re.compile(r'\\[^\r\n]|["\x00-\x1f]')
_SURROGATE = re.compile(r"[\ud800-\udfff]")


def exec_source(arguments: str) -> str:
    """Remove the optional runner pragma before matching the script."""
    source = arguments.strip()
    return source.partition("\n")[2].lstrip() if source.startswith("// @exec:") else source


def decode_js_string(literal: str) -> str | None:
    """Decode a JSON-style string or a static template without evaluating JavaScript."""
    if literal.startswith("`"):
        body = literal[1:-1].replace("\r\n", "\n").replace("\r", "\n")
        literal = '"' + _TEMPLATE_ESCAPE.sub(_template_escape_as_json, body) + '"'
    try:
        result = json.loads(literal)
    except ValueError:
        return None
    return result if isinstance(result, str) and not _SURROGATE.search(result) else None


def _template_escape_as_json(match: re.Match[str]) -> str:
    value = match[0]
    if value in (r"\`", r"\$"):
        return value[1:]
    return value if value.startswith("\\") else json.dumps(value)[1:-1]


def output_blocks(output: object) -> list[str]:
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
