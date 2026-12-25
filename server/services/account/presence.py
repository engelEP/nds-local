"""GameSpy presence login on TCP 29900.

After NAS returns ``returncd`` 001, the console resolves
``gpcm.gs.nintendowifi.net`` and opens this port. Nothing else in the
session speaks until this handshake finishes. A refused connection is the
disconnect error on the console.
"""

from __future__ import annotations

import logging
import secrets
import socket
from dataclasses import dataclass, replace

from server.db.repository import PlayerStore, Profile
from server.net.listeners import TcpListener
from server.services.account.profiles import ProfileDirectory
from server.services.account.sessions import SessionStore
from server.services.gamespy import (
    gamespy_message,
    generate_proof,
    generate_response,
    login_ticket,
    new_sesskey,
    random_challenge,
    read_messages,
)

LOGGER = logging.getLogger(__name__)

# The cart keeps a new code gray until this exact reply arrives. It is the
# other player accepting the request, which a one-console test cannot send.
_AUTHORIZE = "I have authorized your request to add me to your list"

_HIDDEN = frozenset({"authtoken", "response", "challenge", "password", "proof"})

# updatepro keys, stored under the same names.
_UPDATE_FIELDS = ("firstname", "lastname", "nick", "uniquenick", "email")


@dataclass(frozen=True)
class _Card:
    """What a getprofile reply says about one profile.

    The defaults are the console's own card before login.
    """

    profileid: str | None = None
    """None until login. A login may still leave it empty."""
    userid: str = "1"
    uniquenick: str = ""
    nick: str | None = None
    """None repeats ``uniquenick``. A stored nick is sent even when empty."""
    email: str = ""
    firstname: str = ""
    lastname: str = ""
    pid: str = "11"


class PresenceServer(TcpListener):
    """The presence login port."""

    label = "Presence"
    idle_timeout = 180

    def __init__(
        self,
        host: str,
        port: int,
        sessions: SessionStore,
        players: PlayerStore,
        profiles: ProfileDirectory,
        friend_games: frozenset[str],
    ) -> None:
        super().__init__("presence", host, port)
        self._sessions = sessions
        self._players = players
        self._profiles = profiles
        self._friend_games = friend_games

    def converse(self, conn: socket.socket, peer: str) -> None:
        PresenceConnection(
            conn,
            peer,
            random_challenge(10),
            self._sessions,
            self._players,
            self._profiles,
            self._friend_games,
        ).run()


