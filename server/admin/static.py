"""The built web page. Anything that is not a file gets ``index.html``."""

from __future__ import annotations

from pathlib import Path

from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import FileResponse, PlainTextResponse, Response
from starlette.types import Receive, Scope, Send

_NOT_BUILT = "The admin panel is not built. Run: cd web && npm ci && npm run build\n"
_HASHED = "public, max-age=31536000, immutable"
# Another site must not show the panel in a frame and borrow the clicks.
_NO_FRAMES = "frame-ancestors 'none'"


class WebPage:
    """Serves every address no route claims."""

    def __init__(self, web_dir: Path) -> None:
        self._root = web_dir

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            return
        response = self._response(Request(scope))
        response.headers["Content-Security-Policy"] = _NO_FRAMES
        await response(scope, receive, send)

    def _response(self, request: Request) -> Response:
        path: str = request.scope["path"]
        if path == "/api" or path.startswith("/api/"):
            raise HTTPException(404)
        if request.method not in ("GET", "HEAD"):
            raise HTTPException(405, headers={"Allow": "GET, HEAD"})
        root = self._root.resolve()
        found = _file_under(root, path.lstrip("/"))
        if found is not None and found != root / "index.html":
            hashed = found.is_relative_to(root / "assets")
            return FileResponse(found, headers={"Cache-Control": _HASHED if hashed else "no-cache"})
        index = root / "index.html"
        if not index.is_file():
            return PlainTextResponse(_NOT_BUILT, status_code=503)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


def _file_under(root: Path, name: str) -> Path | None:
    """The file called ``name``, when it really is inside ``root``."""
    try:
        path = (root / name).resolve()
        if path.is_relative_to(root) and path.is_file():
            return path
    except (OSError, ValueError):
        pass
    return None
