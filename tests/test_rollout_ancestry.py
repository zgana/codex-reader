import asyncio
import json
import re
import sqlite3
from contextlib import closing
from os import utime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from urllib.parse import urlsplit

from fastapi import FastAPI
from starlette.types import Message
from typer.testing import CliRunner

from codex_browser.cli import app
from codex_browser.discovery import find_latest_rollout, find_rollout
from codex_browser.rollout import RolloutReader, parse_rollout
from codex_browser.server import TranscriptRegistry, create_app

THREAD = "00000000-0000-0000-0000-000000000001"
RETRY = "00000000-0000-0000-0000-000000000002"
NEXT = "00000000-0000-0000-0000-000000000003"


def record(ordinal: int, kind: str, payload: dict[str, object]) -> bytes:
    return (json.dumps({"ordinal": ordinal, "type": kind, "payload": payload}) + "\n").encode()


def header(
    ordinal: int = 0, base: dict[str, str | int] | None = None, thread: str = THREAD
) -> bytes:
    return record(
        ordinal,
        "session_meta",
        {"id": thread, "cwd": "/workspace", "history_mode": "paginated", "history_base": base},
    )


def message(ordinal: int, text: str, role: str = "user") -> bytes:
    return record(
        ordinal,
        "response_item",
        {"type": "message", "role": role, "content": [{"type": "input_text", "text": text}]},
    )


def position(rollout_id: str, offset: int, ordinal: int) -> dict[str, str | int]:
    return {"thread_id": rollout_id, "end_byte_offset": offset, "end_ordinal_exclusive": ordinal}


async def get(reader_app: FastAPI, url: str) -> tuple[int, str]:
    target = urlsplit(url)
    sent: list[Message] = []

    async def receive() -> Message:
        return {"type": "http.request"}

    async def send(event: Message) -> None:
        sent.append(event)

    await reader_app(
        {
            "type": "http",
            "method": "GET",
            "scheme": "http",
            "path": target.path,
            "query_string": target.query.encode(),
            "headers": [(b"accept", b"application/json")],
        },
        receive,
        send,
    )
    return sent[0]["status"], sent[1]["body"].decode()


