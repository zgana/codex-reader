"""Keep reader preferences across browser origins and server launches."""

import os
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

SETTING_OPTIONS = {
    "appearance": (("system", "System"), ("light", "Light"), ("dark", "Dark")),
    "theme": (
        ("default", "Default"),
        ("catppuccin", "Catppuccin"),
        ("gruvbox", "Gruvbox"),
        ("nord", "Nord"),
        ("kanagawa", "Kanagawa"),
    ),
    "order": (("oldest", "Oldest first"), ("newest", "Newest first")),
    "width": (("default", "Default"), ("wide", "Wide"), ("full", "Full")),
    "streaming": (("off", "Off"), ("on", "On")),
}


def state_directory() -> Path:
    """Locate the reader's per-user application state."""
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "codex-reader"
    state_home = os.environ.get("XDG_STATE_HOME")
    return (Path(state_home) if state_home else Path.home() / ".local" / "state") / "codex-reader"


def is_supported_setting(name: str, value: object) -> bool:
    """Check whether a saved value can be used by the current reader."""
    return any(value == option for option, _ in SETTING_OPTIONS.get(name, ()))


class SettingsStore:
    """Save one row per preference so separate launches can update independent keys."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def read(self) -> tuple[dict[str, str | None], str | None]:
        """Load preferences and flag values that need a default.

        Mark invalid stored values as null so a browser import can tell them
        apart from preferences that have never been saved.
        """
        try:
            self.path.stat()
            uri = self.path.resolve().as_uri() + "?mode=ro"
            with closing(sqlite3.connect(uri, uri=True, timeout=1)) as connection:
                rows = connection.execute("SELECT name, value FROM settings").fetchall()
        except FileNotFoundError:
            return {}, None
        except OSError, sqlite3.Error:
            return {}, "Saved settings could not be read. Using defaults."

        values = {}
        ignored = []
        for name, value in rows:
            if is_supported_setting(name, value):
                values[name] = value
            else:
                ignored.append(str(name))
                if name in SETTING_OPTIONS:
                    values[name] = None
        notice = f"Saved settings skipped: {', '.join(sorted(ignored))}." if ignored else None
        return values, notice

    def write(self, values: dict[str, str], *, missing_only: bool = False) -> None:
        """Save changed keys together and leave other saved preferences in place."""
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=1)) as connection, connection:
            connection.execute(
                "CREATE TABLE IF NOT EXISTS settings (name TEXT PRIMARY KEY, value TEXT NOT NULL)"
            )
            statement = "INSERT INTO settings (name, value) VALUES (?, ?) ON CONFLICT(name) "
            statement += "DO NOTHING" if missing_only else "DO UPDATE SET value = excluded.value"
            connection.executemany(statement, values.items())
