"""The socket handling shared by the listeners, and their start-up cleanup."""

from __future__ import annotations

import socket
import tempfile
import time
import unittest
from pathlib import Path

from server.app import BindError, serve
from server.config import ServerConfig
from server.net.listeners import TcpListener, UdpListener


class _Fragile(TcpListener):
    label = "Fragile"
    idle_timeout = 2

    def converse(self, conn: socket.socket, peer: str) -> None:
        if conn.recv(16) == b"boom":
            raise RuntimeError("boom")
        conn.sendall(b"ok")


class _FragileUdp(UdpListener):
    label = "Fragile"
    max_packet = 16

    def answer(self, packet: bytes, peer: str) -> bytes | None:
        if packet == b"boom":
            raise RuntimeError("boom")
        return b"ok"


class TcpListenerTests(unittest.TestCase):
    def test_stop_wakes_accept_at_once(self) -> None:
        server = _Fragile("fragile", "127.0.0.1", 0)
        server.start()
        time.sleep(0.05)
        started = time.monotonic()
        server.stop()
        server.join(timeout=2)
        self.assertLess(time.monotonic() - started, 0.3)
        self.assertFalse(server.is_alive())

    def test_a_failing_conversation_leaves_the_listener_running(self) -> None:
        server = _Fragile("fragile", "127.0.0.1", 0)
        server.start()
        try:
            with self.assertLogs(__name__, "ERROR") as logs:
                with socket.create_connection(server.address, timeout=2) as sock:
                    sock.sendall(b"boom")
                    self.assertEqual(sock.recv(16), b"")
            self.assertIn("Fragile failed", logs.output[0])
            with socket.create_connection(server.address, timeout=2) as sock:
                sock.sendall(b"hi")
                self.assertEqual(sock.recv(16), b"ok")
        finally:
            server.stop()
            server.join(timeout=2)


class UdpListenerTests(unittest.TestCase):
    def test_a_failing_answer_leaves_the_listener_running(self) -> None:
        server = _FragileUdp("fragile", "127.0.0.1", 0)
        server.start()
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as client:
                client.settimeout(2)
                with self.assertLogs(__name__, "ERROR"):
                    client.sendto(b"boom", server.address)
                    client.sendto(b"hi", server.address)
                    self.assertEqual(client.recvfrom(16)[0], b"ok")
        finally:
            server.stop()
            server.join(timeout=2)


class BindFailureTests(unittest.TestCase):
    def test_a_later_port_in_use_releases_the_earlier_ones(self) -> None:
        earlier = {
            "http_port": socket.SOCK_STREAM,
            "dns_port": socket.SOCK_DGRAM,
            "presence_port": socket.SOCK_STREAM,
            "search_port": socket.SOCK_STREAM,
            "available_port": socket.SOCK_DGRAM,
        }
        ports = {name: _free_port(kind) for name, kind in earlier.items()}
        with tempfile.TemporaryDirectory() as tmp, socket.socket() as taken:
            taken.bind(("127.0.0.1", 0))
            taken.listen()
            config = ServerConfig(
                bind_host="127.0.0.1",
                gamestats_port=taken.getsockname()[1],
                database=f"sqlite:///{Path(tmp) / 'nds.sqlite'}",
                http_port=ports["http_port"],
                dns_port=ports["dns_port"],
                presence_port=ports["presence_port"],
                search_port=ports["search_port"],
                available_port=ports["available_port"],
                admin_port=0,
            )
            with self.assertRaisesRegex(BindError, "gamestats port .* already in use"):
                serve(config)
            for name, kind in earlier.items():
                with socket.socket(socket.AF_INET, kind) as again:
                    # A closed TCP listener that never accepted leaves no TIME_WAIT.
                    again.bind(("127.0.0.1", ports[name]))


def _free_port(kind: socket.SocketKind) -> int:
    with socket.socket(socket.AF_INET, kind) as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


if __name__ == "__main__":
    unittest.main()