class RolloutAncestryTests(TestCase):
    def setUp(self) -> None:
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.first = self.rollout_path("30", THREAD)
        self.retry = self.rollout_path("31", f"{THREAD}_{RETRY}")
        self.prefix = (
            header() + message(1, "Earlier prompt") + message(2, "Earlier reply", "assistant")
        )
        self.first.write_bytes(
            self.prefix + message(3, "Retried prompt") + message(4, "Abandoned reply", "assistant")
        )
        self.base = position(THREAD, len(self.prefix), 3)
        self.retry.write_bytes(
            header(3, self.base)
            + message(4, "Retried prompt")
            + message(5, "Fresh reply", "assistant")
        )
        # Copying history can make the abandoned file look more recent.
        utime(self.first, (3, 3))
        utime(self.retry, (2, 2))
        self.enterContext(
            patch.dict(
                "os.environ", {"CODEX_HOME": str(self.home), "CODEX_SQLITE_HOME": str(self.home)}
            )
        )

    def rollout_path(self, day: str, identity: str) -> Path:
        directory = self.home / "sessions" / "2026" / "12" / day
        directory.mkdir(parents=True, exist_ok=True)
        return directory / f"rollout-2026-12-{day}T00-00-00-{identity}.jsonl"

    def index(self, path: Path) -> None:
        with closing(sqlite3.connect(self.home / "state_5.sqlite")) as db, db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS threads (id TEXT PRIMARY KEY, rollout_path TEXT)"
            )
            db.execute("INSERT OR REPLACE INTO threads VALUES (?, ?)", (THREAD, str(path)))

    def assert_retried_page(self, page: str) -> None:
        self.assertIn("Earlier prompt", page)
        self.assertIn("Earlier reply", page)
        self.assertIn("Fresh reply", page)
        self.assertNotIn("Abandoned reply", page)
        self.assertEqual(page.count(">Retried prompt<"), 1)

    def test_cli_and_picker_open_the_same_complete_conversation(self) -> None:
        runner = CliRunner(env={"CODEX_THREAD_ID": THREAD})
        for args in (
            ["--thread", THREAD],
            ["--latest"],
            ["--foreground"],
            ["--file", str(self.retry)],
        ):
            with self.subTest(args=args), patch("codex_browser.cli.ReaderServer") as server:
                result = runner.invoke(app, [*args, "--no-open"], catch_exceptions=False)
                self.assertEqual(result.exit_code, 0, result.output)
                reader_app = server.call_args.args[0]
                status, page = asyncio.run(get(reader_app, "/"))
                self.assertEqual(status, 200)
                self.assert_retried_page(page)

        reader_app = create_app(self.first, settings_path=self.home / "settings.sqlite3")
        status, page = asyncio.run(get(reader_app, "/"))
        self.assertEqual(status, 200)
        self.assertIn("Abandoned reply", page)
        self.assertNotIn("Fresh reply", page)
        thread_url = page.split('data-threads-url="', 1)[1].split('"', 1)[0]
        status, body = asyncio.run(get(reader_app, thread_url))
        self.assertEqual(status, 200)
        (row,) = json.loads(body)["threads"]
        self.assertEqual(row["thread_id"], THREAD)
        self.assertEqual(row["rollout"], self.retry.relative_to(self.home / "sessions").as_posix())
        status, body = asyncio.run(get(reader_app, row["url"]))
        self.assertEqual(status, 200)
        status, page = asyncio.run(get(reader_app, json.loads(body)["url"]))
        self.assertEqual(status, 200)
        self.assert_retried_page(page)

    def test_selection_rejects_a_stale_index_and_reports_competing_tips(self) -> None:
        for path in (self.retry, self.first, self.home / "gone.jsonl"):
            with self.subTest(path=path):
                self.index(path)
                self.assertEqual(find_rollout(THREAD), self.retry)
                self.assertEqual(find_latest_rollout(), self.retry)

        other = self.rollout_path("31", f"{THREAD}_{NEXT}")
        other.write_bytes(header(3, self.base) + message(4, "Another retry"))
        with self.assertRaisesRegex(ValueError, "Multiple rollouts match"):
            find_rollout(THREAD)
        with self.assertRaisesRegex(ValueError, "Multiple rollouts match"):
            find_latest_rollout()
        self.index(self.retry)
        self.assertEqual(find_rollout(THREAD), self.retry)
        self.assertEqual(find_latest_rollout(), self.retry)
        with self.assertRaisesRegex(ValueError, "No rollout found"):
            find_rollout("unknown")

    def test_latest_uses_the_current_file_to_rank_threads(self) -> None:
        legacy = self.rollout_path("31", "legacy")
        legacy.write_bytes(b'{"type":"session_meta","payload":{"id":"legacy"}}\n')
        utime(legacy, (2.5, 2.5))
        self.assertEqual(find_rollout("legacy"), legacy)
        self.assertEqual(find_latest_rollout(), legacy)

    def test_nested_prefixes_keep_order_and_ids_as_the_leaf_grows(self) -> None:
        middle = self.retry.read_bytes()
        with self.retry.open("ab") as source:
            source.write(message(6, "Another abandoned prompt"))
        tip = self.rollout_path("31", f"{THREAD}_{NEXT}")
        tip.write_bytes(header(6, position(RETRY, len(middle), 6)) + message(7, "Newest prompt"))
        reader = RolloutReader(tip)
        reader.read_appended()
        turns = [
            ["Earlier prompt", "Earlier reply"],
            ["Retried prompt", "Fresh reply"],
            ["Newest prompt"],
        ]
        self.assertEqual([[entry.text for entry in turn.entries] for turn in reader.turns], turns)
        ids = [change.entry.id for change in reader.changes]
        with tip.open("ab") as source:
            source.write(message(8, "Newest reply", "assistant"))
        reader.read_appended()
        current_ids = [change.entry.id for change in reader.changes]
        self.assertEqual(current_ids[:-1], ids)
        self.assertEqual(len(set(current_ids)), len(current_ids))
        self.assertEqual(reader.turns, parse_rollout(tip))
        self.assertEqual(reader.thread_id, THREAD)
        self.assertIsNone(reader.history_notice)

    def test_open_logical_thread_switches_and_physical_file_stays_bound(self) -> None:
        continuation = self.retry.read_bytes()
        self.retry.unlink()
        with self.first.open("ab") as source:
            source.write(message(5, "Another abandoned reply", "assistant"))
        self.enterContext(patch("codex_browser.server._SOURCE_CHECK_INTERVAL", 0))
        registry = TranscriptRegistry()
        physical = registry.open_rollout(self.first)
        logical = registry.open_rollout(self.first, thread_id=THREAD)
        settings_path = self.home / "settings.sqlite3"
        reader_app = create_app(transcripts=registry, settings_path=settings_path)
        url = f"/transcripts/{logical}"
        physical_url = f"/transcripts/{physical}"
        self.assertNotEqual(url, physical_url)

        status, before = asyncio.run(get(reader_app, url))
        self.assertEqual(status, 200)
        self.assertIn("Another abandoned reply", before)
        original_ids = re.findall(r'<article class="\w+" id="([^"]+)"', before)
        cursor = len(original_ids)
        self.assertIn(f'data-cursor="{cursor}" data-revision="0"', before)

        self.retry.write_bytes(continuation)
        updates_url = f"{url}/updates"
        stale = f"{updates_url}?after={cursor}&revision=0"
        status, body = asyncio.run(get(reader_app, stale))
        self.assertEqual(status, 200)
        snapshot = json.loads(body)
        self.assertEqual(snapshot["revision"], 1)
        self.assertLess(snapshot["cursor"], cursor)
        self.assertEqual(snapshot["entries"], [])
        replacement = snapshot["replacement"]
        self.assert_retried_page(replacement)
        replaced_ids = re.findall(r'<article class="\w+" id="([^"]+)"', replacement)
        self.assertEqual(replaced_ids[:2], original_ids[:2])
        self.assertFalse(set(original_ids[2:]).intersection(replaced_ids))

        self.assertEqual(registry.open_rollout(self.retry, thread_id=THREAD), logical)
        status, fresh = asyncio.run(get(reader_app, url))
        self.assertEqual(status, 200)
        self.assertIn(replacement.strip(), fresh)
        status, body = asyncio.run(get(reader_app, stale))
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(body), snapshot)

        status, old_file = asyncio.run(get(reader_app, physical_url))
        self.assertEqual(status, 200)
        self.assertIn("Another abandoned reply", old_file)
        self.assertNotIn("Fresh reply", old_file)
        status, body = asyncio.run(get(reader_app, f"{physical_url}/updates?after={cursor}"))
        self.assertEqual(status, 200)
        self.assertIsNone(json.loads(body)["replacement"])

        with self.retry.open("ab") as source:
            source.write(message(6, "Reply after the switch", "assistant"))
        status, body = asyncio.run(
            get(reader_app, f"{updates_url}?after={snapshot['cursor']}&revision=1")
        )
        self.assertEqual(status, 200)
        latest = json.loads(body)
        self.assertEqual(latest["revision"], 1)
        self.assertIsNone(latest["replacement"])
        (entry,) = latest["entries"]
        self.assertIn("Reply after the switch", entry["html"])

    def test_bad_cutoffs_show_the_selected_file_with_a_diagnostic(self) -> None:
        for offset, ordinal in (
            (len(self.prefix) - 1, 3),
            (len(self.prefix), 2),
            (len(self.prefix), 4),
            (self.first.stat().st_size + 1, 3),
        ):
            with self.subTest(offset=offset, ordinal=ordinal):
                self.retry.write_bytes(
                    header(3, position(THREAD, offset, ordinal)) + message(4, "Retry")
                )
                reader = RolloutReader(self.retry)
                reader.read_appended()
                self.assertIn("Partial history. Invalid history cutoff", reader.history_notice)
                self.assertEqual(
                    [entry.text for turn in reader.turns for entry in turn.entries], ["Retry"]
                )

    def test_missing_ancestor_is_marked_in_the_browser(self) -> None:
        self.first.unlink()
        reader_app = create_app(self.retry, settings_path=self.home / "settings.sqlite3")
        status, page = asyncio.run(get(reader_app, "/"))
        self.assertEqual(status, 200)
        self.assertIn("Partial history. Missing source rollout", page)
        self.assertIn("Retried prompt", page)

    def test_partial_header_can_finish_after_the_page_opens(self) -> None:
        self.first.unlink()
        complete = self.retry.read_bytes()
        self.retry.write_bytes(complete[:20])
        reader_app = create_app(self.retry, settings_path=self.home / "settings.sqlite3")
        status, page = asyncio.run(get(reader_app, "/"))
        self.assertEqual(status, 200)
        self.assertIn('id="history-notice" role="status" hidden', page)
        url = page.split('data-updates-url="', 1)[1].split('"', 1)[0]
        with self.retry.open("ab") as source:
            source.write(complete[20:])
        status, body = asyncio.run(get(reader_app, f"{url}?after=0"))
        self.assertEqual(status, 200)
        updates = json.loads(body)
        self.assertIn("Partial history. Missing source rollout", updates["history_notice"])
        self.assertEqual(len(updates["entries"]), 2)
        self.assertIn("Retried prompt", updates["entries"][0]["html"])

    def test_cycle_is_reported_without_replaying_the_source(self) -> None:
        self.first.write_bytes(header(0, position(RETRY, self.retry.stat().st_size, 6)))
        reader = RolloutReader(self.retry)
        reader.read_appended()
        self.assertIn("Partial history. Cycle in rollout ancestry", reader.history_notice)
        self.assertEqual(len(reader.turns), 1)
