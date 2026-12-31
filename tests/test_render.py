import json
import re
from html import unescape
from pathlib import Path, PurePosixPath, PureWindowsPath
from unittest import TestCase

from codex_browser.render import render_entry, render_transcript
from codex_browser.rollout import parse_rollout
from codex_browser.transcript import Message, ToolActivity, Turn

FIXTURE = Path(__file__).parent / "fixtures" / "saved-rollout.jsonl"


class RenderTranscriptTests(TestCase):
    def test_uses_the_escaped_transcript_title_in_the_heading_and_tab(self) -> None:
        page = render_transcript([], title="One <two> & three")
        self.assertIn("<title>One &lt;two&gt; &amp; three</title>", page)
        self.assertIn('<h1 id="transcript-title">One &lt;two&gt; &amp; three</h1>', page)
        self.assertIn("<title>Codex transcript</title>", render_transcript([]))

    def test_newest_first_reverses_messages_and_tool_calls(self) -> None:
        turns = parse_rollout(FIXTURE)
        page = render_transcript(turns, saved_settings={"order": "newest"})

        entries = [entry for turn in reversed(turns) for entry in reversed(turn.entries)]
        positions = [page.index(f'id="{entry.id}"') for entry in entries]
        self.assertEqual(positions, sorted(positions))
        self.assertIn('data-order="newest"', page)

    def test_renders_fixture_in_order_with_stable_ids(self) -> None:
        turns = parse_rollout(FIXTURE)
        page = render_transcript(turns)

        ids = []
        for turn in turns:
            ids.append(turn.id)
            ids.extend(entry.id for entry in turn.entries)
        positions = [page.index(f'id="{identifier}"') for identifier in ids]
        self.assertEqual(positions, sorted(positions))
        self.assertIn('<details class="tool-call" id="entry-6">', page)
        self.assertIn('<summary>lookup_notes<span class="tool-preview">', page)
        self.assertIn("<pre><code>note-b\n\nChecked today</code></pre>", page)
        self.assertIn("<strong>Note B</strong> is ready.", page)

    def test_escapes_plain_text_and_disables_raw_html_in_markdown(self) -> None:
        page = render_transcript(
            [
                Turn(
                    "turn-1",
                    [
                        Message("entry-2", "user", "**bold** <b>raw</b>"),
                        ToolActivity("entry-3", "<b>tool</b>", "<b>args</b>", "<b>result</b>"),
                    ],
                )
            ]
        )

        self.assertIn("<strong>bold</strong> &lt;b&gt;raw&lt;/b&gt;", page)
        self.assertIn('<summary>&lt;b&gt;tool&lt;/b&gt;<span class="tool-preview">', page)
        self.assertIn(" · &lt;b&gt;args&lt;/b&gt;</span>", page)
        self.assertIn("<pre><code>&lt;b&gt;args&lt;/b&gt;</code></pre>", page)
        self.assertIn("<pre><code>&lt;b&gt;result&lt;/b&gt;</code></pre>", page)
        self.assertNotIn("data-copy-code", page)

    def test_folds_completed_runs_of_three_calls(self) -> None:
        calls = [ToolActivity(f"entry-{index}", "exec", "{}") for index in range(8)]
        message = Message("between", "assistant", "Between calls.")
        page = render_transcript(
            [Turn("turn-1", [*calls[:2], message, *calls[2:5]]), Turn("turn-2", calls[5:])]
        )

        self.assertRegex(page, r'<details class="tool-run" open>\s*<summary hidden>2 tool calls')
        self.assertRegex(page, r'<details class="tool-run">\s*<summary>3 tool calls')
        self.assertRegex(page, r'<details class="tool-run" open>\s*<summary>3 tool calls')

    def test_formats_tables_and_preserves_copyable_markdown(self) -> None:
        markdown = (
            "## Heading\n\n| Name | Value |\n| --- | --- |\n| ~~old~~ | **new** |\n\n"
            "- _Italic_ and `~~literal~~`\n\n```py\nif True:\n    pass\n```\n<u>under</u>"
        )
        entry = Message("entry-1", "assistant", markdown)
        fragment = render_entry(entry)
        page = render_transcript([Turn("turn-1", [entry])])

        self.assertIn(fragment.strip(), page)
        self.assertIn('<div class="table-scroll"><table>', fragment)
        self.assertIn("<th>Name</th>", fragment)
        self.assertIn("<td><s>old</s></td>", fragment)
        self.assertIn("<td><strong>new</strong></td>", fragment)
        self.assertIn("<h2>Heading</h2>", fragment)
        self.assertIn("<em>Italic</em> and <code>~~literal~~</code>", fragment)
        self.assertIn("&lt;u&gt;under&lt;/u&gt;", fragment)
        data = re.search(r'data-copy-message="([^"]+)"', fragment)
        assert data is not None
        self.assertEqual(json.loads(unescape(data[1])), markdown)

    def test_highlights_fenced_code_in_message_pages_and_fragments(self) -> None:
        examples = (
            ("py", '\n\treturn f"User input: {a}"  \n\n', "syntax-k"),
            ("js", "const label = `<tag> & ${name}`;\n", "syntax-kd"),
            ("sql", "SELECT COUNT(*) FROM messages;\n", "syntax-k"),
            ("html", '<script src="example.js"></script>\n<p>&amp;</p>\n', "syntax-nt"),
        )
        for index, (language, source, token_class) in enumerate(examples):
            with self.subTest(language=language):
                markdown = f"```{language}\n{source}```"
                entries = [
                    Message(f"entry-{index}-{role}", role, markdown)
                    for role in ("user", "assistant")
                ]
                page = render_transcript([Turn("turn-1", entries)])
                for entry in entries:
                    fragment = render_entry(entry)
                    self.assertIn(fragment.strip(), page)
                    self.assertIn('<div class="code-block"><button type="button"', fragment)
                    self.assertIn('data-copy-code aria-label="Copy code"', fragment)
                    start = f'<pre><code class="language-{language}">'
                    code = fragment.split(start)[1].split("</code></pre>")[0]
                    self.assertIn(f'class="{token_class}"', code)
                    self.assertEqual(unescape(re.sub(r"</?span\b[^>]*>", "", code)), source)

    def test_fence_highlighting_preserves_plain_code_and_unfinished_fences(self) -> None:
        markdown = (
            "Inline `code`\n\n    indented code\n\n"
            "~~~\n<a>&\n~~~\n\n```unknown-language\n<a>&\n```\n\n```py\nreturn"
        )
        fragment = render_entry(Message("entry-1", "assistant", markdown))

        self.assertIn("Inline <code>code</code>", fragment)
        self.assertIn("<pre><code>indented code\n</code></pre>", fragment)
        self.assertEqual(fragment.count("data-copy-code"), 3)
        self.assertIn("<pre><code>&lt;a&gt;&amp;\n</code></pre>", fragment)
        self.assertIn(
            '<pre><code class="language-unknown-language">&lt;a&gt;&amp;\n</code></pre>', fragment
        )
        self.assertIn(
            '<pre><code class="language-py"><span class="syntax-k">return</span></code></pre>',
            fragment,
        )

    def test_routes_links_without_navigating_to_local_files(self) -> None:
        markdown = (
            "[Web](https://example.com) [Turn](#turn-1) [Local](</tmp/A B.py:12>) "
            "[Relative](src/A.py:12) [Short](A.py:12) [URI](file:///tmp/A%20B.py:12) "
            "[Unsupported](smb://example.com/a) ![Local image](file:///tmp/a.png) "
            "[Unsafe](javascript:alert%281%29)"
        )
        fragment = render_entry(Message("entry-1", "assistant", markdown))
        body = fragment.partition('<div class="message">')[2]
        self.assertIn('<a href="https://example.com" target="_blank" rel="noopener">Web</a>', body)
        self.assertIn('<a href="#turn-1">Turn</a>', body)
        self.assertEqual(body.count('data-copy-path="/tmp/A B.py:12"'), 2)
        self.assertIn('data-copy-path="src/A.py:12"', body)
        self.assertIn('data-copy-path="A.py:12"', body)
        self.assertIn("<span>Unsupported</span>", body)
        self.assertIn("Local image", body)
        self.assertNotIn("<img", body)
        self.assertEqual(body.count('href="'), 2)

    def test_links_bare_http_urls_outside_code_and_existing_links(self) -> None:
        markdown = (
            "See https://example.com/a(b), then (http://example.org/docs). "
            "[https://label.example](https://destination.example) `https://code.example` "
            "example.net www.example.net name@example.net ftp://example.net //example.net\n\n"
            "```\nhttps://block.example\n```"
        )
        fragment = render_entry(Message("entry-1", "assistant", markdown))
        body = fragment.partition('<div class="message">')[2]
        self.assertIn('rel="noopener">https://example.com/a(b)</a>,', body)
        self.assertIn('rel="noopener">http://example.org/docs</a>).', body)
        self.assertIn('href="https://destination.example"', body)
        self.assertIn(">https://label.example</a>", body)
        self.assertIn("<code>https://code.example</code>", body)
        self.assertIn("<pre><code>https://block.example\n</code></pre>", body)
        self.assertEqual(body.count('target="_blank"'), 3)
        self.assertEqual(body.count('href="'), 3)

    def test_file_reference_label_is_inert_and_copies_the_resolved_path(self) -> None:
        markdown = "See [**report**](<docs/A B.md:12:3>)."
        entry = Message("entry-1", "assistant", markdown, PurePosixPath("/workspace"))
        fragment = render_entry(entry)
        path = "/workspace/docs/A B.md:12:3"
        self.assertIn(
            f'<span class="file-reference" title="{path}"><strong>report</strong></span>', fragment
        )
        self.assertIn(f'data-copy-path="{path}"', fragment)
        self.assertIn(f'aria-label="Copy path: {path}"', fragment)
        self.assertIn(f'title="Copy path: {path}"', fragment)
        self.assertIn(
            f'<span class="file-path-preview" aria-hidden="true">Copy path: {path}</span>', fragment
        )
        self.assertNotIn("href=", fragment)

        windows = Message("entry-2", "assistant", markdown, PureWindowsPath(r"D:\workspace"))
        self.assertIn(r'data-copy-path="D:\workspace\docs\A B.md:12:3"', render_entry(windows))
