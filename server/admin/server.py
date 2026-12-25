"""Run the admin application on its own thread."""

from __future__ import annotations

import socket
import threading

import uvicorn
from starlette.types import ASGIApp


class AdminServer(threading.Thread):
    """The same ``address``, ``start``, ``stop``, and ``join`` as a console listener."""

    def __init__(self, host: str, port: int, app: ASGIApp) -> None:
        super().__init__(name="admin", daemon=True)
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._socket.bind((host, port))
            # Listening now keeps the port ours before the thread runs.
            self._socket.listen(128)
            bound_host, bound_port = self._socket.getsockname()
        except BaseException:
            self._socket.close()
            raise
        self._address: tuple[str, int] = (bound_host, bound_port)
        self._stopped = threading.Event()
        self._server = uvicorn.Server(
            uvicorn.Config(
                app,
                log_config=None,
                # Its start line carries the address.
                log_level="warning",
                access_log=False,
                lifespan="off",
                ws="none",
                proxy_headers=False,
                server_header=False,
                timeout_graceful_shutdown=1,
            )
        )

    @property
    def address(self) -> tuple[str, int]:
        return self._address

    def run(self) -> None:
        # Signal handlers are only installed on the main thread, so there are none.
        try:
            if not self._stopped.is_set():
                self._server.run(sockets=[self._socket])
        finally:
            self._socket.close()

    def stop(self) -> None:
        self._stopped.set()
        self._server.should_exit = True
        if self.ident is None:
            # Never started, so no run() will close it.
            self._socket.close()
