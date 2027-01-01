"""Look up display names for threads in local Codex metadata."""

import json
import os
import sqlite3
import tomllib
from collections.abc import Iterable
from contextlib import closing
from dataclasses import dataclass
from itertools import batched
from pathlib import Path


@dataclass(frozen=True)
class ThreadNames:
    """Read names from the Codex home selected by the launcher."""

    index_path: Path
    database_path: Path

    @classmethod
    def from_environment(cls) -> ThreadNames:
        """Locate the session index and the Codex state database."""
        codex_home = os.environ.get("CODEX_HOME")
        home = Path(codex_home).absolute() if codex_home else Path.home() / ".codex"
        sqlite_home = _sqlite_home(home)
        return cls(home / "session_index.jsonl", sqlite_home / "state_5.sqlite")

    @property
    def sessions(self) -> Path:
        """Locate the rollouts alongside the session index."""
        return self.index_path.with_name("sessions")

    @property
    def app_server_socket(self) -> Path:
        """Locate the managed daemon for the launcher's Codex home."""
        return self.index_path.parent / "app-server-control" / "app-server-control.sock"

    def find(self, thread_id: str) -> str | None:
        """Find the same display name used when browsing threads."""
        return self.find_many((thread_id,)).get(thread_id)

    def find_many(self, thread_ids: Iterable[str]) -> dict[str, str]:
        """Find display names together so the session index is read at most once.

        A paginated thread's SQLite row is authoritative even when its name is
        empty. Older rows can have a prompt-derived title, so use the index for
        their display names.
        """
        requested = set(thread_ids)
        paginated = self._paginated_names(requested) if requested else {}
        names = self._indexed_names(requested - paginated.keys())
        names.update((thread_id, name) for thread_id, name in paginated.items() if name)
        return names

    def _paginated_names(self, thread_ids: set[str]) -> dict[str, str | None]:
        """Read authoritative names in batches that fit SQLite's parameter limit."""
        names = {}
        try:
            uri = self.database_path.as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=0.1)) as database:
                for batch in batched(thread_ids, 900):
                    parameters = ", ".join("?" for _ in batch)
                    rows = database.execute(
                        "SELECT id, name FROM threads "
                        f"WHERE history_mode = 'paginated' AND id IN ({parameters})",
                        batch,
                    )
                    names.update((thread_id, _display_name(name)) for thread_id, name in rows)
        except sqlite3.Error:
            return {}
        return names

    def _indexed_names(self, thread_ids: set[str]) -> dict[str, str]:
        """Use the latest complete entry per thread, including a name clear."""
        names: dict[str, str] = {}
        if not thread_ids:
            return names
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
                        and isinstance(thread_id := row.get("id"), str)
                        and thread_id in thread_ids
                        and isinstance(row.get("thread_name"), str)
                    ):
                        name = _display_name(row["thread_name"])
                        if name is None:
                            names.pop(thread_id, None)
                        else:
                            names[thread_id] = name
        except OSError:
            return {}
        return names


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
