"""GameSpy player-data storage on TCP 29920.

A DS game resolves ``<gamename>.gamestats.gs.nintendowifi.net``. It XOR-decodes
the first 38 bytes with ``GameSpy3D`` and looks for ``challenge``. Later
messages keep that XOR on the body and leave ``\\final\\`` in the clear. After
``\\auth\\`` and ``\\authp\\`` the game reads and writes a record with
``getpd`` / ``setpd``. The record kind comes from the game package.
"""

from __future__ import annotations

import logging
import re
import socket
import time

from server.db.repository import PlayerStore, Profile
from server.net.listeners import TcpListener
from server.services.account.profiles import ProfileDirectory
from server.services.account.sessions import LoginRecord, SessionStore
from server.services.gamespy import new_sesskey, random_challenge

LOGGER = logging.getLogger(__name__)

_ENC = b"GameSpy3D"
_FINAL = b"\\final\\"
_DATA = b"\\data\\"
_MAX_BUFFER = 512 * 1024
_UNREGISTERED = "pd"


class GamestatsServer(TcpListener):
    """The player-data port."""

    label = "Gamestats"
    idle_timeout = 180

    def __init__(
        self,
        host: str,
        port: int,
        players: PlayerStore,
        profiles: ProfileDirectory,
        sessions: SessionStore,
        record_kinds: dict[str, str],
    ) -> None:
        super().__init__("gamestats", host, port)
        self.players = players
        self.profiles = profiles
        self.sessions = sessions
        self.record_kinds = record_kinds

    def converse(self, conn: socket.socket, peer: str) -> None:
        GamestatsConnection(self, conn, peer).run()


class GamestatsConnection:
    """One console: the game it named and the account it authenticated."""

    def __init__(self, server: GamestatsServer, conn: socket.socket, peer: str) -> None:
        self._server = server
        self._conn = conn
        self._peer = peer
        self._pending = bytearray()
        self._gamename = ""
        self._login: LoginRecord | None = None
        # Ids this console presented as its own, each with the profile it stands for.
        self._own_pids: dict[str, str] = {}

    def run(self) -> None:
        self._conn.sendall(challenge_packet())
        while True:
            body = _next_body(self._conn, self._pending)
            if body is None:
                return
            command, fields, payload = _split(body)
            match command:
                case "auth":
                    self._conn.sendall(self._auth(fields))
                case "authp":
                    self._conn.sendall(self._authp(fields))
                case "setpd":
                    self._conn.sendall(self._setpd(fields, payload))
                case "getpd":
                    self._conn.sendall(self._getpd(fields))
                case _:
                    self._unknown(command, body)

    def _auth(self, fields: dict[str, str]) -> bytes:
        self._gamename = fields.get("gamename", "")
        LOGGER.debug("Gamestats auth from %s game=%s", self._peer, self._gamename or "?")
        return _text(f"\\sesskey\\{new_sesskey()}\\id\\{fields.get('id', '1')}")

    def _authp(self, fields: dict[str, str]) -> bytes:
        self._login = self._server.sessions.recall(fields.get("authtoken", ""))
        requested = fields.get("pid", "")
        profileid = self._authp_profile_id(requested)
        if self._login is not None and requested.isdecimal():
            self._own_pids[requested] = profileid
        LOGGER.debug("Gamestats authp from %s profile=%s", self._peer, profileid)
        return _text(f"\\pauthr\\{profileid}\\lid\\{fields.get('lid', '0')}")

    def _authp_profile_id(self, requested: str) -> str:
        """The id to answer. A stored profile keeps its id, whatever was requested."""
        login = self._login
        if login is None:
            if requested.isdecimal():
                return requested
            LOGGER.warning("Gamestats authp without a known account token")
            return "0"
        game = self._account_game(login)
        profile = self._server.players.profile_for(login.userid, game)
        if profile is None:
            profile = self._server.profiles.resolve(login.userid, game, requested, login.gsbrcd)
        return profile.profileid or "0"

    def _account_game(self, login: LoginRecord) -> str:
        """The game the account's profile is stored under."""
        return login.gamecd or self._gamename or "gamestats"

    def _owner(self, pid: str) -> Profile | None:
        """The profile that holds the records asked for as ``pid``.

        That is the profile stored under ``pid``, else the one ``pid`` stands for
        when this console presented it as its own.
        """
        players = self._server.players
        profile = players.profile_by_id(pid)
        if profile is not None or pid not in self._own_pids:
            return profile
        return players.profile_by_id(self._own_pids[pid])

    def _claim_owner(self, pid: str) -> Profile:
        """The profile a save under an unknown ``pid`` goes to. No stored profile moves."""
        login = self._login
        if login is not None and login.userid:
            userid, game, gsbrcd = login.userid, self._account_game(login), login.gsbrcd
        else:
            userid, game, gsbrcd = pid, self._gamename or "gamestats", ""
        stored = self._server.players.profile_for(userid, game)
        if stored is not None:
            return stored
        return self._server.profiles.resolve(userid, game, pid, gsbrcd)

    def _record_kind(self) -> str:
        return self._server.record_kinds.get(self._gamename, _UNREGISTERED)

    def _setpd(self, fields: dict[str, str], payload: bytes) -> bytes:
        pid = fields.get("pid", "")
        lid = fields.get("lid", "0")
        modified = int(time.time())
        if not pid.isdecimal():
            LOGGER.warning("Gamestats setpd without a profile id")
            return _set_reply(False, lid, pid, modified)
        players = self._server.players
        owner = self._owner(pid) or self._claim_owner(pid)
        kind = self._record_kind()
        slot = _slot(fields)
        payload = _without_trailing_nul(payload)
        if fields.get("kv", "1") != "0":
            previous = players.get_record(owner.gamecd, kind, owner.profileid, slot)
            if previous is not None:
                payload = _merge_pairs(_without_trailing_nul(previous.payload), payload)
        try:
            modified = players.put_record(owner.gamecd, kind, owner.profileid, slot, "", payload)
        except ValueError as exc:
            LOGGER.warning("Gamestats setpd rejected: %s", _rejection(exc))
            LOGGER.debug("Gamestats setpd rejected: %s", exc)
            return _set_reply(False, lid, pid, modified)
        self._own_pids[pid] = owner.profileid
        LOGGER.info("Gamestats setpd game=%s slot=%s (%d bytes)", owner.gamecd, slot, len(payload))
        LOGGER.debug("Gamestats setpd profile=%s", pid)
        return _set_reply(True, lid, pid, modified)

    def _getpd(self, fields: dict[str, str]) -> bytes:
        pid = fields.get("pid", "")
        lid = fields.get("lid", "0")
        keys = fields.get("keys", "")
        slot = _slot(fields)
        payload = b""
        modified = 0
        owner = self._owner(pid) if pid.isdecimal() else None
        if owner is not None:
            found = self._server.players.get_record(
                owner.gamecd, self._record_kind(), owner.profileid, slot
            )
            if found is not None:
                payload = _without_trailing_nul(found.payload)
                modified = found.updated_at
        payload = _filter_pairs(payload, keys)
        LOGGER.info("Gamestats getpd slot=%s keys=%s (%d bytes)", slot, keys or "*", len(payload))
        LOGGER.debug("Gamestats getpd profile=%s", pid or "?")
        return _get_reply(lid, pid, modified, payload)

    def _unknown(self, command: str, body: bytes) -> None:
        name = command or "<missing>"
        LOGGER.info("Gamestats %s", name)
        LOGGER.debug("Gamestats %s from %s %s", name, self._peer, _preview(body))


