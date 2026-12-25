"""What the admin API works with."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

from server.config import ServerConfig
from server.db.repository import PlayerStore
from server.games import GameRegistry
from server.services.clock import ServerClock

PortName = Literal["dns", "http", "ssl", "presence", "search", "available", "gamestats", "admin"]


@dataclass(frozen=True)
class ListeningPort:
    name: PortName
    protocol: str
    port: int


@dataclass(frozen=True)
class AdminContext:
    players: PlayerStore
    games: GameRegistry
    clock: ServerClock
    config: ServerConfig
    started_at: float
    ports: Callable[[], list[ListeningPort]]
    """The listening ports, known once they are all bound."""
    ssl_running: Callable[[], bool]
