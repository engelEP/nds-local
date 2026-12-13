"""GameSpy presence login on TCP 29900.

After NAS returns ``returncd`` 001, the console resolves
``gpcm.gs.nintendowifi.net`` and opens this port. Nothing else in the
session speaks until this handshake finishes. A refused connection is the
disconnect error on the console.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import secrets
import socket
import threading

from server.db.repository import PlayerStore, Profile
from server.games import generated_nick, profile_nick
from server.services.account.sessions import SessionStore, console_nick

LOGGER = logging.getLogger(__name__)

_CHALLENGE_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_MAX_BUFFER = 64 * 1024
_PROFILE_MAX = 0x7FFFFFFF


def login_ticket() -> str:
    """The ``lt`` field of a login reply.

    Sixteen random bytes, written as GameSpy base64. ``=+/`` become ``_[]``.
    """
    return gamespy_base64(secrets.token_bytes(16))


def gamespy_base64(raw: bytes) -> str:
    """Base64 as GameSpy writes it. ``=+/`` become ``_[]``."""
    encoded = base64.b64encode(raw).decode("ascii")
    return encoded.replace("+", "[").replace("/", "]").replace("=", "_")


def generate_response(
    server_challenge: str,
    nas_challenge: str,
    client_challenge: str,
    authtoken: str,
) -> str:
    """The ``response`` field the console sends with its login."""
    return _digest(server_challenge, nas_challenge, client_challenge, authtoken, proof=False)


def generate_proof(
    server_challenge: str,
    nas_challenge: str,
    client_challenge: str,
    authtoken: str,
) -> str:
    """The ``proof`` the console checks in the login reply.

    Same material as the response, with the two challenges swapped.
    """
    return _digest(server_challenge, nas_challenge, client_challenge, authtoken, proof=True)


def _digest(
    server_challenge: str,
    nas_challenge: str,
    client_challenge: str,
    authtoken: str,
    *,
    proof: bool,
) -> str:
    nas_hash = hashlib.md5(nas_challenge.encode("ascii")).hexdigest()
    if proof:
        left, right = server_challenge, client_challenge
    else:
        left, right = client_challenge, server_challenge
    material = f"{nas_hash}{' ' * 0x30}{authtoken}{left}{right}{nas_hash}"
    return hashlib.md5(material.encode("ascii")).hexdigest()


def parse_messages(data: str) -> tuple[list[dict[str, str]], str]:
    """Split complete ``\\final\\`` messages. The tail is an unfinished one."""
    messages: list[dict[str, str]] = []
    while True:
        end = data.find("\\final\\")
        if end < 0:
            return messages, data
        chunk = data[:end]
        data = data[end + len("\\final\\") :]
        if not chunk.startswith("\\"):
            continue
        parts = chunk.split("\\")[1:]
        if len(parts) < 2:
            continue
        fields = {"__cmd__": parts[0], "__cmd_val__": parts[1]}
        rest = parts[2:]
        if len(rest) % 2:
            rest = rest[:-1]
        for index in range(0, len(rest), 2):
            fields[rest[index]] = rest[index + 1]
        messages.append(fields)


def profile_id(_userid: str, requested: str) -> str:
    """The profile id the console already saved.

    That value has to come back unchanged. An empty request means this game
    has not saved one yet. The account userid is not a profile id, so it is
    not turned into one here.
    """
    if requested.isdigit():
        value = int(requested)
        if 1 <= value <= _PROFILE_MAX:
            return str(value)
    return ""


def _wire(value: str) -> str:
    """Keep a field on one line. A backslash would split the message."""
    return "".join(char for char in value if 32 <= ord(char) < 127 and char != "\\")


def gamespy_message(command: str, value: str, fields: list[tuple[str, str]]) -> bytes:
    body = "".join(f"\\{_wire(key)}\\{_wire(item)}" for key, item in fields)
    return f"\\{_wire(command)}\\{_wire(value)}{body}\\final\\".encode("ascii")


class PresenceServer(threading.Thread):
    """TCP listener. One thread per console. ``stop()`` closes the socket."""

    def __init__(
        self,
        host: str,
        port: int,
        sessions: SessionStore,
        players: PlayerStore | None = None,
        friend_games: frozenset[str] | None = None,
    ) -> None:
        super().__init__(name="presence", daemon=True)
        self._sessions = sessions
        self._players = players
        self._friend_games = friend_games or frozenset()
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self._socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self._socket.bind((host, port))
        self._socket.listen(5)
        self._socket.settimeout(0.5)
        self._stopped = threading.Event()

    @property
    def address(self) -> tuple[str, int]:
        host, port = self._socket.getsockname()
        return host, port

    def stop(self) -> None:
        self._stopped.set()
        self._socket.close()

    def run(self) -> None:
        while not self._stopped.is_set():
            try:
                conn, peer = self._socket.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            worker = threading.Thread(
                target=_serve_client,
                args=(conn, peer[0], self._sessions, self._players, self._friend_games),
                name="presence-client",
                daemon=True,
            )
            worker.start()


def _serve_client(
    conn: socket.socket,
    peer: str,
    sessions: SessionStore,
    players: PlayerStore | None,
    friend_games: frozenset[str],
) -> None:
    challenge = "".join(secrets.choice(_CHALLENGE_ALPHABET) for _ in range(10))
    profile: dict[str, str] = {}
    LOGGER.debug("Presence connected from %s", peer)
    try:
        conn.settimeout(180)
        conn.sendall(
            gamespy_message("lc", "1", [("challenge", challenge), ("id", "1")])
        )
        pending = ""
        while True:
            chunk = conn.recv(4096)
            if not chunk:
                return
            pending += chunk.decode("latin1")
            if len(pending) > _MAX_BUFFER:
                LOGGER.warning("Presence closed: message too large")
                LOGGER.debug("Presence closed %s: message too large", peer)
                return
            messages, pending = parse_messages(pending)
            for message in messages:
                if not _handle(
                    conn, peer, sessions, players, friend_games, challenge, profile, message
                ):
                    return
    except TimeoutError:
        LOGGER.debug("Presence closed %s: idle", peer)
    except OSError as exc:
        LOGGER.debug("Presence closed %s: %s", peer, exc.strerror or exc)
    except Exception:
        LOGGER.debug("Presence failed for %s", peer)
        LOGGER.exception("Presence failed")
    finally:
        conn.close()
        LOGGER.debug("Presence disconnected %s", peer)


def _handle(
    conn: socket.socket,
    peer: str,
    sessions: SessionStore,
    players: PlayerStore | None,
    friend_games: frozenset[str],
    challenge: str,
    profile: dict[str, str],
    message: dict[str, str],
) -> bool:
    command = message.get("__cmd__", "")
    match command:
        case "login":
            return _login(
                conn, peer, sessions, players, friend_games, challenge, profile, message
            )
        case "ka":
            conn.sendall(gamespy_message("ka", "", []))
            return True
        case "logout":
            LOGGER.info("Presence logout")
            LOGGER.debug("Presence logout %s", peer)
            return False
        case "updatepro":
            _remember_profile(profile, players, message)
            LOGGER.debug("Presence updatepro from %s %s", peer, _fields(message))
            return True
        case "getprofile":
            LOGGER.debug(
                "Presence getprofile from %s profile=%s",
                peer,
                message.get("profileid", profile.get("profileid", "")),
            )
            _profile(conn, profile, players, message)
            return True
        case "status":
            LOGGER.debug(
                "Presence status %s stat=%s loc=%s",
                peer,
                message.get("statstring", ""),
                message.get("locstring", ""),
            )
            return True
        case "addbuddy":
            _add_buddy(conn, players, profile, message)
            return True
        case "delbuddy":
            _remove_buddy(players, profile, message)
            return True
        case _:
            LOGGER.info("Presence %s", command or "<missing>")
            LOGGER.debug("Presence %s from %s %s", command or "<missing>", peer, _fields(message))
            return True


# The cart keeps a new code gray until this exact reply arrives. It is the
# other player accepting the request, which a one-console test cannot send.
_AUTHORIZE = "I have authorized your request to add me to your list"


def _send_buddy_list(conn: socket.socket, players: PlayerStore | None, owner: str) -> list[str]:
    """The block and friend lists. Status arrives only after login is finished."""
    friends = players.list_buddies(owner) if players is not None else []
    conn.sendall(gamespy_message("blk", "0", [("list", "")]))
    conn.sendall(gamespy_message("bdy", str(len(friends)), [("list", ",".join(friends))]))
    return friends


def _announce_buddies(conn: socket.socket, friends: list[str]) -> None:
    for friend in friends:
        _buddy_authorized(conn, friend)
        _buddy_status(conn, friend)


def _buddy_authorized(conn: socket.socket, friend: str) -> None:
    conn.sendall(gamespy_message("bm", "1", [("f", friend), ("msg", _AUTHORIZE)]))


def _buddy_status(conn: socket.socket, friend: str) -> None:
    conn.sendall(
        gamespy_message(
            "bm",
            "100",
            [("f", friend), ("msg", "|s|1|ss|Online|ls||ip|0|p|0|qm|0")],
        )
    )


def _buddy_id(message: dict[str, str]) -> str:
    for key in ("newprofileid", "delprofileid", "profileid", "buddy"):
        value = message.get(key, "")
        if value.isdigit():
            return value
    return ""


def _add_buddy(
    conn: socket.socket,
    players: PlayerStore | None,
    profile: dict[str, str],
    message: dict[str, str],
) -> None:
    owner = profile.get("profileid", "")
    friend = _buddy_id(message)
    if players is None or not owner.isdigit() or not friend.isdigit() or friend == owner:
        LOGGER.debug("Presence addbuddy ignored owner=%s friend=%s", owner, friend or "?")
        return
    accepted = players.add_buddy(owner, friend)
    if accepted:
        LOGGER.debug("Presence addbuddy %s -> %s", owner, friend)
    else:
        LOGGER.debug("Presence addbuddy refused owner=%s friend=%s", owner, friend)
    friends = _send_buddy_list(conn, players, owner)
    if accepted:
        _announce_buddies(conn, friends)


def _remove_buddy(
    players: PlayerStore | None,
    profile: dict[str, str],
    message: dict[str, str],
) -> None:
    owner = profile.get("profileid", "")
    friend = _buddy_id(message)
    if players is None or not owner.isdigit() or not friend.isdigit():
        return
    players.remove_buddy(owner, friend)
    LOGGER.debug("Presence delbuddy %s -> %s", owner, friend)


_HIDDEN = frozenset({"authtoken", "response", "challenge", "password", "proof"})


def _fields(message: dict[str, str]) -> str:
    shown = (
        f"{key}={value}"
        for key, value in message.items()
        if not key.startswith("_") and key not in _HIDDEN
    )
    return " ".join(shown)


def _login(
    conn: socket.socket,
    peer: str,
    sessions: SessionStore,
    players: PlayerStore | None,
    friend_games: frozenset[str],
    challenge: str,
    profile: dict[str, str],
    message: dict[str, str],
) -> bool:
    token = message.get("authtoken", "")
    record = sessions.recall(token)
    if record is None:
        LOGGER.warning("Presence login rejected: unknown token")
        LOGGER.debug("Presence login from %s rejected: unknown token", peer)
        conn.sendall(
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
        return True
    client_challenge = message.get("challenge", "")
    expected = generate_response(challenge, record.challenge, client_challenge, token)
    if message.get("response") != expected:
        LOGGER.warning("Presence login: response did not match")
        LOGGER.debug("Presence login from %s: response did not match", peer)
    proof = generate_proof(challenge, record.challenge, client_challenge, token)
    profileid = _assign_profile_id(
        players,
        record.userid,
        record.gamecd,
        message.get("profileid", ""),
    )
    stored = _profile_nick(players, record.userid, record.gamecd, profileid)
    uniquenick = stored
    # A game with its own nick, such as Fire Emblem, keeps that nick. A game
    # without one takes the nick built from this login's gsbrcd. A nick left
    # over from another game is replaced too. A nick the player set is kept.
    if not profile_nick(record.gamecd, profileid):
        built = console_nick(record.userid, record.gsbrcd)
        prefix = built[:9]
        stale = not stored or (prefix != "" and stored.startswith(prefix))
        stale = stale or generated_nick(record.gamecd, profileid, stored)
        if built and stale:
            uniquenick = built
            if players is not None and profileid.isdigit() and stored != built:
                players.update_profile(profileid, {"uniquenick": built})
    profile.clear()
    profile.update(
        {
            "userid": record.userid,
            "profileid": profileid,
            "uniquenick": uniquenick,
            "gamecd": record.gamecd,
        }
    )
    sesskey = str(secrets.randbelow(900000000) + 100000000)
    # A friend list is sent only for a game that declared one. SDK 3 reads
    # that list before it accepts the login reply. An older game reads \\lc\\2
    # first and stores userid in 31 bits, so the account number cannot go in
    # that field. Authorization stays after login: sending it first makes SDK 3
    # drop the session.
    sdk3 = message.get("sdkrevision") == "3"
    friends_enabled = message.get("gamename", "") in friend_games
    login = gamespy_message(
        "lc",
        "2",
        [
            ("sesskey", sesskey),
            ("proof", proof),
            ("userid", record.userid if sdk3 else profileid),
            ("profileid", profileid),
            ("uniquenick", uniquenick),
            ("lt", login_ticket()),
            ("id", message.get("id", "1")),
        ],
    )
    friends: list[str] = []
    if friends_enabled and sdk3:
        friends = _send_buddy_list(conn, players, profileid)
        conn.sendall(login)
    elif friends_enabled:
        conn.sendall(login)
        friends = _send_buddy_list(conn, players, profileid)
    else:
        conn.sendall(login)
    if friends_enabled:
        _announce_buddies(conn, friends)
    LOGGER.info(
        "Presence login game=%s sdk=%s",
        message.get("gamename", record.gamecd or "?"),
        message.get("sdkrevision", "?"),
    )
    LOGGER.debug("Presence login %s userid=%s profile=%s", peer, record.userid, profileid)
    return True


def _profile_nick(players: PlayerStore | None, userid: str, gamecd: str, profileid: str) -> str:
    """The nick stored for this game, or the one its package assigns."""
    if players is not None:
        stored = players.profile_for(userid, gamecd)
        if stored is not None:
            return stored.uniquenick
    return profile_nick(gamecd, profileid)


def _assign_profile_id(
    players: PlayerStore | None,
    userid: str,
    gamecd: str,
    requested: str,
) -> str:
    """The id the console saved, or the one already stored for this game."""
    if players is not None and requested == "":
        stored = players.profile_for(userid, gamecd)
        if stored is not None:
            return stored.profileid
    chosen = profile_id(userid, requested)
    if players is None:
        return chosen
    return players.remember_profile(userid, gamecd, chosen)


def _remember_profile(
    profile: dict[str, str],
    players: PlayerStore | None,
    message: dict[str, str],
) -> None:
    fields: dict[str, str] = {}
    for key in ("firstname", "lastname", "nick", "uniquenick", "email"):
        value = message.get(key, "")
        if value:
            profile[key] = value
            fields[key] = value
    partner = message.get("partnerid", "")
    if partner:
        profile["pid"] = partner
        fields["partnerid"] = partner
    profileid = profile.get("profileid", "")
    if players is not None and profileid:
        players.update_profile(profileid, fields)


def _profile(
    conn: socket.socket,
    profile: dict[str, str],
    players: PlayerStore | None,
    message: dict[str, str],
) -> None:
    profile = _profile_source(profile, players, message)
    uniquenick = profile.get("uniquenick", "")
    email = profile.get("email", "")
    if not email and uniquenick:
        email = f"{uniquenick}@nds"
    fields = [
        ("profileid", message.get("profileid", profile.get("profileid", "1"))),
        ("nick", profile.get("nick", uniquenick)),
        ("userid", profile.get("userid", "1")),
        ("email", email),
        ("sig", secrets.token_hex(16)),
        ("uniquenick", uniquenick),
        ("pid", profile.get("pid", "11")),
    ]
    for key in ("firstname", "lastname"):
        value = profile.get(key, "")
        if value:
            fields.append((key, value))
    fields.extend(
        [
            ("lon", "0.000000"),
            ("lat", "0.000000"),
            ("loc", ""),
            ("id", message.get("id", "1")),
        ]
    )
    conn.sendall(gamespy_message("pi", "", fields))


def _profile_source(
    profile: dict[str, str],
    players: PlayerStore | None,
    message: dict[str, str],
) -> dict[str, str]:
    requested = message.get("profileid", "")
    local_id = profile.get("profileid", "")
    if requested == "" or requested == local_id or players is None:
        return profile
    stored = players.profile_by_id(requested)
    if stored is None:
        return {"profileid": requested, "userid": "", "uniquenick": ""}
    return _stored_profile(stored)


def _stored_profile(stored: Profile) -> dict[str, str]:
    fields = {
        "profileid": stored.profileid,
        "userid": stored.userid,
        "nick": stored.nick,
        "uniquenick": stored.uniquenick,
        "email": stored.email,
        "firstname": stored.firstname,
        "lastname": stored.lastname,
    }
    if stored.partnerid:
        fields["pid"] = stored.partnerid
    return fields
