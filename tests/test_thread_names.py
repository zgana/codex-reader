import json
import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from codex_browser.thread_names import ThreadNames


class ThreadNamesTests(TestCase):
    def setUp(self) -> None:
        self.home = Path(self.enterContext(TemporaryDirectory()))
        self.names = ThreadNames(self.home / "session_index.jsonl", self.home / "state_5.sqlite")

    def test_paginated_name_takes_precedence_and_can_be_cleared(self) -> None:
        self.append_index("modern", "Old indexed name")
        self.write_thread("modern", "paginated", "<Current & named>")

        self.assertEqual(self.names.find("modern"), "<Current & named>")
        self.write_thread("modern", "paginated", None)
        self.assertIsNone(self.names.find("modern"))

    def test_legacy_and_missing_database_use_latest_complete_index_entry(self) -> None:
        self.write_thread("legacy", "legacy", None)
        self.append_index("legacy", "Initial name")
        self.append_index("legacy", "Renamed")
        self.append_index("other", "Another thread")
        with self.names.index_path.open("ab") as index:
            index.write(b'invalid JSON\n{"id":"legacy","thread_name":"Unfinished"}')

        self.assertEqual(self.names.find("legacy"), "Renamed")
        self.assertEqual(self.names.find("other"), "Another thread")
        self.assertIsNone(self.names.find("unknown"))
        with self.names.index_path.open("ab") as index:
            index.write(b"\n")
        self.append_index("legacy", "")
        self.names.database_path.unlink()
        self.assertIsNone(self.names.find("legacy"))
        self.assertEqual(self.names.find("other"), "Another thread")
        self.assertFalse(self.names.database_path.exists())

    def test_sqlite_location_can_differ_from_the_session_index(self) -> None:
        with patch.dict(
            "os.environ", {"CODEX_HOME": str(self.home), "CODEX_SQLITE_HOME": "/state"}
        ):
            names = ThreadNames.from_environment()
            self.assertEqual(names.index_path, self.names.index_path)
            self.assertEqual(names.database_path, Path("/state/state_5.sqlite"))

            (self.home / "config.toml").write_text('sqlite_home = "local-state"\n')
            configured = ThreadNames.from_environment()
            self.assertEqual(configured.database_path, self.home / "local-state" / "state_5.sqlite")

    def test_batch_lookup_preserves_the_title_precedence_per_thread(self) -> None:
        for thread_id in ("modern", "cleared", "legacy", "index-only"):
            self.append_index(thread_id, f"Indexed {thread_id}")
        self.write_thread("modern", "paginated", "Current name")
        self.write_thread("cleared", "paginated", None)
        self.write_thread("legacy", "legacy", "Prompt-derived title")

        self.assertEqual(
            self.names.find_many(["legacy", "cleared", "modern", "index-only", "missing"]),
            {
                "legacy": "Indexed legacy",
                "modern": "Current name",
                "index-only": "Indexed index-only",
            },
        )

    def append_index(self, thread_id: str, name: str) -> None:
        record = json.dumps({"id": thread_id, "thread_name": name})
        with self.names.index_path.open("a", encoding="utf-8") as index:
            index.write(record + "\n")

    def write_thread(self, thread_id: str, mode: str, name: str | None) -> None:
        with closing(sqlite3.connect(self.names.database_path)) as database, database:
            database.execute(
                "CREATE TABLE IF NOT EXISTS threads ("
                "id TEXT PRIMARY KEY, history_mode TEXT, name TEXT, title TEXT)"
            )
            database.execute(
                "INSERT OR REPLACE INTO threads VALUES (?, ?, ?, 'First user message')",
                (thread_id, mode, name),
            )
