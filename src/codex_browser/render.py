"""Render the reading model as a standalone transcript page."""

from collections.abc import Sequence

from jinja2 import Environment, PackageLoader, select_autoescape
from markdown_it import MarkdownIt
from markupsafe import Markup

from .transcript import Message, ToolActivity, Turn

_markdown = MarkdownIt("commonmark", {"html": False})


def _render_markdown(text: str) -> Markup:
    """Allow the Markdown renderer's HTML into the autoescaped template."""
    return Markup(_markdown.render(text))


_environment = Environment(
    loader=PackageLoader("codex_browser"),
    autoescape=select_autoescape(),
    trim_blocks=True,
    lstrip_blocks=True,
)
_environment.filters["markdown"] = _render_markdown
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
