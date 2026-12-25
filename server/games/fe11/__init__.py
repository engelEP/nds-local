"""Fire Emblem: Shadow Dragon loan units on the shared stats port."""

from __future__ import annotations

from server.games import Game, NickPolicy

GAMENAME = "fireemblemds"
KIND = "loan_unit"


def load_game() -> Game:
    """Loan units, a friend list, and the ``fe<id>`` nick."""
    return Game(
        gamename=GAMENAME,
        record_kind=KIND,
        friends=True,
        nick=NickPolicy(code_prefix="YFE", nick_prefix="fe"),
    )
