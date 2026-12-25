"""Loan units stored through the GameSpy stats port."""

from __future__ import annotations

import socket
import tempfile
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from server.db.repository import PlayerStore
from server.games import load_games
from server.services.account.profiles import ProfileDirectory
from server.services.account.sessions import SessionStore
from server.services.gamestats import GamestatsServer, encode_message, xor_gamespy

_FINAL = b"\\final\\"


class HandshakeTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.path = Path(self._tmp.name) / "nds.sqlite"
        self.players = PlayerStore(self.path)
        games = load_games()
        self.profiles = ProfileDirectory(self.players, games)
        self.profiles.resolve("4", "YFEE", "42")
        self.sessions = SessionStore()
        self.server = GamestatsServer(
            "127.0.0.1",
            0,
            self.players,
            self.profiles,
            self.sessions,
            games.record_kinds,
        )
        self.server.start()

    def tearDown(self) -> None:
        self.server.stop()
        self.server.join(timeout=2)
        self.players.close()
        self._tmp.cleanup()

    @contextmanager
    def _connected(self) -> Iterator[socket.socket]:
        """A connection past the challenge and ``auth``."""
        with socket.create_connection(self.server.address, timeout=2) as sock:
            sock.settimeout(2)
            _recv(sock, 38)
            logged = _ask(sock, _AUTH)
            self.assertIn(b"\\sesskey\\", logged)
            yield sock

    def _authp(self, sock: socket.socket, userid: str, pid: bytes) -> bytes:
        """Log ``userid`` in and claim ``pid``. The reply to ``authp``."""
        token = self.sessions.login(userid, "YFEE").token.encode("ascii")
        return _ask(
            sock, b"\\authp\\\\authtoken\\" + token + b"\\pid\\" + pid + b"\\resp\\abcd\\lid\\2"
        )

    def test_the_challenge_is_38_encoded_bytes(self) -> None:
        with socket.create_connection(self.server.address, timeout=2) as sock:
            sock.settimeout(2)
            challenge = xor_gamespy(_recv(sock, 38))
        self.assertEqual(len(challenge), 38)
        self.assertIn(b"\\challenge\\", challenge)

    def test_login_then_player_auth_returns_the_profile(self) -> None:
        with self._connected() as sock:
            authed = self._authp(sock, "4", b"99")
        self.assertIn(b"\\pauthr\\42\\", authed)
        self.assertIn(b"\\lid\\2", authed)

    def test_a_blank_profile_id_is_answered_with_the_stored_one(self) -> None:
        with self._connected() as sock:
            authed = self._authp(sock, "5", b"")
        stored = self.players.profile_for("5", "YFEE")
        assert stored is not None
        self.assertNotEqual(stored.profileid, "")
        self.assertIn(b"\\pauthr\\" + stored.profileid.encode("ascii") + b"\\", authed)

    def test_a_taken_profile_id_is_not_answered(self) -> None:
        with self._connected() as sock:
            authed = self._authp(sock, "5", b"42")
        stored = self.players.profile_for("5", "YFEE")
        assert stored is not None
        self.assertNotEqual(stored.profileid, "42")
        self.assertIn(b"\\pauthr\\" + stored.profileid.encode("ascii") + b"\\", authed)

    def test_an_account_that_is_not_a_number_is_answered_zero(self) -> None:
        with self._connected() as sock:
            authed = self._authp(sock, "guest", b"")
        self.assertIn(b"\\pauthr\\0\\", authed)

    def test_a_save_under_an_unknown_id_does_not_move_the_profile(self) -> None:
        unit = b"\\rental00\\ONE**"
        with self._connected() as sock:
            self._authp(sock, "4", b"42")
            saved = _ask(sock, _setpd(b"999", b"3", b"0", b"7", unit))
            through_sent = _ask(sock, _getpd(b"999", b"3", b"0", b"8"))
            through_own = _ask(sock, _getpd(b"42", b"3", b"0", b"9"))
        self.assertTrue(saved.startswith(b"\\setpdr\\1\\"))
        self.assertIn(b"\\pid\\999\\", saved)
        self.assertIn(b"\\pid\\999\\", through_sent)
        self.assertTrue(through_sent.endswith(unit))
        self.assertTrue(through_own.endswith(unit))
        stored = self.players.profile_for("4", "YFEE")
        assert stored is not None
        self.assertEqual(stored.profileid, "42")
        self.assertIsNone(self.players.profile_by_id("999"))

    def test_an_unknown_id_the_console_never_presented_is_empty(self) -> None:
        unit = b"\\rental00\\ONE**"
        with self._connected() as sock:
            self._authp(sock, "4", b"99")
            _ask(sock, _setpd(b"42", b"3", b"0", b"7", unit))
            other = _ask(sock, _getpd(b"777", b"3", b"0", b"8"))
            presented = _ask(sock, _getpd(b"99", b"3", b"0", b"9"))
        self.assertIn(b"\\length\\0\\data\\", other)
        self.assertNotIn(b"ONE", other)
        self.assertTrue(presented.endswith(unit))

    def test_a_save_without_an_account_claims_the_sent_id(self) -> None:
        unit = b"\\rental00\\ONE**"
        with self._connected() as sock:
            saved = _ask(sock, _setpd(b"500", b"3", b"0", b"7", unit))
            loaded = _ask(sock, _getpd(b"500", b"3", b"0", b"8"))
        self.assertTrue(saved.startswith(b"\\setpdr\\1\\"))
        self.assertTrue(loaded.endswith(unit))
        stored = self.players.profile_by_id("500")
        assert stored is not None
        self.assertEqual((stored.userid, stored.gamecd), ("500", "fireemblemds"))

    def test_a_save_without_an_account_does_not_move_a_profile(self) -> None:
        self.profiles.resolve("500", "fireemblemds", "600")
        unit = b"\\rental00\\ONE**"
        with self._connected() as sock:
            saved = _ask(sock, _setpd(b"500", b"3", b"0", b"7", unit))
            loaded = _ask(sock, _getpd(b"500", b"3", b"0", b"8"))
        self.assertTrue(saved.startswith(b"\\setpdr\\1\\"))
        self.assertTrue(loaded.endswith(unit))
        stored = self.players.profile_for("500", "fireemblemds")
        assert stored is not None
        self.assertEqual(stored.profileid, "600")
        self.assertIsNone(self.players.profile_by_id("500"))

    def test_a_unit_round_trips_and_survives_reopening_the_file(self) -> None:
        unit = b"\\record\\hero\\final\\still-here"
        with self._connected() as sock:
            saved = _ask(sock, _setpd(b"42", b"0", b"1", b"7", unit))
            self.assertTrue(saved.startswith(b"\\setpdr\\1\\"))
            self.assertIn(b"\\lid\\7\\", saved)
            self.assertIn(b"\\pid\\42\\", saved)
            loaded = _ask(sock, b"\\getpd\\\\pid\\42\\ptype\\0\\dindex\\1\\keys\\\\lid\\8")
        self.assertIn(b"\\length\\" + str(len(unit)).encode("ascii") + b"\\data\\", loaded)
        self.assertTrue(loaded.endswith(unit))
        reopened = PlayerStore(self.path)
        try:
            record = reopened.get_record("YFEE", "loan_unit", "42", "0:1")
        finally:
            reopened.close()
        self.assertIsNotNone(record)
        assert record is not None
        self.assertEqual(record.payload, unit)

    def test_a_missing_unit_has_length_zero(self) -> None:
        with self._connected() as sock:
            loaded = _ask(sock, b"\\getpd\\\\pid\\42\\ptype\\1\\dindex\\0\\keys\\\\lid\\3")
        self.assertIn(b"\\getpdr\\1\\", loaded)
        self.assertIn(b"\\length\\0\\data\\", loaded)

    def test_an_unknown_command_keeps_the_connection(self) -> None:
        with self._connected() as sock:
            sock.sendall(encode_message(b"\\something\\\\lid\\1"))
            loaded = _ask(sock, b"\\getpd\\\\pid\\42\\ptype\\9\\dindex\\9\\keys\\\\lid\\4")
        self.assertIn(b"\\length\\0\\", loaded)

    def test_a_superscript_digit_id_keeps_the_connection(self) -> None:
        unit = b"\\rental00\\ONE**"
        with self._connected() as sock:
            _ask(sock, _setpd(b"42", b"3", b"0", b"7", unit))
            authed = self._authp(sock, "4", b"\xb2")
            saved = _ask(sock, _setpd(b"\xb2", b"3", b"0", b"8", unit))
            empty = _ask(sock, _getpd(b"\xb2", b"3", b"0", b"9"))
            huge = _ask(sock, _getpd(b"9" * 20, b"3", b"0", b"10"))
            sock.sendall(encode_message(b"\\other\\\\length\\\xb2"))
            loaded = _ask(sock, _getpd(b"42", b"3", b"0", b"11"))
        self.assertIn(b"\\pauthr\\42\\", authed)
        self.assertTrue(saved.startswith(b"\\setpdr\\0\\"))
        self.assertIn(b"\\length\\0\\data\\", empty)
        self.assertIn(b"\\length\\0\\data\\", huge)
        self.assertTrue(loaded.endswith(unit))

    def test_cipher_text_may_contain_the_clear_terminator(self) -> None:
        prefix = b"\\setpd\\\\pid\\42\\ptype\\0\\dindex\\1\\kv\\1\\lid\\7\\length\\7\\data\\"
        unit = bytes(_FINAL[index] ^ _ENC[(len(prefix) + index) % len(_ENC)] for index in range(7))
        with self._connected() as sock:
            saved = _ask(sock, prefix + unit)
            loaded = _ask(sock, b"\\getpd\\\\pid\\42\\ptype\\0\\dindex\\1\\keys\\\\lid\\8")
        self.assertTrue(saved.startswith(b"\\setpdr\\1\\"))
        self.assertTrue(loaded.endswith(unit))

    def test_a_trailing_nul_is_left_out_of_the_reply(self) -> None:
        unit = b"\\rental00\\AQQA**\x00"
        with self._connected() as sock:
            _ask(sock, _setpd(b"42", b"3", b"0", b"7", unit))
            loaded = _ask(sock, b"\\getpd\\\\pid\\42\\ptype\\3\\dindex\\0\\keys\\\\lid\\8")
        kept = unit[:-1]
        self.assertIn(b"\\length\\" + str(len(kept)).encode("ascii") + b"\\data\\", loaded)
        self.assertTrue(loaded.endswith(kept))
        self.assertFalse(loaded.endswith(b"\x00"))
        reopened = PlayerStore(self.path)
        try:
            record = reopened.get_record("YFEE", "loan_unit", "42", "3:0")
        finally:
            reopened.close()
        assert record is not None
        self.assertEqual(record.payload, kept)

    def test_a_request_for_another_key_does_not_repeat_the_unit(self) -> None:
        unit = b"\\rental00\\AQQA**"
        with self._connected() as sock:
            _ask(sock, _setpd(b"42", b"3", b"0", b"7", unit))
            both = _ask(sock, _getpd(b"42", b"3", b"0", b"8", b"rental00\\rental01"))
            other = _ask(sock, _getpd(b"42", b"3", b"0", b"9", b"rental01"))
            packed = _ask(sock, _getpd(b"42", b"3", b"0", b"10", b"rental00\x01rental01"))
        self.assertIn(b"\\rental00\\AQQA**", both)
        self.assertNotIn(b"rental01", both)
        self.assertIn(b"\\length\\0\\data\\", other)
        self.assertNotIn(b"AQQA", other)
        self.assertIn(b"\\rental00\\AQQA**", packed)
        self.assertNotIn(b"rental01", packed)

    def test_a_second_key_in_the_same_slot_keeps_the_first(self) -> None:
        with self._connected() as sock:
            _ask(sock, _setpd(b"42", b"3", b"0", b"7", b"\\rental00\\ONE**"))
            _ask(sock, _setpd(b"42", b"3", b"0", b"7", b"\\rental01\\TWO**"))
            loaded = _ask(sock, b"\\getpd\\\\pid\\42\\ptype\\3\\dindex\\0\\keys\\\\lid\\8")
        self.assertIn(b"\\rental00\\ONE**", loaded)
        self.assertIn(b"\\rental01\\TWO**", loaded)

    def test_a_plain_upload_replaces_the_slot(self) -> None:
        with self._connected() as sock:
            _ask(sock, _setpd(b"42", b"3", b"0", b"7", b"\\rental00\\ONE**"))
            _ask(sock, _setpd(b"42", b"3", b"0", b"7", b"raw-bytes"))
            loaded = _ask(sock, b"\\getpd\\\\pid\\42\\ptype\\3\\dindex\\0\\keys\\\\lid\\8")
        self.assertTrue(loaded.endswith(b"raw-bytes"))
        self.assertNotIn(b"ONE", loaded)


