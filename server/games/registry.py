"""The games this server knows, and the rules each one adds.

Every game package publishes ``load_game(clock) -> Game``. ``load_games()`` scans the
packages once and hands the result to the services as a ``GameRegistry``.
"""

from __future__ import annotations

import importlib
import logging
import time
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from server.services.downloads import GameCatalog

LOGGER = logging.getLogger(__name__)

OTHER_GAME_ID = "other"
"""Stands for every game code that no loaded game claims. No package may use it."""


@dataclass(frozen=True)
class NickPolicy:
    """The nick one game gives its own profiles."""

    code_prefix: str
    nick_prefix: str

    def assign(self, gamecd: str, profileid: int) -> str:
        """The nick for this profile. Empty when the game code is not this game's."""
        return self.spelling(profileid) if gamecd.startswith(self.code_prefix) else ""

    def spelling(self, profileid: int) -> str:
        return f"{self.nick_prefix}{profileid}"

    def recognises(self, nick: str) -> bool:
        """True for a generated nick of any profile id."""
        if not nick.startswith(self.nick_prefix):
            return False
        digits = nick[len(self.nick_prefix) :]
        return digits.isascii() and digits.isdigit()


@dataclass(frozen=True)
class Game:
    """What one package adds. ``gamename`` is the GameSpy name."""

    gamename: str = ""
    catalog: GameCatalog | None = None
    record_kind: str = ""
    friends: bool = False
    nick: NickPolicy | None = None
    id: str = ""
    title: str = ""
    code_prefixes: tuple[str, ...] = ()
    """The game codes that are this game, without the region letter."""
    friend_code_key: str = ""
    """What friend codes are checked with. Empty when the game has none."""


class GameRegistry:
    """The loaded games, indexed for the services that ask about them."""

    def __init__(self, games: Iterable[Game]) -> None:
        loaded = tuple(games)
        self.games = loaded
        self.catalogs: list[GameCatalog] = [
            game.catalog for game in loaded if game.catalog is not None
        ]
        self.record_kinds: dict[str, str] = {
            game.gamename: game.record_kind
            for game in loaded
            if game.gamename and game.record_kind
        }
        self.friend_games: frozenset[str] = frozenset(
            game.gamename for game in loaded if game.friends and game.gamename
        )
        self._nicks = tuple(game.nick for game in loaded if game.nick is not None)

    def for_code(self, gamecd: str) -> Game | None:
        """The game a game code belongs to."""
        for game in self.games:
            if gamecd.startswith(game.code_prefixes):
                return game
        return None

    def code_selection(
        self, game: Game | None
    ) -> tuple[tuple[str, ...] | None, tuple[str, ...]]:
        """``(prefixes, excluded)`` that pick the codes ``for_code`` gives to ``game``.

        A code must start with one of ``prefixes``, or may be any when that is None,
        and with none of ``excluded``. None as the game picks the unclaimed codes.
        """
        earlier = self.games if game is None else self.games[: self.games.index(game)]
        excluded = tuple(prefix for other in earlier for prefix in other.code_prefixes)
        return None if game is None else game.code_prefixes, excluded

    def assigned_nick(self, gamecd: str, profileid: int) -> str:
        """The nick a game gives this profile. Empty when the game assigns none."""
        for policy in self._nicks:
            nick = policy.assign(gamecd, profileid)
            if nick:
                return nick
        return ""

    def is_generated_nick(self, gamecd: str, profileid: int, current: str) -> bool:
        """True when this nick may be replaced by the one the game assigns.

        A blank nick and a generated nick for this profile id are replaced. A game
        that assigns no nick also replaces one generated for another profile id.
        A nick the player set is kept.
        """
        owned = self.assigned_nick(gamecd, profileid)
        if current in ("", owned):
            return True
        if any(current == policy.spelling(profileid) for policy in self._nicks):
            return True
        return owned == "" and any(policy.recognises(current) for policy in self._nicks)


def load_games(clock: Callable[[], float] = time.time) -> GameRegistry:
    """Scan the game packages once and load each one that publishes a game."""
    games: list[Game] = []
    for module, path in game_packages():
        load = getattr(module, "load_game", None)
        if not callable(load):
            continue
        game = load(clock)
        if game.id == OTHER_GAME_ID:
            raise ValueError(f"game package {path.name} uses the reserved id {OTHER_GAME_ID!r}")
        if game.catalog is not None:
            game.catalog.log_inventory()
        games.append(game)
        LOGGER.info("Loaded game package %s", path.name)
        if game.gamename and game.record_kind:
            LOGGER.info("Loaded stats %s for %s", game.record_kind, path.name)
        if game.gamename and game.friends:
            LOGGER.info("Loaded friends for %s", path.name)
    return GameRegistry(games)


def game_packages() -> Iterator[tuple[ModuleType, Path]]:
    """Import every game folder beside this module, in name order."""
    here = Path(__file__).resolve().parent
    for path in sorted(here.iterdir()):
        if not _is_game_package(path):
            continue
        yield importlib.import_module(f"{__package__}.{path.name}"), path


def _is_game_package(path: Path) -> bool:
    return path.is_dir() and not path.name.startswith("_") and (path / "__init__.py").is_file()
