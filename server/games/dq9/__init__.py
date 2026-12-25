"""Dragon Quest IX catalog and the files it serves."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from server.games import Game
from server.games.dq9.catalog import SHOP_COUNT, DragonQuest9Catalog, ShopWeek, shop_week

FILES = Path(__file__).resolve().parent / "files"


def load_game(clock: Callable[[], float]) -> Game:
    """Dragon Quest IX only serves downloads, from this package's ``files`` directory."""
    return Game(
        id="dq9",
        title="Dragon Quest IX",
        code_prefixes=("YDQ",),
        catalog=DragonQuest9Catalog(FILES, clock),
    )


__all__ = ["SHOP_COUNT", "DragonQuest9Catalog", "ShopWeek", "load_game", "shop_week"]