_ENC = b"GameSpy3D"
_AUTH = b"\\auth\\\\gamename\\fireemblemds\\response\\abcd\\port\\0\\id\\1"


def _ask(sock: socket.socket, message: bytes) -> bytes:
    """Send one message and decode the reply."""
    sock.sendall(encode_message(message))
    return _plain(_read(sock))


def _getpd(pid: bytes, ptype: bytes, dindex: bytes, lid: bytes, keys: bytes = b"") -> bytes:
    return (
        b"\\getpd\\\\pid\\"
        + pid
        + b"\\ptype\\"
        + ptype
        + b"\\dindex\\"
        + dindex
        + b"\\keys\\"
        + keys
        + b"\\lid\\"
        + lid
    )


def _setpd(pid: bytes, ptype: bytes, dindex: bytes, lid: bytes, unit: bytes) -> bytes:
    return (
        b"\\setpd\\\\pid\\"
        + pid
        + b"\\ptype\\"
        + ptype
        + b"\\dindex\\"
        + dindex
        + b"\\kv\\1\\lid\\"
        + lid
        + b"\\length\\"
        + str(len(unit)).encode("ascii")
        + b"\\data\\"
        + unit
    )


def _recv(sock: socket.socket, size: int) -> bytes:
    data = b""
    while len(data) < size:
        chunk = sock.recv(size - len(data))
        if not chunk:
            break
        data += chunk
    return data


def _plain(packet: bytes) -> bytes:
    end = packet.find(_FINAL)
    return xor_gamespy(packet[:end])


def _read(sock: socket.socket) -> bytes:
    data = b""
    while _FINAL not in data:
        chunk = sock.recv(4096)
        if not chunk:
            break
        data += chunk
    return data


if __name__ == "__main__":
    unittest.main()
