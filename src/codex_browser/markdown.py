"""Render message Markdown with transcript links and code highlighting."""

import re
from pathlib import PurePath, PureWindowsPath
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt
from markdown_it.renderer import RendererHTML
from markdown_it.rules_core import StateCore
from markupsafe import escape
from pygments import format as format_tokens
from pygments.formatters import HtmlFormatter
from pygments.lexers import get_lexer_by_name
from pygments.util import ClassNotFound

_PATH_WITH_LINE = re.compile(r"[^/:]+\.[^/:]+:\d+(?::\d+)?$")
_DRIVE_PATH = re.compile(r"^[A-Za-z]:[/\\]")
_fence_formatter = HtmlFormatter(nowrap=True, classprefix="syntax-")


def _highlight_fence(source: str, language: str, _attributes: str) -> str:
    """Color tagged code while preserving the text displayed inside the fence."""
    if not language or not source:
        return ""
    try:
        lexer = get_lexer_by_name(language, stripnl=False, ensurenl=False)
    except ClassNotFound:
        return ""

    tokens = list(lexer.get_tokens(source))
    if "".join(text for _, text in tokens) != source:
        return ""  # MarkdownIt escapes the original code when highlighting returns nothing.

    html = format_tokens(tokens, _fence_formatter)
    # The formatter terminates the last line even for a fence at the end of a message.
    return html if source.endswith("\n") else html.removesuffix("\n")


class _MessageRenderer(RendererHTML):
    def fence(self, tokens, idx, options, env):
        """Give each fenced block a copy control and a single reading cursor target."""
        return (
            '<div class="code-block">'
            '<button type="button" class="copy-button code-copy" data-copy-code'
            ' aria-label="Copy code" title="Copy code"><span aria-hidden="true">⧉</span></button>'
            f"{super().fence(tokens, idx, options, env)}</div>\n"
        )

    def table_open(self, tokens, idx, options, env):
        return '<div class="table-scroll">' + self.renderToken(tokens, idx, options, env)

    def table_close(self, tokens, idx, options, env):
        return self.renderToken(tokens, idx, options, env) + "</div>\n"

    def image(self, tokens, idx, options, env):
        if str(tokens[idx].attrGet("src")).lower().startswith("file:"):
            return str(escape(tokens[idx].content))
        return super().image(tokens, idx, options, env)

    def link_close(self, tokens, idx, options, env):
        path = tokens[idx].meta.get("copy_path")
        close = self.renderToken(tokens, idx, options, env)
        if path is None:
            return close
        path = escape(path)
        return (
            f'{close}<button type="button" class="copy-button file-copy" data-copy-path="{path}"'
            f' aria-label="Copy path: {path}" title="Copy path: {path}">'
            '<span aria-hidden="true">⧉</span></button>'
            f'<span class="file-path-preview" aria-hidden="true">Copy path: {path}</span>'
        )


class _MessageMarkdown(MarkdownIt):
    def validateLink(self, url: str) -> bool:
        """Recognize file references so the renderer can turn them into copy actions."""
        return url.lower().startswith("file:") or super().validateLink(url)


def _file_path(href: str) -> str | None:
    """Read a path from the link text without resolving it against this machine."""
    if href.lower().startswith("file:"):
        path = href[5:]
        if path.startswith("///"):
            path = path[2:]
        elif path.lower().startswith("//localhost/"):
            path = path[len("//localhost") :]
        if _DRIVE_PATH.match(path[1:]) and path.startswith("/"):
            path = path[1:]
        return unquote(path) or None

    if _DRIVE_PATH.match(href) or _PATH_WITH_LINE.fullmatch(href):
        return unquote(href)
    if href and not href.startswith(("#", "//", "?")) and not urlsplit(href).scheme:
        return unquote(href)
    return None


def _path_from_workdir(path: str, cwd: PurePath | None) -> str:
    """Join a relative reference to its recorded workdir without reading the file."""
    if cwd is None or path.startswith("/") or PureWindowsPath(path).is_absolute():
        return path
    return str(cwd / path)


def _configure_links(state: StateCore) -> None:
    """Route web links and replace file destinations with copy actions."""
    for block in state.tokens:
        link = None
        path = None
        for token in block.children or ():
            if token.type == "link_open":
                link = token
                href = str(token.attrGet("href") or "")
                try:
                    url = urlsplit(href)
                    is_web = url.scheme in ("http", "https") and bool(url.netloc)
                    path = _file_path(href) if not is_web else None
                except ValueError:
                    is_web, path = False, None

                if is_web:
                    token.attrSet("target", "_blank")
                    token.attrSet("rel", "noopener")
                elif not href.startswith("#"):
                    token.tag = "span"
                    token.attrs.pop("href", None)
                    if path is not None:
                        path = _path_from_workdir(path, state.env.get("cwd"))
                        token.attrSet("class", "file-reference")
                        token.attrSet("title", path)
            elif token.type == "link_close" and link is not None:
                token.tag = link.tag
                token.meta["copy_path"] = path


message_markdown = _MessageMarkdown(
    "commonmark",
    {"html": False, "linkify": True, "highlight": _highlight_fence},
    renderer_cls=_MessageRenderer,
)
message_markdown.enable(["table", "strikethrough", "linkify"])
assert message_markdown.linkify is not None
message_markdown.linkify.set({"fuzzy_link": False, "fuzzy_email": False})
for schema in ("ftp:", "mailto:", "//"):
    message_markdown.linkify.add(schema, None)
message_markdown.core.ruler.after("linkify", "transcript_links", _configure_links)
