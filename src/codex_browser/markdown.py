"""Render message Markdown with transcript-specific link behavior."""

import re
from urllib.parse import unquote, urlsplit

from markdown_it import MarkdownIt
from markdown_it.renderer import RendererHTML
from markdown_it.rules_core import StateCore
from markupsafe import escape

_PATH_WITH_LINE = re.compile(r"[^/:]+\.[^/:]+:\d+(?::\d+)?$")
_DRIVE_PATH = re.compile(r"^[A-Za-z]:[/\\]")


class _MessageRenderer(RendererHTML):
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
        button = (
            f' <button type="button" class="copy-button" data-copy-path="{escape(path)}">'
            "Copy path</button>"
            if path is not None
            else ""
        )
        return button + self.renderToken(tokens, idx, options, env)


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
            elif token.type == "link_close" and link is not None:
                token.tag = link.tag
                token.meta["copy_path"] = path


message_markdown = _MessageMarkdown("commonmark", {"html": False}, renderer_cls=_MessageRenderer)
message_markdown.enable(["table", "strikethrough"])
message_markdown.core.ruler.after("inline", "transcript_links", _configure_links)
