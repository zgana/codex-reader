import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from codex_browser.patches import recorded_patch
from codex_browser.render import render_entry
from codex_browser.rollout import RolloutReader, parse_rollout
from codex_browser.transcript import PatchLine, ToolActivity

PATCH = """*** Begin Patch
*** Add File: new.py
+print("<tag>")
+
*** Update File: old.py
*** Move to: new name.py
@@ def example():
     number = 1
-    return False
+    return True
@@
-old_text = 1
+new_text = 2
*** End of File
*** Delete File: old.txt
*** Update File: path with spaces
*** Move to: another path
*** End Patch"""


def _record(**payload: object) -> bytes:
    return (json.dumps({"type": "response_item", "payload": payload}) + "\n").encode()


class PatchDiffTests(TestCase):
    def test_direct_multifile_patch_keeps_the_recorded_lines_and_result(self) -> None:
        records = _record(type="custom_tool_call", name="apply_patch", call_id="p", input=PATCH)
        records += _record(
            type="custom_tool_call_output", call_id="p", output="Patch rejected <tag>"
        )
        with TemporaryDirectory() as directory:
            path = Path(directory) / "rollout.jsonl"
            path.write_bytes(records)
            entry = parse_rollout(path)[0].entries[0]

        assert isinstance(entry, ToolActivity)
        added, moved, deleted, rename = entry.patch_files
        self.assertEqual(
            [(file.operation, file.path, file.destination) for file in entry.patch_files],
            [
                ("Add", "new.py", None),
                ("Move", "old.py", "new name.py"),
                ("Delete", "old.txt", None),
                ("Move", "path with spaces", "another path"),
            ],
        )
        self.assertEqual(added.hunks[0].lines[-1], PatchLine("+", ""))
        self.assertEqual(moved.hunks[0].anchor, "@@ def example():")
        self.assertEqual(moved.hunks[0].lines[0], PatchLine(" ", "    number = 1"))
        self.assertTrue(moved.hunks[1].end_of_file)
        self.assertEqual(deleted.hunks, ())
        self.assertEqual(rename.hunks, ())

        diff, raw = render_entry(entry).split('<details class="tool-raw">')
        self.assertIn("apply_patch<span", diff)
        self.assertIn("4 files", diff)
        self.assertIn("old.py → new name.py", diff)
        self.assertIn('class="patch-line added"', diff)
        self.assertIn('class="patch-line removed"', diff)
        self.assertIn('class="patch-line context"', diff)
        self.assertIn('class="syntax-k">return</span>', diff)
        self.assertIn("&lt;tag&gt;", diff)
        self.assertIn("Patch rejected &lt;tag&gt;", diff)
        self.assertIn("Patch rejected &lt;tag&gt;", raw)
        self.assertIn("<summary>Raw</summary>", raw)
        self.assertIn("*** Begin Patch", raw)

    def test_exec_literal_shows_pending_diff_and_late_failure_on_same_entry(self) -> None:
        source = (
            '// @exec: {"yield_time_ms": 1000}\n'
            "text(await tools.apply_patch(`*** Begin Patch\n*** Add File: example.unknown\n"
            r"+The \` symbol and \${variable}"
            "\n*** End Patch`));"
        )
        failed = "Script failed\nWall time 0.0 seconds\nOutput:\n"
        with TemporaryDirectory() as directory:
            path = Path(directory) / "rollout.jsonl"
            path.write_bytes(
                _record(type="custom_tool_call", name="exec", call_id="p", input=source)
            )
            reader = RolloutReader(path)
            reader.read_appended()
            entry = reader.turns[0].entries[0]
            assert isinstance(entry, ToolActivity)
            self.assertEqual(
                entry.patch_files[0].hunks[0].lines[0].text, "The ` symbol and ${variable}"
            )
            self.assertNotIn('class="patch-result"', render_entry(entry))
            with path.open("ab") as stream:
                stream.write(
                    _record(
                        type="custom_tool_call_output",
                        call_id="p",
                        output=[
                            {"type": "input_text", "text": failed},
                            {"type": "input_text", "text": "Could not write file"},
                        ],
                    )
                )
            reader.read_appended()
            self.assertIs(reader.changes[-1].entry, entry)
            self.assertEqual(reader.turns, parse_rollout(path))

        diff, raw = render_entry(entry).split('<details class="tool-raw">')
        self.assertIn('class="patch-files"', diff)
        self.assertIn('class="patch-result"', diff)
        self.assertIn("Could not write file", diff)
        self.assertIn("Script failed", raw)
        self.assertIn("Could not write file", raw)

    def test_unrecognized_calls_leave_the_raw_view_available(self) -> None:
        script = f"text(await tools.apply_patch({json.dumps(PATCH)}));"
        cases = (
            ("exec", script + "text('another result')"),
            ("exec", "text(await tools.apply_patch(computedPatch));"),
            ("apply_patch", PATCH.removesuffix("*** End Patch")),
            ("apply_patch", PATCH.replace("-old_text = 1", "invalid unmarked line")),
        )
        self.assertTrue(recorded_patch("exec", script))
        for name, source in cases:
            with self.subTest(name=name, source=source):
                self.assertEqual(recorded_patch(name, source), ())
                html = render_entry(ToolActivity("entry", name, source, "Recorded response"))
                self.assertIn(">Arguments</h2>", html)
                self.assertIn("Recorded response", html)
                self.assertNotIn('class="patch-files"', html)