class PresenceConnection:
    """One console's conversation and what its login established."""

    def __init__(
        self,
        conn: socket.socket,
        peer: str,
        challenge: str,
        sessions: SessionStore,
        players: PlayerStore,
        profiles: ProfileDirectory,
        friend_games: frozenset[str],
    ) -> None:
        self._conn = conn
        self._peer = peer
        self._challenge = challenge
        self._sessions = sessions
        self._players = players
        self._profiles = profiles
        self._friend_games = friend_games
        # Only login and this session's updatepro fill it. The store does not.
        self._card = _Card()

    def run(self) -> None:
        self._conn.sendall(
            gamespy_message("lc", "1", [("challenge", self._challenge), ("id", "1")])
        )
        for message in read_messages(self._conn):
            if not self._handle(message):
                return

    @property
    def _owner(self) -> str:
        """The logged-in profile id, or empty."""
        return self._card.profileid or ""

    def _handle(self, message: dict[str, str]) -> bool:
        """Answer one message. False closes the connection."""
        command = message.get("__cmd__", "")
        match command:
            case "login":
                self._login(message)
            case "ka":
                self._conn.sendall(gamespy_message("ka", "", []))
            case "logout":
                LOGGER.info("Presence logout")
                LOGGER.debug("Presence logout %s", self._peer)
                return False
            case "updatepro":
                self._update_profile(message)
                LOGGER.debug("Presence updatepro from %s %s", self._peer, _fields(message))
            case "getprofile":
                LOGGER.debug(
                    "Presence getprofile from %s profile=%s",
                    self._peer,
                    message.get("profileid", self._owner),
                )
                self._send_profile(message)
            case "status":
                LOGGER.debug(
                    "Presence status %s stat=%s loc=%s",
                    self._peer,
                    message.get("statstring", ""),
                    message.get("locstring", ""),
                )
            case "addbuddy":
                self._add_buddy(message)
            case "delbuddy":
                self._remove_buddy(message)
            case _:
                LOGGER.info("Presence %s", command or "<missing>")
                LOGGER.debug(
                    "Presence %s from %s %s",
                    command or "<missing>",
                    self._peer,
                    _fields(message),
                )
        return True

    def _login(self, message: dict[str, str]) -> None:
        token = message.get("authtoken", "")
        record = self._sessions.recall(token)
        if record is None:
            LOGGER.warning("Presence login rejected: unknown token")
            LOGGER.debug("Presence login from %s rejected: unknown token", self._peer)
            self._conn.sendall(
                gamespy_message(
                    "error",
                    "",
                    [
                        ("err", "266"),
                        ("fatal", ""),
                        ("errmsg", "There was an error validating the pre-authentication."),
                        ("id", message.get("id", "1")),
                    ],
                )
            )
            return
        client_challenge = message.get("challenge", "")
        expected = generate_response(self._challenge, record.challenge, client_challenge, token)
        if message.get("response") != expected:
            LOGGER.warning("Presence login: response did not match")
            LOGGER.debug("Presence login from %s: response did not match", self._peer)
        proof = generate_proof(self._challenge, record.challenge, client_challenge, token)
        profile = self._profiles.resolve(
            record.userid,
            record.gamecd,
            message.get("profileid", ""),
            record.gsbrcd,
        )
        profileid = profile.profileid
        self._card = _Card(
            profileid=profileid,
            userid=record.userid,
            uniquenick=profile.uniquenick,
        )
        sesskey = new_sesskey()
        # A friend list is sent only for a game that declared one. SDK 3 reads
        # that list before it accepts the login reply. An older game reads \\lc\\2
        # first and stores userid in 31 bits, so the account number cannot go in
        # that field. Authorization stays after login: sending it first makes SDK 3
        # drop the session.
        sdk3 = message.get("sdkrevision") == "3"
        friends_enabled = message.get("gamename", "") in self._friend_games
        login = gamespy_message(
            "lc",
            "2",
            [
                ("sesskey", sesskey),
                ("proof", proof),
                ("userid", record.userid if sdk3 else profileid),
                ("profileid", profileid),
                ("uniquenick", profile.uniquenick),
                ("lt", login_ticket()),
                ("id", message.get("id", "1")),
            ],
        )
        friends: list[str] = []
        if friends_enabled and sdk3:
            friends = self._send_buddy_list()
            self._conn.sendall(login)
        elif friends_enabled:
            self._conn.sendall(login)
            friends = self._send_buddy_list()
        else:
            self._conn.sendall(login)
        if friends_enabled:
            self._announce_buddies(friends)
        LOGGER.info(
            "Presence login game=%s sdk=%s",
            message.get("gamename", record.gamecd or "?"),
            message.get("sdkrevision", "?"),
        )
        LOGGER.debug(
            "Presence login %s userid=%s profile=%s", self._peer, record.userid, profileid
        )

    def _send_buddy_list(self) -> list[str]:
        """The block and friend lists. Status arrives only after login is finished."""
        friends = self._players.list_buddies(self._owner)
        self._conn.sendall(gamespy_message("blk", "0", [("list", "")]))
        self._conn.sendall(
            gamespy_message("bdy", str(len(friends)), [("list", ",".join(friends))])
        )
        return friends

    def _announce_buddies(self, friends: list[str]) -> None:
        """Say each friend accepted the request and is online."""
        for friend in friends:
            self._conn.sendall(
                gamespy_message("bm", "1", [("f", friend), ("msg", _AUTHORIZE)])
            )
            self._conn.sendall(
                gamespy_message(
                    "bm",
                    "100",
                    [("f", friend), ("msg", "|s|1|ss|Online|ls||ip|0|p|0|qm|0")],
                )
            )

    def _add_buddy(self, message: dict[str, str]) -> None:
        owner = self._owner
        friend = _buddy_id(message)
        if (
            not owner.isdecimal()
            or not friend.isdecimal()
            or friend == owner
            # The panel can delete the profile while its console stays connected.
            or self._players.profile_by_id(owner) is None
        ):
            LOGGER.debug("Presence addbuddy ignored owner=%s friend=%s", owner, friend or "?")
            return
        accepted = self._players.add_buddy(owner, friend)
        if accepted:
            LOGGER.debug("Presence addbuddy %s -> %s", owner, friend)
        else:
            LOGGER.debug("Presence addbuddy refused owner=%s friend=%s", owner, friend)
        friends = self._send_buddy_list()
        if accepted:
            self._announce_buddies(friends)

    def _remove_buddy(self, message: dict[str, str]) -> None:
        owner = self._owner
        friend = _buddy_id(message)
        if not owner.isdecimal() or not friend.isdecimal():
            return
        self._players.remove_buddy(owner, friend)
        LOGGER.debug("Presence delbuddy %s -> %s", owner, friend)

    def _update_profile(self, message: dict[str, str]) -> None:
        fields = {key: message[key] for key in _UPDATE_FIELDS if message.get(key)}
        self._card = replace(self._card, **fields)
        partner = message.get("partnerid", "")
        if partner:
            self._card = replace(self._card, pid=partner)
            fields["partnerid"] = partner
        if self._owner:
            self._players.update_profile(self._owner, fields)

    def _send_profile(self, message: dict[str, str]) -> None:
        card = self._card_for(message.get("profileid", ""))
        email = card.email
        if not email and card.uniquenick:
            email = f"{card.uniquenick}@nds"
        own_id = "1" if card.profileid is None else card.profileid
        fields = [
            ("profileid", message.get("profileid", own_id)),
            ("nick", card.uniquenick if card.nick is None else card.nick),
            ("userid", card.userid),
            ("email", email),
            ("sig", secrets.token_hex(16)),
            ("uniquenick", card.uniquenick),
            ("pid", card.pid),
        ]
        if card.firstname:
            fields.append(("firstname", card.firstname))
        if card.lastname:
            fields.append(("lastname", card.lastname))
        fields.extend(
            [
                ("lon", "0.000000"),
                ("lat", "0.000000"),
                ("loc", ""),
                ("id", message.get("id", "1")),
            ]
        )
        self._conn.sendall(gamespy_message("pi", "", fields))

    def _card_for(self, requested: str) -> _Card:
        """This console's card, or the stored one of the profile it asks about."""
        if requested == "" or requested == self._owner:
            return self._card
        stored = self._players.profile_by_id(requested)
        if stored is None:
            return _Card(profileid=requested, userid="")
        return _stored_card(stored)


def _stored_card(stored: Profile) -> _Card:
    return _Card(
        profileid=stored.profileid,
        userid=stored.userid,
        uniquenick=stored.uniquenick,
        nick=stored.nick,
        email=stored.email,
        firstname=stored.firstname,
        lastname=stored.lastname,
        pid=stored.partnerid or "11",
    )


def _buddy_id(message: dict[str, str]) -> str:
    for key in ("newprofileid", "delprofileid", "profileid", "buddy"):
        value = message.get(key, "")
        if value.isdecimal():
            return value
    return ""


def _fields(message: dict[str, str]) -> str:
    shown = (
        f"{key}={value}"
        for key, value in message.items()
        if not key.startswith("_") and key not in _HIDDEN
    )
    return " ".join(shown)
