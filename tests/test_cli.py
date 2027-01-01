from os import utime
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from typer.testing import CliRunner

from codex_browser.cli import app
from codex_browser.server import create_app

_URL = "http://127.0.0.1:55555/transcripts/example"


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
            current_rollout.touch()
            other_rollout.write_bytes(b'{"type":"session_meta","payload":{"id":"other-thread"}}\n')
            saved_rollout.touch()
            for mtime, path in enumerate((current_rollout, other_rollout, saved_rollout), start=1):
                utime(path, (mtime, mtime))

            runner = CliRunner(env={"CODEX_HOME": directory, "CODEX_THREAD_ID": "current-thread"})
            for args, expected, thread_id in (
                (["--foreground"], current_rollout, "current-thread"),
                (["--thread", "other-thread"], other_rollout, "other-thread"),
                (["--file", str(saved_rollout)], saved_rollout, None),
                (["--latest"], other_rollout, "other-thread"),
            ):
                with self.subTest(args=args):
                    with (
                        patch("codex_browser.cli.create_app", wraps=create_app) as make_app,
                        patch("codex_browser.cli.ReaderServer") as server,
                    ):
                        result = runner.invoke(app, args, catch_exceptions=False)

                    self.assertEqual(result.exit_code, 0, result.output)
                    make_app.assert_called_once_with(
                        expected, thread_id=thread_id, app_server_socket=None
                    )
                    server.return_value.run.assert_called_once()

    def test_implicit_selector_launches_in_background_and_opens_browser(self) -> None:
        rollout = Path("transcript.jsonl")
        runner = CliRunner(env={"CODEX_THREAD_ID": "current-thread"})
        with (
            patch("codex_browser.cli.find_rollout", return_value=rollout) as find_rollout,
            patch("codex_browser.cli.open_background", return_value=_URL) as open_background,
            patch("codex_browser.cli.webbrowser.open", return_value=True) as open_browser,
        ):
            result = runner.invoke(app, [], catch_exceptions=False)

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(result.output.strip(), _URL)
        find_rollout.assert_called_once_with("current-thread")
        open_background.assert_called_once_with(rollout, thread_id="current-thread")
        open_browser.assert_called_once_with(_URL)

    def test_background_override_and_no_open(self) -> None:
        with (
            patch("codex_browser.cli.open_background", return_value=_URL) as open_background,
            patch("codex_browser.cli.webbrowser.open") as open_browser,
        ):
            result = CliRunner().invoke(
                app, ["--background", "--file", "saved.jsonl", "--no-open"], catch_exceptions=False
            )

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertEqual(result.output.strip(), _URL)
        open_background.assert_called_once_with(Path("saved.jsonl"), thread_id=None)
        open_browser.assert_not_called()

    def test_attachment_runs_in_foreground_with_an_implicit_thread(self) -> None:
        with TemporaryDirectory() as directory:
            socket = Path(directory) / "app.sock"
            rollout = Path(__file__).parent / "fixtures" / "saved-rollout.jsonl"
            runner = CliRunner(env={"CODEX_THREAD_ID": "target"})
            with (
                patch("codex_browser.cli.find_rollout", return_value=rollout),
                patch("codex_browser.cli.create_app", wraps=create_app) as make_app,
                patch("codex_browser.cli.ReaderServer") as server,
                patch("codex_browser.cli.open_background") as background,
            ):
                args = ["--app-server-socket", str(socket)]
                result = runner.invoke(app, args, catch_exceptions=False)
                self.assertEqual(result.exit_code, 0, result.output)
                make_app.assert_called_once_with(
                    rollout, thread_id="target", app_server_socket=socket
                )
                server.return_value.run.assert_called_once()
                background.assert_not_called()
                for other in (["--background"], ["--file", str(rollout)]):
                    result = runner.invoke(app, [*args, *other], catch_exceptions=False)
                    self.assertEqual(result.exit_code, 2, result.output)

    def test_stop_does_not_resolve_a_rollout(self) -> None:
        with (
            patch("codex_browser.cli.stop_background", return_value=False) as stop_background,
            patch("codex_browser.cli.find_rollout") as find_rollout,
        ):
            result = CliRunner(env={"CODEX_THREAD_ID": "current-thread"}).invoke(
                app, ["stop"], catch_exceptions=False
            )

        self.assertEqual(result.exit_code, 0, result.output)
        self.assertIn("No background reader is running", result.output)
        stop_background.assert_called_once_with()
        find_rollout.assert_not_called()
