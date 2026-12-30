import sqlite3
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from codex_browser.settings import SettingsStore


class SettingsStoreTests(TestCase):
    def setUp(self) -> None:
        directory = self.enterContext(TemporaryDirectory())
        self.path = Path(directory) / "reader" / "settings.sqlite3"
        self.store = SettingsStore(self.path)

    def test_missing_store_leaves_defaults_to_the_page(self) -> None:
        self.assertEqual(self.store.read(), ({}, None))
        self.assertFalse(self.path.exists())

    def test_skips_unknown_and_invalid_values_on_read(self) -> None:
        self.store.write({"appearance": "dark", "theme": "retired", "future": "on"})

        values, notice = SettingsStore(self.path).read()

        self.assertEqual(values, {"appearance": "dark", "theme": None})
        self.assertEqual(notice, "Saved settings skipped: future, theme.")

    def test_updates_one_key_and_imports_only_missing_values(self) -> None:
        self.store.write({"appearance": "dark", "future": "on"})
        reopened = SettingsStore(self.path)
        reopened.write({"appearance": "light", "theme": "gruvbox"}, missing_only=True)
        self.assertEqual(self.store.read()[0], {"appearance": "dark", "theme": "gruvbox"})

        reopened.write({"theme": "catppuccin"})

        with closing(sqlite3.connect(self.path)) as connection:
            rows = connection.execute("SELECT name, value FROM settings").fetchall()
        self.assertEqual(dict(rows), {"appearance": "dark", "theme": "catppuccin", "future": "on"})

    def test_corrupt_store_allows_load_with_defaults(self) -> None:
        self.path.parent.mkdir()
        self.path.write_text("unreadable settings")

        values, notice = self.store.read()

        self.assertEqual(values, {})
        self.assertEqual(notice, "Saved settings could not be read. Using defaults.")
