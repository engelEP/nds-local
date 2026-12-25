"""One error shape for everything: ``{"error": {"code": ..., "message": ...}}``."""

from __future__ import annotations

import logging
from enum import StrEnum

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from server.services.account.admin import (
    AdminError,
    BadFriend,
    NotFound,
    OtherGame,
    SampleProfile,
)

LOGGER = logging.getLogger(__name__)


class ErrorCode(StrEnum):
    """What the ``code`` of an error may say."""

    NOT_FOUND = "not_found"
    INVALID = "invalid"
    SAMPLE_PROFILE = "sample_profile"
    OTHER_GAME = "other_game"
    FORBIDDEN_HOST = "forbidden_host"
    INTERNAL = "internal"


_ADMIN_ERRORS: dict[type[AdminError], tuple[int, ErrorCode]] = {
    NotFound: (404, ErrorCode.NOT_FOUND),
    BadFriend: (422, ErrorCode.INVALID),
    SampleProfile: (409, ErrorCode.SAMPLE_PROFILE),
    OtherGame: (409, ErrorCode.OTHER_GAME),
}

_UNREADABLE = "The body is not valid JSON."


def error_response(
    status: int, code: ErrorCode, message: str, headers: dict[str, str] | None = None
) -> JSONResponse:
    return JSONResponse(
        {"error": {"code": code, "message": message}}, status_code=status, headers=headers
    )


def install(app: FastAPI) -> None:
    """Give every failure of ``app`` the one shape."""

    @app.exception_handler(AdminError)
    def refused(_request: Request, exc: AdminError) -> JSONResponse:
        status, code = _ADMIN_ERRORS[type(exc)]
        return error_response(status, code, str(exc))

    @app.exception_handler(HTTPException)
    def http_error(_request: Request, exc: HTTPException) -> JSONResponse:
        headers = dict(exc.headers) if exc.headers else None
        status, code = exc.status_code, ErrorCode.INVALID
        if status == 404:
            code, message = ErrorCode.NOT_FOUND, "Nothing is at this address."
        elif status == 405:
            message = "That method is not allowed here."
        elif status == 400:
            # FastAPI's answer to a body it cannot decode at all.
            status, message = 422, _UNREADABLE
        else:
            message = "The request was not accepted."
        return error_response(status, code, message, headers)

    @app.exception_handler(RequestValidationError)
    def invalid(_request: Request, exc: RequestValidationError) -> JSONResponse:
        return error_response(422, ErrorCode.INVALID, _explain(exc))

    app.add_middleware(UnexpectedErrors)


def _explain(exc: RequestValidationError) -> str:
    error = exc.errors()[0]
    if error["type"] == "json_invalid":
        return _UNREADABLE
    field = ".".join(str(part) for part in error["loc"][1:])
    reason = error["msg"].removeprefix("Value error, ")
    return f"{field or 'body'}: {reason}"


class UnexpectedErrors:
    """Answer 500 without details. The details can hold ids, so they are debug only."""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        started = False

        async def tracked(message: Message) -> None:
            nonlocal started
            started = started or message["type"] == "http.response.start"
            await send(message)

        try:
            await self._app(scope, receive, tracked)
        except Exception as exc:
            LOGGER.error("Admin request failed: %s", type(exc).__name__)
            LOGGER.debug("Admin request failed", exc_info=True)
            if not started:
                response = error_response(
                    500, ErrorCode.INTERNAL, "The server could not do that."
                )
                await response(scope, receive, send)