def xor_gamespy(data: bytes) -> bytes:
    """The repeating XOR the stats SDK applies before ``\\final\\``."""
    size = len(_ENC)
    return bytes(byte ^ _ENC[index % size] for index, byte in enumerate(data))


def encode_message(body: bytes) -> bytes:
    """XOR the body and leave the terminator in the clear."""
    return xor_gamespy(body) + _FINAL


def challenge_packet() -> bytes:
    """38 bytes the console XOR-decodes before it looks for ``challenge``."""
    token = random_challenge(20)
    plain = f"\\challenge\\{token}\\final\\".encode("ascii")
    return xor_gamespy(plain)


def _text(body: str) -> bytes:
    return encode_message(body.encode("latin1"))


def _next_body(conn: socket.socket, pending: bytearray) -> bytes | None:
    """One message. ``\\final\\`` is clear; everything before it is XOR-encoded.

    A counted ``\\data\\`` block is taken by its ``length``, so the cipher
    text may contain the clear terminator without ending the unit.
    """
    while True:
        decoded = xor_gamespy(bytes(pending))
        data_at = decoded.find(_DATA)
        if data_at >= 0:
            length = _declared_length(decoded[:data_at])
            if length is not None:
                end = data_at + len(_DATA) + length
                if len(pending) < end and not _fill(conn, pending, end):
                    return None
                if pending[end : end + len(_FINAL)] != _FINAL and len(pending) < end + len(_FINAL):
                    _fill(conn, pending, end + len(_FINAL))
                consumed = end
                if pending[end : end + len(_FINAL)] == _FINAL:
                    consumed += len(_FINAL)
                body = xor_gamespy(bytes(pending[:end]))
                del pending[:consumed]
                return body
        final_at = pending.find(_FINAL)
        if final_at >= 0 and (data_at < 0 or final_at < data_at):
            body = xor_gamespy(bytes(pending[:final_at]))
            del pending[: final_at + len(_FINAL)]
            return body
        if not _fill(conn, pending):
            return None


def _fill(conn: socket.socket, pending: bytearray, minimum: int | None = None) -> bool:
    target = len(pending) + 1 if minimum is None else minimum
    while len(pending) < target:
        chunk = conn.recv(4096)
        if not chunk:
            return False
        pending.extend(chunk)
        if len(pending) > _MAX_BUFFER:
            raise ValueError("gamestats message is too large")
    return True


def _declared_length(header: bytes) -> int | None:
    text = header.decode("latin1")
    marker = "\\length\\"
    at = text.rfind(marker)
    if at < 0:
        return None
    digits = []
    for char in text[at + len(marker) :]:
        if not char.isdecimal():
            break
        digits.append(char)
    if not digits:
        return None
    length = int("".join(digits))
    if length > _MAX_BUFFER:
        raise ValueError("gamestats message is too large")
    return length


