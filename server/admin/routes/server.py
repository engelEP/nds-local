"""``/server`` and the server clock."""

from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime

from fastapi import APIRouter

from server.admin import schemas
from server.admin.context import AdminContext
from server.services.clock import ServerClock


def router(context: AdminContext) -> APIRouter:
    routes = APIRouter(prefix="/server")
    clock = context.clock

    @routes.get("")
    def status() -> schemas.Server:
        ssl_running = context.ssl_running()
        return schemas.Server(
            started_at=_time(context.started_at),
            answer_ip=context.config.answer_ip,
            bind_host=context.config.bind_host,
            ssl_running=ssl_running,
            ports=[
                # The proxy is another process and can stop on its own.
                schemas.Port.model_validate(
                    {**asdict(port), "open": ssl_running if port.name == "ssl" else True}
                )
                for port in context.ports()
            ],
            counts=schemas.Counts.model_validate(context.players.counts()),
            clock=_clock(clock),
        )

    @routes.get("/clock")
    def read_clock() -> schemas.Clock:
        return _clock(clock)

    @routes.put("/clock")
    def set_clock(body: schemas.ClockSet) -> schemas.Clock:
        clock.set_time(body.server_time.timestamp())
        return _clock(clock)

    @routes.delete("/clock")
    def reset_clock() -> schemas.Clock:
        clock.reset()
        return _clock(clock)

    return routes


def _time(timestamp: float) -> datetime:
    return datetime.fromtimestamp(timestamp, UTC)


def _clock(clock: ServerClock) -> schemas.Clock:
    return schemas.Clock(
        server_time=_time(clock.now()),
        real_time=_time(clock.real()),
        offset_seconds=clock.offset,
    )
