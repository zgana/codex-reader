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

    def test_folds_completed_runs_of_three_calls(self) -> None:
        calls = [ToolActivity(f"entry-{index}", "exec", "{}") for index in range(8)]
        message = Message("between", "assistant", "Between calls.")
        page = render_transcript(
            [Turn("turn-1", [*calls[:2], message, *calls[2:5]]), Turn("turn-2", calls[5:])]
        )

        self.assertRegex(page, r'<details class="tool-run" open>\s*<summary hidden>2 tool calls')
        self.assertRegex(page, r'<details class="tool-run">\s*<summary>3 tool calls')
        self.assertRegex(page, r'<details class="tool-run" open>\s*<summary>3 tool calls')
