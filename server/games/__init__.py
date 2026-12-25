"""One package per game.

A package is included when it defines ``load_game()``. DNS, HTTP, and the stats
port never import a game by name. Adding a game is a new folder here, with its
files beside its catalog.
"""

from __future__ import annotations

from server.games.registry import Game, GameRegistry, NickPolicy, load_games

__all__ = ["Game", "GameRegistry", "NickPolicy", "load_games"]
