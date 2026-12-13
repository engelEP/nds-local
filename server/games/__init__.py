"""One package per game.

A package is included when it defines ``load_catalog()``, ``load_stats()``,
or ``load_presence()``. DNS, HTTP, and the stats port never import a game by
name. Adding a game is a new folder here, with its files beside its catalog.
"""

from __future__ import annotations

import importlib
import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from server.services.downloads import GameCatalog

LOGGER = logging.getLogger(__name__)


@dataclass(frozen=True)
class StatsGame:
    """Which record kind a GameSpy ``gamename`` stores."""

    gamename: str
    kind: str


@dataclass(frozen=True)
class PresenceGame:
    """Whether a GameSpy ``gamename`` receives a friend list at login."""

    gamename: str
    friends: bool = False


def load_catalogs() -> list[GameCatalog]:
    """Load every game package that publishes a catalog."""
    catalogs: list[GameCatalog] = []
    for module, path in _packages():
        load = getattr(module, "load_catalog", None)
        if not callable(load):
            continue
        catalog = load()
        log_inventory = getattr(catalog, "log_inventory", None)
        if callable(log_inventory):
            log_inventory()
        catalogs.append(catalog)
        LOGGER.info("Loaded game package %s", path.name)
    return catalogs


def load_stats_games() -> dict[str, str]:
    """Map each registered ``gamename`` to the record kind it stores."""
    kinds: dict[str, str] = {}
    for module, path in _packages():
        load = getattr(module, "load_stats", None)
        if not callable(load):
            continue
        game = load()
        kinds[game.gamename] = game.kind
        LOGGER.info("Loaded stats %s for %s", game.kind, path.name)
    return kinds


def load_friend_games() -> frozenset[str]:
    """The ``gamename`` values whose login receives a friend list."""
    names: set[str] = set()
    for module, path in _packages():
        load = getattr(module, "load_presence", None)
        if not callable(load):
            continue
        game = load()
        if not game.friends or not game.gamename:
            continue
        names.add(game.gamename)
        LOGGER.info("Loaded friends for %s", path.name)
    return frozenset(names)


def profile_nick(gamecd: str, profileid: str) -> str:
    """The nick a game package assigns to its own profile. Empty for any other game."""
    for module, _path in _packages():
        assign = getattr(module, "profile_nick", None)
        if not callable(assign):
            continue
        nick = assign(gamecd, profileid)
        if nick:
            return str(nick)
    return ""


def generated_nick(gamecd: str, profileid: str, current: str) -> bool:
    """True when this nick may be replaced by the one the game assigns.

    A blank nick and this game's own generated nick are replaced, including
    when the profile id changes. A nick claimed by another game is replaced
    too. A nick the player set is kept.
    """
    if current == "":
        return True
    owned = profile_nick(gamecd, profileid)
    if current == owned:
        return True
    for module, _path in _packages():
        claim = getattr(module, "claims_nick", None)
        if not callable(claim) or current == owned:
            continue
        if claim(profileid, current) or (owned == "" and _claims_embedded_id(claim, current)):
            return True
    return False


def _claims_embedded_id(claim: Callable[[str, str], object], current: str) -> bool:
    """True when the nick is another profile's generated nick for this package."""
    end = len(current)
    while end > 0 and current[end - 1].isdigit():
        end -= 1
    if end in (0, len(current)):
        return False
    return bool(claim(current[end:], current))


def _packages() -> Iterator[tuple[ModuleType, Path]]:
    here = Path(__file__).resolve().parent
    for path in sorted(here.iterdir()):
        if not _is_game_package(path):
            continue
        yield importlib.import_module(f"{__name__}.{path.name}"), path


def _is_game_package(path: Path) -> bool:
    return path.is_dir() and not path.name.startswith("_") and (path / "__init__.py").is_file()
