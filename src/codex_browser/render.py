"""Render the reading model as a standalone transcript page."""

import json
from collections.abc import Sequence
from itertools import groupby
from pathlib import PurePath

from jinja2 import Environment, PackageLoader, select_autoescape
from markupsafe import Markup
from pygments import format as format_tokens
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_for_filename
from pygments.util import ClassNotFound

from .markdown import message_markdown
from .settings import SETTING_OPTIONS
from .transcript import Message, PatchHunk, ToolActivity, Turn, TurnStatus

DEFAULT_TRANSCRIPT_TITLE = "Codex transcript"

_patch_formatter = HtmlFormatter(nowrap=True, classprefix="syntax-")


def _render_markdown(text: str, cwd: PurePath | None = None) -> Markup:
    """Allow the Markdown renderer's HTML into the autoescaped template."""
    return Markup(message_markdown.render(text, {"cwd": cwd}))


def _tool_preview(arguments: str) -> str:
    """Give readers a short label without interpreting tool-specific input."""
    preview = arguments.strip()
    if preview.startswith("{"):
        try:
            description = json.loads(preview).get("description")
        except ValueError, RecursionError:
            description = None
        if isinstance(description, str) and description.strip():
            preview = description
    return _short_preview(preview)


def _short_preview(text: str) -> str:
    """Keep summary labels on one line of text without changing the detail view."""
    preview = " ".join(text.split())
    return preview if len(preview) <= 140 else preview[:139].rstrip() + "…"


def _entry_runs(entries: Sequence[Message | ToolActivity]) -> list[list[Message | ToolActivity]]:
    """Keep consecutive calls together while leaving messages in order."""
    return [list(run) for _, run in groupby(entries, key=lambda entry: isinstance(entry, Message))]


def _highlight_lines(lines: list[str], path: str) -> list[str]:
    """Highlight a fragment while leaving the template to escape plain text."""
    if lines:
        try:
            lexer = get_lexer_for_filename(path, stripnl=False)
        except ClassNotFound:
            return lines
        source = "\n".join(lines) + "\n"
        tokens = list(lexer.get_tokens(source))
        if "".join(text for _, text in tokens) == source:
            html = format_tokens(tokens, _patch_formatter).split("\n")[:-1]
            if len(html) == len(lines):
                return [Markup(line) for line in html]
    return lines


def _patch_lines(hunk: PatchHunk, path: str, destination: str | None) -> list[tuple[str, str]]:
    """Highlight each side independently so multiline syntax follows the hunk."""
    old = _highlight_lines([line.text for line in hunk.lines if line.marker in (" ", "-")], path)
    new = _highlight_lines(
        [line.text for line in hunk.lines if line.marker in (" ", "+")], destination or path
    )
    old_lines = iter(old)
    new_lines = iter(new)
    rows = []
    for line in hunk.lines:
        if line.marker == "\\":
            rows.append((line.marker, line.text))
            continue
        before = next(old_lines) if line.marker != "+" else ""
        text = before if line.marker == "-" else next(new_lines)
        rows.append((line.marker, text))
    return rows


_environment = Environment(
    loader=PackageLoader("codex_browser"),
    autoescape=select_autoescape(),
    trim_blocks=True,
    lstrip_blocks=True,
)
_environment.filters["markdown"] = _render_markdown
_environment.filters["tool_preview"] = _tool_preview
_environment.filters["short_preview"] = _short_preview
_environment.filters["entry_runs"] = _entry_runs
_environment.filters["patch_lines"] = _patch_lines
_environment.tests["message"] = lambda entry: isinstance(entry, Message)


def render_transcript(
    turns: Sequence[Turn],
    *,
    title: str = DEFAULT_TRANSCRIPT_TITLE,
    updates_url: str | None = None,
    cursor: int = 0,
    revision: int = 0,
    saved_settings: dict[str, str | None] | None = None,
    settings_notice: str | None = None,
    history_notice: str | None = None,
    turn_status: TurnStatus = "idle",
    streaming: bool = False,
    force_stream: bool = False,
    settings_url: str | None = None,
    threads_url: str | None = None,
) -> str:
    """Render a read-only HTML page with one element per transcript entry."""
    return _environment.get_template("transcript.html").render(
        turns=turns,
        title=title,
        updates_url=updates_url,
        cursor=cursor,
        revision=revision,
        setting_options=SETTING_OPTIONS,
        saved_settings=saved_settings or {},
        settings_notice=settings_notice,
        history_notice=history_notice,
        turn_status=turn_status,
        streaming=streaming,
        force_stream=force_stream,
        settings_url=settings_url,
        threads_url=threads_url,
    )


def render_entry(entry: Message | ToolActivity) -> str:
    """Render one entry using the same markup as the initial transcript."""
    return _environment.get_template("entry.html").render(entry=entry)


def render_turns(turns: Sequence[Turn]) -> str:
    """Render a replacement transcript in chronological order for the browser."""
    template = _environment.get_template("turns.html")
    return template.module.render_turns(turns, False)
