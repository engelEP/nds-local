"""Which profile id and nick one login gets."""

from __future__ import annotations

from server.db.repository import PlayerStore, Profile
from server.games import GameRegistry

_NICK_ALPHABET = "0123456789abcdefghijklmnopqrstuv"
_ASSIGNED_LIMIT = 32


def console_nick(userid: str, gsbrcd: str) -> str:
    """The nick a Nitro-era game builds from its account id and ``gsbrcd``.

    The first nine characters are the account id in base 32, padded with
    zeros. The ``gsbrcd`` the console sent follows them. A game that assigns
    its own nick does not use this value.
    """
    if not userid.isdecimal() or not gsbrcd:
        return ""
    number = int(userid)
    encoded = ""
    while number:
        encoded += _NICK_ALPHABET[number & 0x1F]
        number >>= 5
    prefix = encoded[::-1].rjust(9, "0")
    tail = "".join(char for char in gsbrcd if char != "\\" and 32 <= ord(char) < 127)
    if not tail:
        return ""
    return (prefix + tail)[:64]


class ProfileDirectory:
    """Profiles as the games want them named."""

    def __init__(self, players: PlayerStore, games: GameRegistry) -> None:
        self._players = players
        self._games = games

    def resolve(
        self,
        userid: str,
        gamecd: str,
        requested: str,
        gsbrcd: str = "",
    ) -> Profile:
        """The stored profile for this login.

        A game with its own nick keeps that nick. A game without one takes the
        nick built from ``gsbrcd``. A nick left over from another game is
        replaced. A nick the player set is kept.
        """
        games = self._games

        def nick_for(previous: int | None, chosen: int, current: str) -> str:
            assigned = games.assigned_nick(gamecd, chosen)[:_ASSIGNED_LIMIT]
            kept = current
            if previous is None or games.is_generated_nick(gamecd, previous, current):
                kept = assigned
            if assigned:
                return kept
            built = console_nick(userid, gsbrcd)
            if built and (
                kept == ""
                or kept.startswith(built[:9])
                or games.is_generated_nick(gamecd, chosen, kept)
            ):
                return built
            return kept

        return self._players.claim_profile(userid, gamecd, requested, nick_for)
