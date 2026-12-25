"""The thread and socket handling every TCP and UDP listener shares.

Log records go to the logger of the subclass's module.
"""

from __future__ import annotations

import logging
import socket
import threading
from contextlib import suppress


class MessageTooLarge(ValueError):
    """A console sent more than one message may hold."""


class Listener(threading.Thread):
    """A bound socket served on its own thread. ``stop()`` closes it."""

    def __init__(self, name: str, host: str, port: int, kind: socket.SocketKind) -> None:
        super().__init__(name=name, daemon=True)
        self._logger = logging.getLogger(type(self).__module__)
        self._socket = socket.socket(socket.AF_INET, kind)
        try:
            self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._socket.bind((host, port))
            self._socket.settimeout(0.5)
        except BaseException:
            self._socket.close()
            raise
        self._stopped = threading.Event()

    @property
    def address(self) -> tuple[str, int]:
        host, port = self._socket.getsockname()
        return host, port

    def stop(self) -> None:
        self._stopped.set()
        self._socket.close()


class TcpListener(Listener):
    """One thread per console."""

    label: str
    idle_timeout: float

    def __init__(self, name: str, host: str, port: int) -> None:
        super().__init__(name, host, port, socket.SOCK_STREAM)
        try:
            self._socket.listen(5)
        except BaseException:
            self._socket.close()
            raise

    def converse(self, conn: socket.socket, peer: str) -> None:
        """Talk to one console. Returning closes the connection."""
        raise NotImplementedError

    def stop(self) -> None:
        self._stopped.set()
        # Closing alone leaves accept() waiting out its timeout.
        with suppress(OSError):
            self._socket.shutdown(socket.SHUT_RDWR)
        super().stop()

    def run(self) -> None:
        while not self._stopped.is_set():
            try:
                conn, peer = self._socket.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            worker = threading.Thread(
                target=self._serve_client,
                args=(conn, peer[0]),
                name=f"{self.name}-client",
                daemon=True,
            )
            worker.start()

    def _serve_client(self, conn: socket.socket, peer: str) -> None:
        log = self._logger
        log.debug("%s connected from %s", self.label, peer)
        try:
            conn.settimeout(self.idle_timeout)
            self.converse(conn, peer)
        except TimeoutError:
            log.debug("%s closed %s: idle", self.label, peer)
        except MessageTooLarge:
            log.warning("%s closed: message too large", self.label)
            log.debug("%s closed %s: message too large", self.label, peer)
        except OSError as exc:
            log.debug("%s closed %s: %s", self.label, peer, exc.strerror or exc)
        except Exception:
            log.debug("%s failed for %s", self.label, peer)
            log.exception("%s failed", self.label)
        finally:
            conn.close()
            log.debug("%s disconnected %s", self.label, peer)


class UdpListener(Listener):
    """One reply at most for each packet."""

    label: str
    max_packet: int

    def __init__(self, name: str, host: str, port: int) -> None:
        super().__init__(name, host, port, socket.SOCK_DGRAM)

    def answer(self, packet: bytes, peer: str) -> bytes | None:
        """The reply to one packet, or None to stay silent."""
        raise NotImplementedError

    def run(self) -> None:
        while not self._stopped.is_set():
            try:
                packet, peer = self._socket.recvfrom(self.max_packet)
            except TimeoutError:
                continue
            except OSError:
                return
            try:
                reply = self.answer(packet, peer[0])
            except Exception:
                self._logger.debug("%s failed to answer %s", self.label, peer[0])
                self._logger.exception("%s failed to answer", self.label)
                continue
            if reply is None:
                continue
            try:
                self._socket.sendto(reply, peer)
            except OSError:
                return
