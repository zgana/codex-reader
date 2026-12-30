"""Look up display names for threads in local Codex metadata."""

import json
import os
import sqlite3
import tomllib
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from .discovery import codex_home_directory


@dataclass(frozen=True)
class ThreadNames:
    """Read names from the Codex home selected by the launcher."""

    index_path: Path
    database_path: Path

    @classmethod
    def from_environment(cls) -> ThreadNames:
        """Locate the session index and the Codex state database."""
        home = codex_home_directory().absolute()
        sqlite_home = _sqlite_home(home)
        return cls(home / "session_index.jsonl", sqlite_home / "state_5.sqlite")

    def find(self, thread_id: str) -> str | None:
        """Find the display name, using the index for older or unavailable state.

        A paginated thread's SQLite row is authoritative even when its name is
        empty. Older rows can have a prompt-derived title, so use the index for
        their display names.
        """
        try:
            uri = self.database_path.as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=0.1)) as database:
                row = database.execute(
                    "SELECT history_mode, name FROM threads WHERE id = ?", (thread_id,)
                ).fetchone()
        except sqlite3.Error:
            row = None
        if row is not None and row[0] == "paginated":
            return _display_name(row[1])
        return self._indexed_name(thread_id)

    def _indexed_name(self, thread_id: str) -> str | None:
        """Use the latest complete entry for the thread, including a name clear."""
        name = None
        try:
            with self.index_path.open("rb") as index:
                for line in index:
                    if not line.endswith(b"\n"):
                        break
                    try:
                        row = json.loads(line)
                    except ValueError, RecursionError:
                        continue
                    if (
                        isinstance(row, dict)
                        and row.get("id") == thread_id
                        and isinstance(row.get("thread_name"), str)
                    ):
                        name = _display_name(row["thread_name"])
        except OSError:
            return None
        return name


def _sqlite_home(home: Path) -> Path:
    """Honor the SQLite location in the Codex home config or environment."""
    try:
        with (home / "config.toml").open("rb") as config:
            configured = tomllib.load(config).get("sqlite_home")
    except OSError, ValueError:
        configured = None
    if isinstance(configured, str) and configured:
        return home / configured
    override = os.environ.get("CODEX_SQLITE_HOME")
    return Path(override).absolute() if override else home


def _display_name(value: object) -> str | None:
    """Accept a nonblank name that can be sent to the browser as UTF-8."""
    if isinstance(value, str):
        name = value.strip()
        try:
            name.encode("utf-8")
        except UnicodeEncodeError:
            return None
        return name or None
    return None
