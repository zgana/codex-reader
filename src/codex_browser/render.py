"""Render the reading model as a standalone transcript page."""

import json
from collections.abc import Sequence
from itertools import groupby
from pathlib import PurePath

from jinja2 import Environment, PackageLoader, select_autoescape
from markupsafe import Markup

from .markdown import message_markdown
from .transcript import Message, ToolActivity, Turn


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
_environment.tests["message"] = lambda entry: isinstance(entry, Message)


def render_transcript(
    turns: Sequence[Turn], *, updates_url: str | None = None, cursor: int = 0
) -> str:
    """Render a read-only HTML page with one element per transcript entry."""
    return _environment.get_template("transcript.html").render(
        turns=turns, updates_url=updates_url, cursor=cursor
    )


def render_entry(entry: Message | ToolActivity) -> str:
    """Render one entry using the same markup as the initial transcript."""
    return _environment.get_template("entry.html").render(entry=entry)
