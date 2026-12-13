"""Log level comes from the environment, and debug stays off without one."""

from __future__ import annotations

import logging
import os
import tempfile
import unittest
from pathlib import Path

from pydantic import ValidationError

from server.config import load_log_settings, project_env_file


class LogSettingsTests(unittest.TestCase):
    def setUp(self) -> None:
        self._previous = os.environ.pop("LOG_LEVEL", None)

    def tearDown(self) -> None:
        if self._previous is None:
            os.environ.pop("LOG_LEVEL", None)
        else:
            os.environ["LOG_LEVEL"] = self._previous

    def test_missing_file_leaves_debug_off(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            settings = load_log_settings(Path(tmp) / "missing.env")
        self.assertEqual(settings.log_level, "INFO")
        self.assertEqual(settings.level, logging.INFO)

    def test_settings_follow_the_project_file_not_the_working_directory(self) -> None:
        self.assertEqual(project_env_file(), Path(__file__).resolve().parents[2] / ".env")
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / ".env").write_text("LOG_LEVEL=DEBUG\n", encoding="utf-8")
            previous = Path.cwd()
            os.chdir(tmp)
            try:
                settings = load_log_settings()
                expected = load_log_settings(project_env_file())
            finally:
                os.chdir(previous)
        self.assertEqual(settings.log_level, expected.log_level)

    def test_env_file_can_turn_debug_on(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            path.write_text("LOG_LEVEL=debug\n", encoding="utf-8")
            settings = load_log_settings(path)
        self.assertEqual(settings.log_level, "DEBUG")
        self.assertEqual(settings.level, logging.DEBUG)

    def test_blank_value_leaves_debug_off(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            path.write_text("LOG_LEVEL=\n", encoding="utf-8")
            settings = load_log_settings(path)
        self.assertEqual(settings.log_level, "INFO")

    def test_environment_overrides_the_file(self) -> None:
        os.environ["LOG_LEVEL"] = "WARNING"
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / ".env"
            path.write_text("LOG_LEVEL=DEBUG\n", encoding="utf-8")
            settings = load_log_settings(path)
        self.assertEqual(settings.log_level, "WARNING")

    def test_unknown_level_is_rejected(self) -> None:
        os.environ["LOG_LEVEL"] = "verbose"
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValidationError):
                load_log_settings(Path(tmp) / "missing.env")
