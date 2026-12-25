"""Command line flags and the log level."""

from __future__ import annotations

import io
import logging
import os
import tempfile
import unittest
from contextlib import redirect_stderr
from pathlib import Path

from pydantic import ValidationError

from server.config import (
    ServerConfig,
    load_log_settings,
    parse_args,
    project_env_file,
)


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


PORT_FLAGS = (
    "--dns-port",
    "--http-port",
    "--ssl-port",
    "--presence-port",
    "--search-port",
    "--available-port",
    "--gamestats-port",
    "--admin-port",
)


class ParseArgsTests(unittest.TestCase):
    def _rejected(self, argv: list[str]) -> str:
        stderr = io.StringIO()
        with redirect_stderr(stderr), self.assertRaises(SystemExit) as caught:
            parse_args(argv)
        self.assertEqual(caught.exception.code, 2)
        self.assertNotIn("Traceback", stderr.getvalue())
        return stderr.getvalue()

    def test_no_flags_gives_the_model_defaults(self) -> None:
        self.assertEqual(parse_args([]), ServerConfig())

    def test_every_port_flag_reaches_its_field(self) -> None:
        for number, flag in enumerate(PORT_FLAGS, start=1000):
            with self.subTest(flag=flag):
                field = flag.removeprefix("--").replace("-", "_")
                config = parse_args([flag, str(number)])
                self.assertEqual(config, ServerConfig.model_validate({field: number}))

    def test_other_flags_reach_their_fields(self) -> None:
        config = parse_args(
            ["--bind", "0.0.0.0", "--answer-ip", "192.0.2.1", "--cert", "a.crt"]
            + ["--key", "a.key", "--ssl-proxy", "proxy", "--down", "--database", "x.sqlite"]
            + ["--admin-bind", "0.0.0.0"]
        )
        self.assertEqual(
            config,
            ServerConfig(
                bind_host="0.0.0.0",
                answer_ip="192.0.2.1",
                cert_file=Path("a.crt"),
                key_file=Path("a.key"),
                ssl_proxy=Path("proxy"),
                down=True,
                database="x.sqlite",
                admin_host="0.0.0.0",
            ),
        )

    def test_port_outside_the_range_is_rejected(self) -> None:
        for flag in PORT_FLAGS:
            for value in ("-1", "65536"):
                with self.subTest(flag=flag, value=value):
                    message = self._rejected([flag, value])
                    self.assertIn(f"argument {flag}: invalid value {value}", message)
                    self.assertIn("than or equal to", message)

    def test_port_must_be_an_integer(self) -> None:
        for value in ("dns", "80.0"):
            with self.subTest(value=value):
                message = self._rejected(["--dns-port", value])
                self.assertIn("argument --dns-port: invalid int value", message)

    def test_address_must_be_ipv4(self) -> None:
        for flag in ("--bind", "--answer-ip", "--admin-bind"):
            with self.subTest(flag=flag):
                message = self._rejected([flag, "localhost"])
                self.assertIn(f"argument {flag}:", message)
                self.assertIn("localhost is not an IPv4 address", message)
