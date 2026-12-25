"""Dragon Quest IX catalog and the files it serves."""

from __future__ import annotations

from pathlib import Path

from server.games import Game
from server.games.dq9.catalog import DragonQuest9Catalog, shop_week

FILES = Path(__file__).resolve().parent / "files"


def load_game() -> Game:
    """Dragon Quest IX only serves downloads, from this package's ``files`` directory."""
    return Game(catalog=DragonQuest9Catalog(FILES))


__all__ = ["DragonQuest9Catalog", "load_game", "shop_week"]
