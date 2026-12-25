"""GameSpy profile search on TCP 29901.

After presence login the console resolves ``gpsp.gs.nintendowifi.net`` and
asks for the nick of each friend. A refused connection ends the whole
session, including the shop.
"""

from __future__ import annotations

import logging
import socket

from server.db.repository import PlayerStore
from server.net.listeners import TcpListener
from server.services.gamespy import gamespy_message, read_messages

LOGGER = logging.getLogger(__name__)


class SearchServer(TcpListener):
    """The profile search port."""

    label = "Search"
    idle_timeout = 30

    def __init__(self, host: str, port: int, players: PlayerStore) -> None:
        super().__init__("search", host, port)
        self._players = players

    def converse(self, conn: socket.socket, peer: str) -> None:
        for message in read_messages(conn):
            if not _handle(conn, peer, self._players, message):
                return


def others_reply(players: PlayerStore, requested: str) -> bytes:
    """One nick for each profile id, in numeric order."""
    fields: list[tuple[str, str]] = []
    for profile_id in _profile_ids(requested):
        fields.append(("o", profile_id))
        fields.append(("uniquenick", _nick(players, profile_id)))
    fields.append(("oldone", ""))
    return gamespy_message("otherslist", "", fields)


def _handle(
    conn: socket.socket,
    peer: str,
    players: PlayerStore,
    message: dict[str, str],
) -> bool:
    command = message.get("__cmd__", "")
    if command == "otherslist":
        requested = message.get("opids", "")
        LOGGER.info("Search otherslist")
        LOGGER.debug("Search otherslist from %s opids=%s", peer, requested or "?")
        conn.sendall(others_reply(players, requested))
        return False
    LOGGER.info("Search %s", command or "<missing>")
    LOGGER.debug("Search %s from %s", command or "<missing>", peer)
    return True


def _profile_ids(raw: str) -> list[str]:
    found: list[str] = []
    for piece in raw.split("|"):
        if piece.isdecimal() and int(piece) > 0:
            found.append(str(int(piece)))
    return sorted(set(found), key=int)


def _nick(players: PlayerStore, profile_id: str) -> str:
    profile = players.profile_by_id(profile_id)
    if profile is None:
        return ""
    return profile.uniquenick
