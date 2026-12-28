from pathlib import Path
from unittest import TestCase

from codex_browser.render import render_transcript
from codex_browser.rollout import parse_rollout
from codex_browser.transcript import Message, ToolActivity, Turn

FIXTURE = Path(__file__).parent / "fixtures" / "saved-rollout.jsonl"


class RenderTranscriptTests(TestCase):
    def test_renders_fixture_in_order_with_stable_ids(self) -> None:
        turns = parse_rollout(FIXTURE)
        page = render_transcript(turns)

        ids = []
        for turn in turns:
            ids.append(turn.id)
            ids.extend(entry.id for entry in turn.entries)
        positions = [page.index(f'id="{identifier}"') for identifier in ids]
        self.assertEqual(positions, sorted(positions))
        self.assertIn('<details id="entry-6">\n        <summary>lookup_notes</summary>', page)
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
        self.assertIn("<summary>&lt;b&gt;tool&lt;/b&gt;</summary>", page)
        self.assertIn("<pre><code>&lt;b&gt;args&lt;/b&gt;</code></pre>", page)
        self.assertIn("<pre><code>&lt;b&gt;result&lt;/b&gt;</code></pre>", page)
