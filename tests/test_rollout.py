from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from codex_browser.rollout import RolloutReader, SessionMetadata, parse_rollout
from codex_browser.transcript import Message, ToolActivity, Turn

FIXTURE = Path(__file__).parent / "fixtures" / "saved-rollout.jsonl"


class SessionMetadataTests(TestCase):
    def test_identifies_guardian_reviews_by_source(self) -> None:
        self.assertTrue(
            SessionMetadata.from_payload({"thread_source": "guardian_review"}).guardian_review
        )
        self.assertTrue(
            SessionMetadata.from_payload(
                {"source": {"subagent": {"other": "guardian"}}}
            ).guardian_review
        )
        self.assertFalse(
            SessionMetadata.from_payload(
                {"name": "Guardian Review", "source": "cli"}
            ).guardian_review
        )


class ParseRolloutTests(TestCase):
    def test_saved_conversation(self) -> None:
        turns = parse_rollout(FIXTURE)

        self.assertEqual(
            turns,
            [
                Turn(
                    id="turn-2",
                    entries=[
                        Message("entry-3", "user", "Which notes are ready?"),
                        Message("entry-5", "assistant", "I’ll check the index."),
                        ToolActivity(
                            "entry-6",
                            "lookup_notes",
                            '{"status":"ready"}',
                            "note-b\n\nChecked today",
                        ),
                        ToolActivity("entry-7", "read_index", "notes", "note-a, note-b"),
                        Message("entry-10", "user", "Just the latest one, please."),
                        Message("entry-12", "assistant", "**Note B** is ready."),
                    ],
                ),
                Turn(
                    id="turn-15",
                    entries=[
                        Message("entry-16", "user", "Thanks."),
                        Message("entry-17", "assistant", "You’re welcome."),
                    ],
                ),
            ],
        )
        self.assertEqual(parse_rollout(FIXTURE), turns)

    def test_finish_partial_result_without_changing_entry_id(self) -> None:
        call = b'{"type":"response_item","payload":{"type":"function_call","call_id":"1","name":"lookup","arguments":"{}"}}\n'
        partial = b'{"type":"response_item","payload":{"type":"function_call_output","call_id":"1","output":"'
        with TemporaryDirectory() as directory:
            path = Path(directory) / "rollout.jsonl"
            path.write_bytes(call + partial + b"\xc3")
            self.assertEqual(
                parse_rollout(path),
                [Turn("turn-1", [ToolActivity("entry-1", "lookup", "{}")])],
            )

            with path.open("ab") as source:
                source.write(b'\xa9"}}')
            self.assertEqual(
                parse_rollout(path),
                [Turn("turn-1", [ToolActivity("entry-1", "lookup", "{}", "é")])],
            )

    def test_invalid_complete_line_reports_location(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "broken.jsonl"
            path.write_bytes(b'{"type":"unfamiliar"}\n{"type":\n')
            with self.assertRaises(ValueError) as error:
                parse_rollout(path)
            self.assertIn(f"{path}:2: invalid JSON", str(error.exception))


class RolloutReaderTests(TestCase):
    def test_undated_turn_recovers_and_late_events_do_not_refresh_it(self) -> None:
        with TemporaryDirectory() as directory, patch("codex_browser.rollout.time") as clock:
            clock.return_value = 1000
            path = Path(directory) / "growing.jsonl"
            path.write_bytes(
                b'{"type":"event_msg","payload":{"type":"task_started","turn_id":"first"}}\n'
                b'{"type":"response_item","payload":{"type":"function_call","call_id":"old","name":"lookup"}}\n'
            )
            reader = RolloutReader(path)
            reader.read_appended()
            self.assertEqual(reader.turn_status, "unknown")

            with path.open("ab") as source:
                source.write(
                    b'{"type":"event_msg","payload":{"type":"task_started","turn_id":"second"}}\n'
                )
            reader.read_appended()
            self.assertEqual(reader.turn_status, "active")

            clock.return_value += 120
            with path.open("ab") as source:
                source.write(
                    b'{"type":"event_msg","payload":{"type":"task_complete","turn_id":"first"}}\n'
                    b'{"type":"token_usage_record","payload":{"turn_id":"first"}}\n'
                    b'{"type":"response_item","payload":{"type":"function_call_output","call_id":"old","output":"late"}}\n'
                )
            reader.read_appended()
            self.assertEqual(reader.turn_status, "unknown")
            self.assertEqual(reader.turns[0].entries[0].output, "late")
            self.assertEqual(reader.changes[-1].entry.id, "entry-2")

            with path.open("ab") as source:
                source.write(b'{"type":"turn_context","payload":{"turn_id":"second"}}\n')
            reader.read_appended()
            self.assertEqual(reader.turn_status, "active")

            with path.open("ab") as source:
                source.write(b'{"type":"event_msg","payload":{"type":"turn_aborted"}}\n')
            reader.read_appended()
            self.assertEqual(reader.turn_status, "idle")

    def test_keeps_the_thread_id_from_the_rollout_header(self) -> None:
        with TemporaryDirectory() as directory:
            path = Path(directory) / "renamed-copy.jsonl"
            path.write_bytes(
                b'{"type":"session_meta","payload":{"id":"own-thread"}}\n'
                b'{"type":"session_meta","payload":{"id":"other-thread"}}\n'
            )
            reader = RolloutReader(path)
            reader.read_appended()
            self.assertEqual(reader.thread_id, "own-thread")

    def test_uses_each_turn_workdir_and_falls_back_to_session_workdir(self) -> None:
        lines = FIXTURE.read_bytes().splitlines(keepends=True)
        session = b'{"type":"session_meta","payload":{"cwd":"/workspace"}}\n'
        context = b'{"type":"turn_context","payload":{"cwd":"/workspace/project"}}\n'
        with TemporaryDirectory() as directory:
            path = Path(directory) / "growing.jsonl"
            path.write_bytes(session + lines[1] + context + lines[2])
            reader = RolloutReader(path)
            reader.read_appended()
            first = Message(
                "entry-4", "user", "Which notes are ready?", PurePosixPath("/workspace/project")
            )
            self.assertEqual(reader.changes[-1].entry, first)

            with path.open("ab") as source:
                source.write(lines[13] + lines[14] + lines[15])
            reader.read_appended()
            second = Message("entry-7", "user", "Thanks.", PurePosixPath("/workspace"))
            self.assertEqual(reader.changes[-1].entry, second)
            self.assertEqual(reader.turns, parse_rollout(path))

    def test_applies_partial_message_once_when_the_newline_arrives(self) -> None:
        lines = FIXTURE.read_bytes().splitlines(keepends=True)
        message = lines[4]
        split = message.index("’".encode()) + 1

        with TemporaryDirectory() as directory:
            path = Path(directory) / "growing.jsonl"
            path.write_bytes(b"".join(lines[:4]))
            reader = RolloutReader(path)
            reader.read_appended()
            first_message = Message("entry-3", "user", "Which notes are ready?")
            self.assertEqual(reader.turns, [Turn("turn-2", [first_message])])

            with path.open("ab") as source:
                source.write(message[:split])
            reader.read_appended()
            self.assertEqual(reader.turns, [Turn("turn-2", [first_message])])

            with path.open("ab") as source:
                source.write(message[split:-1])
            reader.read_appended()
            self.assertEqual(reader.turns, [Turn("turn-2", [first_message])])

            with path.open("ab") as source:
                source.write(b"\n" + lines[7] + b"\n" + lines[11])
            reader.read_appended()
            reader.read_appended()
            self.assertEqual(
                reader.turns,
                [
                    Turn(
                        "turn-2",
                        [
                            first_message,
                            Message("entry-5", "assistant", "I’ll check the index."),
                            Message("entry-8", "assistant", "**Note B** is ready."),
                        ],
                    )
                ],
            )

    def test_updates_the_original_tool_call_with_a_later_result(self) -> None:
        lines = FIXTURE.read_bytes().splitlines(keepends=True)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "growing.jsonl"
            path.write_bytes(b"".join(lines[:8]))
            reader = RolloutReader(path)
            reader.read_appended()
            call = reader.turns[0].entries[2]
            self.assertEqual(call, ToolActivity("entry-6", "lookup_notes", '{"status":"ready"}'))

            with path.open("ab") as source:
                source.write(b"".join(lines[8:]))
            reader.read_appended()
            self.assertIs(reader.turns[0].entries[2], call)
            self.assertEqual(
                call,
                ToolActivity(
                    "entry-6", "lookup_notes", '{"status":"ready"}', "note-b\n\nChecked today"
                ),
            )
            self.assertEqual(reader.turns, parse_rollout(FIXTURE))

    def test_skips_malformed_complete_lines_and_preserves_physical_line_numbers(self) -> None:
        lines = FIXTURE.read_bytes().splitlines(keepends=True)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "broken.jsonl"
            path.write_bytes(lines[4] + b'{"type":\n' + lines[11] + b"\xff")
            reader = RolloutReader(path)
            reader.read_appended()
            self.assertIn(f"{path}:2: invalid JSON", reader.history_notice)
            self.assertNotIn(f"{path}:4:", reader.history_notice)
            self.assertEqual([change.entry.id for change in reader.changes], ["entry-1", "entry-3"])

            with path.open("ab") as source:
                source.write(b"\n" + lines[16])
            reader.read_appended()
            reader.read_appended()
            self.assertEqual(reader.history_notice.count(f"{path}:2: invalid JSON"), 1)
            self.assertEqual(reader.history_notice.count(f"{path}:4: invalid JSON"), 1)
            self.assertEqual(
                reader.turns,
                [
                    Turn(
                        "turn-1",
                        [
                            Message("entry-1", "assistant", "I’ll check the index."),
                            Message("entry-3", "assistant", "**Note B** is ready."),
                            Message("entry-5", "assistant", "You’re welcome."),
                        ],
                    )
                ],
            )
            self.assertEqual(
                [change.entry.id for change in reader.changes], ["entry-1", "entry-3", "entry-5"]
            )
