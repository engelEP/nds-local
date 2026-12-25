"""The panel has no login, so it only answers pages that came from this computer.

The ``Host`` check stops a web page whose own name was pointed at 127.0.0.1
(DNS rebinding). The ``Origin`` and content type checks stop another site from
sending a write through the browser. No CORS header is ever sent.
"""

from __future__ import annotations

import re

from starlette.datastructures import Headers
from starlette.types import ASGIApp, Receive, Scope, Send

from server.admin.errors import ErrorCode, error_response

_LOCAL = r"(?:localhost|127\.0\.0\.1|\[::1\])(?::[0-9]{1,5})?"
_HOST = re.compile(_LOCAL, re.IGNORECASE)
_ORIGIN = re.compile(rf"https?://{_LOCAL}", re.IGNORECASE)
_READS = frozenset({"GET", "HEAD", "OPTIONS"})


class LocalOnly:
    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self._app(scope, receive, send)
            return
        if scope["type"] != "http":
            return
        headers = Headers(scope=scope)
        hosts = headers.getlist("host")
        write = scope["method"] not in _READS
        origins = headers.getlist("origin") if write else []
        media = headers.get("content-type", "").partition(";")[0].strip().lower()
        if len(hosts) != 1 or not _HOST.fullmatch(hosts[0]):
            refusal = error_response(403, ErrorCode.FORBIDDEN_HOST, "Open the panel as localhost.")
        elif not all(_ORIGIN.fullmatch(origin) for origin in origins):
            refusal = error_response(
                403, ErrorCode.FORBIDDEN_HOST, "That page may not change anything."
            )
        elif write and media != "application/json":
            refusal = error_response(
                415, ErrorCode.INVALID, "Writes must be sent as application/json."
            )
        else:
            await self._app(scope, receive, send)
            return
        await refusal(scope, receive, send)
