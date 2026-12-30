import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from codex_browser.render import render_entry
from codex_browser.rollout import RolloutReader, parse_rollout
from codex_browser.transcript import CommandResult, ToolActivity

EXEC_HEADER = "Script completed\nWall time 0.1 seconds\nOutput:\n"


def _record(record_type: str, **payload: object) -> bytes:
    return (json.dumps({"type": record_type, "payload": payload}) + "\n").encode()


def _call(call_id: str, name: str, source: str) -> bytes:
    return _record(
        "response_item", type="custom_tool_call", name=name, call_id=call_id, input=source
    )


def _output(call_id: str, *blocks: str) -> bytes:
    return _record(
        "response_item",
        type="custom_tool_call_output",
        call_id=call_id,
        output=[{"type": "input_text", "text": block} for block in blocks],
    )


def _completed(turn_id: str, item_id: str, kind: str, **fields: object) -> bytes:
    return _record(
        "event_msg",
        type="item_completed",
        turn_id=turn_id,
        item={"type": kind, "id": item_id, **fields},
    )


class StructuredCompletionsTests(TestCase):
    def test_mixed_script_has_independent_recorded_commands_and_diffs(self) -> None:
        script = 'await tools.apply_patch(patch); text("printed by script");'
        records = (
            _record("session_meta", history_mode="paginated")
            + _record("event_msg", type="task_started", turn_id="turn-id")
            + _call("outer", "exec", script)
            + _completed(
                "turn-id",
                "exec-a",
                "CommandExecution",
                command=["/bin/zsh", "-lc", "printf test"],
                aggregated_output="Command output <literal>",
                status="failed",
                exit_code=7,
            )
            + _completed(
                "turn-id",
                "exec-b",
                "FileChange",
                status="completed",
                stdout="Files updated",
                changes={
                    "/example/main.py": {
                        "type": "update",
                        "unified_diff": (
                            "--- old/main.py\n+++ new/main.py\n@@ -10 +10 @@\n"
                            "-return False\n\\ No newline at end of file\n+return True\n"
                        ),
                        "move_path": "/example/renamed.py",
                    },
                    "/example/new.txt": {"type": "add", "content": "new content\n\n"},
                    "/example/old.txt": {"type": "delete", "content": "deleted content\n"},
                    "/example/old.md": {
                        "type": "update",
                        "unified_diff": "",
                        "move_path": "/example/new.md",
                    },
                    "/example/raw.txt": {"type": "update", "unified_diff": "<unrecognized>"},
                },
            )
            + _output("outer", EXEC_HEADER, "Printed by script")
        )
        with TemporaryDirectory() as directory:
            path = Path(directory) / "rollout.jsonl"
            path.write_bytes(records)
            (turn,) = parse_rollout(path)

        wrapper, command, patch = turn.entries
        assert isinstance(wrapper, ToolActivity)
        assert isinstance(command, ToolActivity)
        assert isinstance(patch, ToolActivity)
        self.assertEqual(wrapper.output, EXEC_HEADER + "\n\nPrinted by script")
        self.assertEqual(wrapper.command_results, ())
        self.assertEqual(wrapper.patch_files, ())
        self.assertEqual(
            command.command_results,
            (CommandResult("printf test", "Command output <literal>", "Exit 7"),),
        )
        html = render_entry(command)
        self.assertIn("Command output &lt;literal&gt;", html)
        self.assertIn("Structured completion", html)
        self.assertNotIn("Printed by script", html)
        html = render_entry(patch)
        self.assertIn("/example/main.py → /example/renamed.py", html)
        self.assertIn("@@ -10 +10 @@", html)
        self.assertIn(" No newline at end of file", html)
        self.assertIn('class="syntax-k">return</span>', html)
        self.assertIn('class="patch-line added"', html)
        self.assertIn('class="patch-line removed"', html)
        self.assertIn("deleted content</span>", html)
        self.assertIn("/example/old.md → /example/new.md", html)
        self.assertIn("&lt;unrecognized&gt;", html)
        self.assertIn("Files updated", html)
        self.assertNotIn("Printed by script", html)
        self.assertEqual(patch.patch_files[1].hunks[0].lines[1].text, "")

    def test_exact_id_prefers_completion_even_when_the_response_arrives_first(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "rollout.jsonl"
            path.write_bytes(
                _record(
                    "response_item",
                    type="function_call",
                    name="exec_command",
                    call_id="direct",
                    arguments=json.dumps({"cmd": "printf example"}),
                )
                + _output("direct", "Model-visible result")
            )
            reader = RolloutReader(path)
            reader.read_appended()
            entry = reader.turns[0].entries[0]
            event = _completed(
                "turn-id",
                "direct",
                "CommandExecution",
                command=["printf", "example"],
                aggregated_output="Observed output",
                exit_code=0,
            )
            with path.open("ab") as stream:
                stream.write(event + event)
            reader.read_appended()
            self.assertEqual(reader.turns, parse_rollout(path))
            self.assertEqual(len(reader.changes), 3)

        self.assertEqual(reader.turns[0].entries, [entry])
        self.assertIs(reader.changes[-1].entry, entry)
        primary, raw = render_entry(entry).split('<details class="tool-raw">')
        self.assertIn("Observed output", primary)
        self.assertNotIn("Model-visible result", primary)
        self.assertIn("Model-visible result", raw)
        self.assertIn("Structured completion", raw)
        self.assertIn("Observed output", raw)

    def test_late_completion_and_call_keep_the_original_turn_and_entry(self) -> None:
        patch = "*** Begin Patch\n*** Add File: note.txt\n+hello\n*** End Patch"
        with TemporaryDirectory() as directory:
            path = Path(directory) / "rollout.jsonl"
            path.write_bytes(
                _record("event_msg", type="task_started", turn_id="original")
                + _record(
                    "response_item",
                    type="message",
                    role="user",
                    content=[{"type": "input_text", "text": "Original turn"}],
                )
                + _record("event_msg", type="task_complete", turn_id="original")
                + _record("event_msg", type="task_started", turn_id="active")
                + _record(
                    "response_item",
                    type="message",
                    role="user",
                    content=[{"type": "input_text", "text": "New turn"}],
                )
                + _completed(
                    "original",
                    "patch-id",
                    "FileChange",
                    status="failed",
                    stderr="Recorded patch failure",
                    changes={"note.txt": {"type": "add", "content": "hello\n"}},
                )
            )
            reader = RolloutReader(path)
            reader.read_appended()
            original_turn, active_turn = reader.turns
            entry = original_turn.entries[1]
            assert isinstance(entry, ToolActivity)
            self.assertEqual(entry.id, "entry-6")
            with path.open("ab") as stream:
                stream.write(
                    _call("patch-id", "apply_patch", patch) + _output("patch-id", "Model response")
                )
            reader.read_appended()
            self.assertEqual(reader.turns, parse_rollout(path))

        self.assertEqual(len(active_turn.entries), 1)
        self.assertIs(reader.changes[-1].entry, entry)
        self.assertEqual(reader.changes[-1].turn_id, original_turn.id)
        self.assertEqual(entry.patch_status, "Failed")
        self.assertEqual(entry.patch_output, "Recorded patch failure")
        self.assertEqual(entry.output, "Model response")
        self.assertEqual(entry.arguments, patch)

    def test_paginated_history_folds_the_script_preview_and_preserves_raw_output(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "rollout.jsonl"
            path.write_bytes(
                _record("session_meta", history_mode="paginated")
                + _call("outer", "exec", 'text(await tools.exec_command({cmd:"printf example"}));')
                + _output(
                    "outer",
                    EXEC_HEADER,
                    json.dumps({"chunk_id": "fixture", "output": "Printed result", "exit_code": 0}),
                )
            )
            (entry,) = parse_rollout(path)[0].entries

        main, raw = render_entry(entry).split('<details class="tool-raw">')
        self.assertIn('<details class="tool-script">', main)
        self.assertIn("<summary>Script preview</summary>", main)
        self.assertIn("Printed result</code>", main)
        self.assertIn("Printed result", raw)
