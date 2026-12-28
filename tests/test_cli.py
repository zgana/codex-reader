from os import utime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from typer.testing import CliRunner

from codex_browser.cli import app
from codex_browser.server import create_app


class TranscriptSelectionTests(TestCase):
    def test_explicit_selectors_take_precedence_over_environment_thread(self) -> None:
        with TemporaryDirectory() as directory:
            codex_home = Path(directory)
            sessions = codex_home / "sessions" / "2026" / "12" / "28"
            sessions.mkdir(parents=True)
            current_rollout = sessions / "rollout-2026-12-28-current-thread.jsonl"
            other_rollout = sessions.parent / "27" / "rollout-2026-12-27-other-thread.jsonl"
            other_rollout.parent.mkdir()
            saved_rollout = codex_home / "saved.jsonl"
            for mtime, path in enumerate((current_rollout, other_rollout, saved_rollout), start=1):
                path.touch()
                utime(path, (mtime, mtime))

            runner = CliRunner(env={"CODEX_HOME": directory, "CODEX_THREAD_ID": "current-thread"})
            for args, expected in (
                ([], current_rollout),
                (["--thread", "other-thread"], other_rollout),
                (["--file", str(saved_rollout)], saved_rollout),
                (["--latest"], other_rollout),
            ):
                with self.subTest(args=args):
                    with (
                        patch("codex_browser.cli.create_app", wraps=create_app) as make_app,
                        patch("codex_browser.cli.uvicorn.run") as run_server,
                    ):
                        result = runner.invoke(app, args, catch_exceptions=False)

                    self.assertEqual(result.exit_code, 0, result.output)
                    make_app.assert_called_once_with(expected)
                    run_server.assert_called_once()
