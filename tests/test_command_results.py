import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from codex_browser.render import render_entry
from codex_browser.rollout import RolloutReader, parse_rollout
from codex_browser.transcript import CommandResult, ToolActivity

EXEC_HEADER = "Script completed\nWall time 0.1 seconds\nOutput:\n"


def _record(**payload: object) -> bytes:
    return (json.dumps({"type": "response_item", "payload": payload}) + "\n").encode()


def _call(source: str) -> bytes:
    return _record(type="custom_tool_call", name="exec", call_id="batch", input=source)


def _result(*blocks: str) -> bytes:
    return _record(
        type="custom_tool_call_output",
        call_id="batch",
        output=[{"type": "input_text", "text": block} for block in blocks],
    )


def _process(output: str, **status: object) -> dict[str, object]:
    return {"chunk_id": "example", "output": output, **status}


class CommandResultsTests(TestCase):
    def test_parallel_batch_pairs_ordered_blocks_and_renders_late_results(self) -> None:
        source = """const results = await Promise.allSettled([
  tools.exec_command({cmd:"printf slow", workdir:"/tmp"}),
  tools.exec_command({"cmd":"printf fast"}),
  tools.exec_command({cmd:"printf pending", yield_time_ms:1000}),
  tools.exec_command({cmd:"printf rejected"}),
]);
for (const result of results) text(result);"""
        calls = [
            {
                "status": "fulfilled",
                "value": _process("slow <tag>\n", exit_code=7, wall_time_seconds=0.6),
            },
            {
                "status": "fulfilled",
                "value": _process("fast\n", exit_code=0, wall_time_seconds=0.1),
            },
            {"status": "fulfilled", "value": _process("starting\n", session_id=123)},
            {"status": "rejected", "reason": {"message": "denied"}},
        ]
        blocks = [EXEC_HEADER, *(json.dumps(call) for call in calls)]

        with TemporaryDirectory() as directory:
            path = Path(directory) / "rollout.jsonl"
            path.write_bytes(_call(source))
            reader = RolloutReader(path)
            reader.read_appended()
            entry = reader.turns[0].entries[0]
            assert isinstance(entry, ToolActivity)
            pending = render_entry(entry)
            self.assertIn("4 commands", pending)
            self.assertNotIn('class="tool-output"', pending)

            with path.open("ab") as stream:
                stream.write(_result(*blocks))
            reader.read_appended()
            self.assertIs(reader.changes[-1].entry, entry)
            self.assertEqual(reader.turns, parse_rollout(path))

        self.assertEqual(
            entry.command_results,
            (
                CommandResult("printf slow", "slow <tag>\n", "Exit 7"),
                CommandResult("printf fast", "fast\n", "Exit 0"),
                CommandResult("printf pending", "starting\n", "Started session 123"),
                CommandResult("printf rejected", '{\n  "message": "denied"\n}', "Call failed"),
            ),
        )
        self.assertEqual(entry.output, "\n\n".join(blocks))
        html = render_entry(entry)
        self.assertIn("<pre><code>slow &lt;tag&gt;\n</code></pre>", html)
        commands, raw = html.split('<details class="tool-raw">')
        self.assertEqual(commands.count('<details class="tool-command">'), 4)
        self.assertIn("<summary>Raw</summary>", raw)
        self.assertIn('<h2 class="role">Arguments</h2>', raw)
        self.assertIn('<div class="tool-output">', raw)

    def test_sequential_printf_results_keep_block_boundaries(self) -> None:
        source = r"""// @exec: {"yield_time_ms": 1000}
const first = await tools.exec_command({cmd:`printf '%s\n' '\${value}'`});
text(first.output);
text(await tools.exec_command({cmd:"printf second"}));"""
        blocks = (
            EXEC_HEADER,
            "First\n\nTwo paragraphs\n",
            json.dumps(_process("Second\n", exit_code=0)),
        )

        with TemporaryDirectory() as directory:
            path = Path(directory) / "rollout.jsonl"
            path.write_bytes(_call(source) + _result(*blocks))
            entry = parse_rollout(path)[0].entries[0]

        assert isinstance(entry, ToolActivity)
        self.assertEqual(
            entry.command_results,
            (
                CommandResult("printf '%s\n' '${value}'", blocks[1]),
                CommandResult("printf second", "Second\n", "Exit 0"),
            ),
        )

    def test_ambiguous_scripts_and_unexpected_results_keep_the_raw_call(self) -> None:
        ordered = """for (const r of await Promise.all([
  tools.exec_command({cmd:"printf first"}), tools.exec_command({cmd:"printf second"}),
])) text(r);"""
        one = json.dumps(_process("one", exit_code=0))
        two = json.dumps(_process("two", exit_code=0))
        cases = (
            (ordered + " text('extra');", (EXEC_HEADER, one, two)),
            (ordered.replace('"printf first"', "`printf ${value}`"), (EXEC_HEADER, one, two)),
            (ordered, (EXEC_HEADER, one)),
            (ordered, (EXEC_HEADER, one, "wrapper message")),
            (ordered, ("Script running with cell ID example",)),
        )
        with TemporaryDirectory() as directory:
            path = Path(directory) / "rollout.jsonl"
            path.write_bytes(_call(ordered) + _result(EXEC_HEADER, one, two))
            entry = parse_rollout(path)[0].entries[0]
            assert isinstance(entry, ToolActivity)
            self.assertEqual(
                entry.command_results,
                (
                    CommandResult("printf first", "one", "Exit 0"),
                    CommandResult("printf second", "two", "Exit 0"),
                ),
            )
            for source, blocks in cases:
                with self.subTest(source=source, blocks=blocks):
                    path.write_bytes(_call(source) + _result(*blocks))
                    entry = parse_rollout(path)[0].entries[0]
                    assert isinstance(entry, ToolActivity)
                    self.assertEqual(entry.arguments, source)
                    self.assertEqual(entry.output, "\n\n".join(blocks))
                    self.assertEqual(entry.command_results, ())

    def test_direct_command_uses_its_recorded_command_and_result(self) -> None:
        records = _record(
            type="function_call",
            name="exec_command",
            call_id="one",
            arguments=json.dumps({"cmd": "printf example"}),
        ) + _record(type="function_call_output", call_id="one", output="example\n")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "rollout.jsonl"
            path.write_bytes(records)
            entry = parse_rollout(path)[0].entries[0]

        assert isinstance(entry, ToolActivity)
        self.assertEqual(entry.command_label, "printf example")
        self.assertEqual(entry.command_results, (CommandResult("printf example", "example\n"),))
        commands, raw = render_entry(entry).split('<details class="tool-raw">')
        self.assertIn('<div class="tool-commands">', commands)
        self.assertIn("<pre><code>printf example</code></pre>", commands)
        self.assertIn("<pre><code>example\n</code></pre>", commands)
        self.assertNotIn('<details class="tool-command">', commands)
        self.assertIn("<pre><code>example\n</code></pre>", raw)
