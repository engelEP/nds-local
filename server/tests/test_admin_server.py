"""The admin server on a real socket."""

from __future__ import annotations

import http.client
import json
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path

from server.admin.app import create_app
from server.admin.context import AdminContext
from server.admin.server import AdminServer
from server.app import BindError, serve
from server.config import ServerConfig
from server.db.repository import PlayerStore
from server.games import load_games
from server.services.clock import ServerClock


class AdminServerTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        players = PlayerStore(Path(tmp.name) / "nds.sqlite")
        self.addCleanup(players.close)
        clock = ServerClock(players)
        context = AdminContext(
            players=players,
            games=load_games(clock.now),
            clock=clock,
            config=ServerConfig(),
            started_at=clock.real(),
            ports=list,
            ssl_running=lambda: False,
        )
        self.app = create_app(context, Path(tmp.name) / "web")

    def test_it_answers_and_stop_leaves_nothing_behind(self) -> None:
        before = set(threading.enumerate())
        server = AdminServer("127.0.0.1", 0, self.app)
        port = server.address[1]
        server.start()
        try:
            status, headers, body = _get(port, "/api/games/fe11/profiles")
            self.assertEqual(status, 200)
            self.assertNotIn("server", headers)
            self.assertEqual(json.loads(body)["items"][0]["userid"], "900000001")
            self.assertEqual(_get(port, "/api/games", host="evil.example")[0], 403)
            # An idle connection must not hold the stop up.
            idle = socket.create_connection(("127.0.0.1", port), timeout=2)
            self.addCleanup(idle.close)
        finally:
            server.stop()
            server.join(timeout=3)
        self.assertFalse(server.is_alive())
        self._assert_no_threads_beyond(before)
        _assert_free(port)

    def test_stop_right_after_start(self) -> None:
        server = AdminServer("127.0.0.1", 0, self.app)
        server.start()
        server.stop()
        server.join(timeout=3)
        self.assertFalse(server.is_alive())
        _assert_free(server.address[1])

    def test_stop_before_start_releases_the_port(self) -> None:
        server = AdminServer("127.0.0.1", 0, self.app)
        port = server.address[1]
        server.stop()
        _assert_free(port)
        server.start()
        server.join(timeout=3)
        self.assertFalse(server.is_alive())

    def test_a_taken_port_is_an_os_error(self) -> None:
        with socket.socket() as taken:
            taken.bind(("127.0.0.1", 0))
            taken.listen()
            with self.assertRaises(OSError):
                AdminServer("127.0.0.1", taken.getsockname()[1], self.app)

    def _assert_no_threads_beyond(self, before: set[threading.Thread]) -> None:
        deadline = time.monotonic() + 3
        while set(threading.enumerate()) - before and time.monotonic() < deadline:
            time.sleep(0.05)
        self.assertEqual(set(threading.enumerate()) - before, set())


class AdminBindFailureTests(unittest.TestCase):
    def test_a_taken_admin_port_releases_the_console_ports(self) -> None:
        kinds = {
            "http_port": socket.SOCK_STREAM,
            "dns_port": socket.SOCK_DGRAM,
            "presence_port": socket.SOCK_STREAM,
            "search_port": socket.SOCK_STREAM,
            "available_port": socket.SOCK_DGRAM,
            "gamestats_port": socket.SOCK_STREAM,
        }
        ports = {name: _free_port(kind) for name, kind in kinds.items()}
        with tempfile.TemporaryDirectory() as tmp, socket.socket() as taken:
            taken.bind(("127.0.0.1", 0))
            taken.listen()
            config = ServerConfig.model_validate(
                {
                    **ports,
                    "admin_port": taken.getsockname()[1],
                    "ssl_proxy": Path("missing/ds_ssl_proxy"),
                    "database": Path(tmp) / "nds.sqlite",
                }
            )
            with self.assertLogs("server.net.ssl_proxy", "WARNING"):
                with self.assertRaisesRegex(BindError, "admin port .* already in use"):
                    serve(config)
            for name, kind in kinds.items():
                with socket.socket(socket.AF_INET, kind) as again:
                    again.bind(("127.0.0.1", ports[name]))


def _get(port: int, path: str, host: str = "localhost") -> tuple[int, dict[str, str], bytes]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        connection.request("GET", path, headers={"Host": host, "Connection": "close"})
        response = connection.getresponse()
        headers = {name.lower(): value for name, value in response.getheaders()}
        return response.status, headers, response.read()
    finally:
        connection.close()


def _assert_free(port: int) -> None:
    with socket.socket() as probe:
        # The finished connections may linger; no listener may.
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(("127.0.0.1", port))


def _free_port(kind: socket.SocketKind) -> int:
    with socket.socket(socket.AF_INET, kind) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


if __name__ == "__main__":
    unittest.main()
