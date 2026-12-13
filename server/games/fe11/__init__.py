"""Fire Emblem: Shadow Dragon loan units on the shared stats port."""

from __future__ import annotations

from server.games import PresenceGame, StatsGame

GAMENAME = "fireemblemds"
KIND = "loan_unit"


def load_stats() -> StatsGame:
    """The record kind for a Shadow Dragon loan unit."""
    return StatsGame(GAMENAME, KIND)


def load_presence() -> PresenceGame:
    """Shadow Dragon logins receive the friend list."""
    return PresenceGame(GAMENAME, friends=True)


def profile_nick(gamecd: str, profileid: str) -> str:
    """The nick stored on a Shadow Dragon profile."""
    if not gamecd.startswith("YFE") or not profileid.isdigit():
        return ""
    return f"fe{profileid}"


def claims_nick(profileid: str, nick: str) -> bool:
    """True when this spelling is the Shadow Dragon nick for that profile id."""
    return profileid.isdigit() and nick == f"fe{profileid}"


__all__ = ["GAMENAME", "KIND", "claims_nick", "load_presence", "load_stats", "profile_nick"]
