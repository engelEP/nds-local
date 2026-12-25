"""Fire Emblem: Shadow Dragon loan units on the shared stats port."""

from __future__ import annotations

from collections.abc import Callable

from server.games import Game, NickPolicy

GAMENAME = "fireemblemds"
KIND = "loan_unit"


def load_game(clock: Callable[[], float]) -> Game:
    """Loan units, a friend list, and the ``fe<id>`` nick."""
    return Game(
        id="fe11",
        title="Fire Emblem: Shadow Dragon",
        code_prefixes=("YFE",),
        friend_code_key="YFEE",
        gamename=GAMENAME,
        record_kind=KIND,
        friends=True,
        nick=NickPolicy(code_prefix="YFE", nick_prefix="fe"),
    )