# Names that end the ``keys`` list. The list itself is ``\keys\a\b\c\``, not pairs.
_FIELD_NAMES = frozenset({"pid", "ptype", "dindex", "keys", "lid", "length", "id", "mod", "kv"})


def _split(body: bytes) -> tuple[str, dict[str, str], bytes]:
    marker = body.find(_DATA)
    head = body if marker < 0 else body[:marker]
    payload = b"" if marker < 0 else body[marker + len(_DATA) :]
    parts = head.decode("latin1").split("\\")
    if parts and parts[0] == "":
        parts = parts[1:]
    if not parts:
        return "", {}, payload
    command = parts[0]
    rest = parts[1:]
    if rest:
        rest = rest[1:]
    fields = _fields(rest)
    if fields.get("length", "").isdecimal():
        payload = payload[: int(fields["length"])]
    return command, fields, payload


def _fields(parts: list[str]) -> dict[str, str]:
    """Pair names with values. ``keys`` keeps every name up to the next field."""
    fields: dict[str, str] = {}
    index = 0
    while index < len(parts):
        name = parts[index]
        if name == "keys":
            index += 1
            names: list[str] = []
            while index < len(parts) and parts[index] not in _FIELD_NAMES:
                if parts[index]:
                    names.append(parts[index])
                index += 1
            fields["keys"] = "\\".join(names)
            continue
        if index + 1 >= len(parts):
            break
        fields[name] = parts[index + 1]
        index += 2
    return fields


def _slot(fields: dict[str, str]) -> str:
    return f"{fields.get('ptype', '0')}:{fields.get('dindex', '0')}"


def _without_trailing_nul(payload: bytes) -> bytes:
    """The cartridge appends a NUL after the record. Returning it blanks the list."""
    if payload.endswith(b"\x00"):
        return payload[:-1]
    return payload


def _record_pairs(payload: bytes) -> list[tuple[str, str]]:
    text = payload.decode("latin1")
    if text.startswith("\\"):
        text = text[1:]
    if not text:
        return []
    parts = text.split("\\")
    if len(parts) % 2:
        parts = parts[:-1]
    return [(parts[index], parts[index + 1]) for index in range(0, len(parts), 2) if parts[index]]


def _join_pairs(pairs: list[tuple[str, str]]) -> bytes:
    return "".join(f"\\{key}\\{value}" for key, value in pairs).encode("latin1")


def _merge_pairs(existing: bytes, update: bytes) -> bytes:
    """``kv`` 1 writes the keys in this upload and leaves the others in the slot."""
    incoming = _record_pairs(update)
    current = _record_pairs(existing)
    if not incoming or not current:
        return update
    merged = dict(current)
    order = [key for key, _ in current]
    for key, value in incoming:
        if key not in merged:
            order.append(key)
        merged[key] = value
    return _join_pairs([(key, merged[key]) for key in order])


def _asked_keys(keys_field: str) -> list[str]:
    """Key names from one ``getpd``. The SDK separates them with byte 0x01."""
    names: list[str] = []
    for piece in keys_field.replace("\x01", "\\").split("\\"):
        if piece and piece not in names:
            names.append(piece)
    return names


def _filter_pairs(payload: bytes, keys_field: str) -> bytes:
    """Return the asked keys that have a value. An empty list means the whole record.

    A missing key is left out, so a request for ``rental01`` is an empty reply
    and cannot repeat the unit stored under ``rental00``.
    """
    pairs = [(key, value) for key, value in _record_pairs(payload) if value]
    if not pairs:
        return b"" if keys_field else payload
    if not keys_field:
        return payload
    wanted = set(_asked_keys(keys_field))
    selected = [(key, value) for key, value in pairs if key in wanted]
    return _join_pairs(selected)


def _rejection(exc: ValueError) -> str:
    """The reason a save failed, without the profile id."""
    text = str(exc)
    if text.startswith("profile ") and text.endswith(" is not stored"):
        return "profile is not stored"
    return text


def _set_reply(ok: bool, lid: str, pid: str, modified: int) -> bytes:
    flag = "1" if ok else "0"
    body = f"\\setpdr\\{flag}\\lid\\{lid}\\pid\\{pid}\\mod\\{modified}"
    return _text(body)


def _get_reply(lid: str, pid: str, modified: int, payload: bytes) -> bytes:
    head = (
        f"\\getpdr\\1\\lid\\{lid}\\pid\\{pid}\\mod\\{modified}\\length\\{len(payload)}\\data\\"
    ).encode("latin1")
    return encode_message(head + payload)


_SECRET_FIELD = re.compile(r"\\(authtoken|response|proof|password)\\[^\\]*")


def _preview(body: bytes) -> str:
    text = body.decode("latin1", errors="replace")
    text = "".join(char if 32 <= ord(char) < 127 else "." for char in text)
    text = _SECRET_FIELD.sub(r"\\\1\\***", text)
    if len(text) > 180:
        return text[:180] + "..."
    return text
