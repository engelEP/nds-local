"""The GameSpy presence handshake the console opens after NAS login."""

from __future__ import annotations

import socket
import tempfile
import unittest
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from server.db.repository import PlayerStore
from server.games import load_games
from server.services.account.available import AvailableServer, availability_reply
from server.services.account.nas import NasService
from server.services.account.presence import PresenceServer
from server.services.account.profiles import ProfileDirectory, console_nick
from server.services.account.sessions import SessionStore
from server.services.forms import parse_form
from server.services.gamespy import (
    gamespy_base64,
    gamespy_message,
    generate_proof,
    generate_response,
    login_ticket,
    parse_messages,
)

_GAMES = load_games()
_FRIENDS = frozenset({"fireemblemds"})


@dataclass
class _Running:
    players: PlayerStore
    profiles: ProfileDirectory
    nas: NasService
    address: tuple[str, int]


@contextmanager
def _presence(
    path: Path | None = None,
    friend_games: frozenset[str] = frozenset(),
) -> Iterator[_Running]:
    """A presence server over a database file. A temporary one without ``path``."""
    with tempfile.TemporaryDirectory() as tmp:
        players = PlayerStore(path or Path(tmp) / "nds.sqlite")
        try:
            profiles = ProfileDirectory(players, _GAMES)
            sessions = SessionStore()
            nas = NasService(sessions, players, "dls1.nintendowifi.net")
            server = PresenceServer("127.0.0.1", 0, sessions, players, profiles, friend_games)
            server.start()
            try:
                yield _Running(players, profiles, nas, server.address)
            finally:
                server.stop()
                server.join(timeout=2)
        finally:
            players.close()


class ProofTests(unittest.TestCase):
    def test_proof_swaps_the_challenges(self) -> None:
        response = generate_response("SERVERCHAL", "naschall", "clientchal", "tok")
        proof = generate_proof("SERVERCHAL", "naschall", "clientchal", "tok")
        self.assertEqual(response, "2695026d81cad8318b7a41d34aab6131")
        self.assertEqual(proof, "faff64e1cf1759d6058fa5013f1d73e0")

    def test_login_ticket_is_gamespy_base64(self) -> None:
        raw = bytes([0xFB, 0xFF, 0xBF]) + bytes(13)
        self.assertEqual(gamespy_base64(raw), "[][]AAAAAAAAAAAAAAAAAA__")
        ticket = login_ticket()
        self.assertEqual(len(ticket), 24)
        self.assertTrue(ticket.endswith("__"))
        self.assertNotIn("=", ticket)
        self.assertNotIn("+", ticket)
        self.assertNotIn("/", ticket)


class HandshakeTests(unittest.TestCase):
    def setUp(self) -> None:
        running = self.enterContext(_presence())
        self.nas = running.nas
        self.address = running.address

    def test_login_returns_the_proof_for_that_nas_token(self) -> None:
        _status, body = self.nas.handle(
            "/ac",
            {"action": "login", "userid": "4", "gamecd": "YFEP"},
        )
        fields = parse_form(body)
        with socket.create_connection(self.address, timeout=2) as sock:
            sock.settimeout(2)
            challenge = _read_message(sock)["challenge"]
            response = generate_response(
                challenge,
                fields["challenge"],
                "CLIENTCHAL",
                fields["token"],
            )
            login = (
                "\\login\\\\challenge\\CLIENTCHAL\\authtoken\\"
                + fields["token"]
                + "\\response\\"
                + response
                + "\\profileid\\42\\gamename\\fireemblemds\\sdkrevision\\3\\id\\1\\final\\"
            )
            sock.sendall(login.encode("ascii"))
            replies = _read_until(sock, "lc")
        reply = replies[-1]
        self.assertEqual(reply["__cmd__"], "lc")
        self.assertEqual(reply["__cmd_val__"], "2")
        self.assertEqual(
            reply["proof"],
            generate_proof(challenge, fields["challenge"], "CLIENTCHAL", fields["token"]),
        )
        self.assertEqual(reply["userid"], "4")
        self.assertEqual(reply["profileid"], "42")
        self.assertEqual(reply["uniquenick"], "fe42")

    def test_profile_reply_returns_the_lastname(self) -> None:
        _status, body = self.nas.handle("/ac", {"action": "login", "userid": "4"})
        fields = parse_form(body)
        with socket.create_connection(self.address, timeout=2) as sock:
            sock.settimeout(2)
            challenge = _read_message(sock)["challenge"]
            response = generate_response(
                challenge, fields["challenge"], "CLIENTCHAL", fields["token"]
            )
            sock.sendall(
                (
                    "\\login\\\\challenge\\CLIENTCHAL\\authtoken\\"
                    + fields["token"]
                    + "\\response\\"
                    + response
                    + "\\profileid\\42\\sdkrevision\\3\\id\\1\\final\\"
                    "\\updatepro\\\\sesskey\\1\\lastname\\000000000YFEE2ml3d1m"
                    "\\partnerid\\11\\final\\"
                    "\\getprofile\\\\sesskey\\1\\profileid\\42\\id\\2\\final\\"
                ).encode("ascii")
            )
            replies = _read_until(sock, "pi")
        profile = replies[-1]
        self.assertEqual(profile["__cmd__"], "pi")
        self.assertEqual(profile["lastname"], "000000000YFEE2ml3d1m")
        self.assertEqual(profile["pid"], "11")
        self.assertEqual(profile["id"], "2")
        self.assertIn("sig", profile)

    def test_unknown_token_is_rejected(self) -> None:
        with socket.create_connection(self.address, timeout=2) as sock:
            sock.settimeout(2)
            _read_message(sock)
            sock.sendall(b"\\login\\\\authtoken\\nope\\challenge\\x\\response\\y\\id\\1\\final\\")
            reply = _read_message(sock)
        self.assertEqual(reply["__cmd__"], "error")
        self.assertEqual(reply["err"], "266")

    def test_stored_profile_is_reused_after_the_file_reopens(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nds.sqlite"
            first_id = _profile_from_fresh_file(path, "4", "YFEP")
            second_id = _profile_from_fresh_file(path, "4", "YFEP")
        self.assertEqual(second_id, first_id)
        self.assertNotEqual(first_id, "")

    def test_getprofile_reads_the_other_console(self) -> None:
        with _presence() as running:
            _exchange(
                running.nas,
                running.address,
                "4",
                "YFEE",
                "42",
                b"\\updatepro\\\\sesskey\\1\\lastname\\abel\\partnerid\\11\\id\\1\\final\\"
                b"\\ka\\\\final\\",
                "ka",
            )
            profile = _exchange(
                running.nas,
                running.address,
                "5",
                "YFEE",
                "99",
                b"\\getprofile\\\\sesskey\\1\\profileid\\42\\id\\2\\final\\",
                "pi",
            )
        self.assertEqual(profile["profileid"], "42")
        self.assertEqual(profile["userid"], "4")
        self.assertEqual(profile["lastname"], "abel")
        self.assertEqual(profile["pid"], "11")
        # A stored nick is sent as it is, without the uniquenick fallback.
        self.assertEqual(profile["nick"], "")
        self.assertEqual(profile["uniquenick"], "fe42")

    def test_updatepro_changes_the_own_profile_for_this_session(self) -> None:
        ask = b"\\getprofile\\\\sesskey\\1\\id\\2\\final\\"
        update = (
            b"\\updatepro\\\\sesskey\\1\\nick\\hero\\uniquenick\\marth\\firstname\\ma"
            b"\\email\\m@example\\partnerid\\7\\final\\"
        )
        with _presence() as running:
            changed = _exchange(
                running.nas, running.address, "4", "YFEP", "42", update + ask, "pi"
            )
            later = _exchange(running.nas, running.address, "4", "YFEP", "42", ask, "pi")
        self.assertEqual(changed["profileid"], "42")
        self.assertEqual(changed["nick"], "hero")
        self.assertEqual(changed["uniquenick"], "marth")
        self.assertEqual(changed["firstname"], "ma")
        self.assertEqual(changed["email"], "m@example")
        self.assertEqual(changed["pid"], "7")
        # A new login reads the uniquenick from the store and nothing else.
        self.assertEqual(later["nick"], "marth")
        self.assertEqual(later["email"], "marth@nds")
        self.assertEqual(later["pid"], "11")
        self.assertNotIn("firstname", later)

    def test_getprofile_of_an_unknown_id(self) -> None:
        with _presence() as running:
            profile = _exchange(
                running.nas,
                running.address,
                "4",
                "YFEP",
                "42",
                b"\\getprofile\\\\sesskey\\1\\profileid\\12345\\id\\2\\final\\",
                "pi",
            )
        self.assertEqual(profile["profileid"], "12345")
        for key in ("userid", "nick", "uniquenick", "email"):
            self.assertEqual(profile[key], "", key)
        self.assertEqual(profile["pid"], "11")

    def test_getprofile_before_login(self) -> None:
        with socket.create_connection(self.address, timeout=2) as sock:
            sock.settimeout(2)
            _read_message(sock)
            sock.sendall(b"\\getprofile\\\\sesskey\\1\\id\\2\\final\\")
            profile = _read_message(sock)
        self.assertEqual(profile["profileid"], "1")
        self.assertEqual(profile["userid"], "1")
        for key in ("nick", "uniquenick", "email"):
            self.assertEqual(profile[key], "", key)
        self.assertEqual(profile["pid"], "11")
        self.assertNotIn("lastname", profile)

    def test_a_superscript_digit_id_keeps_the_connection(self) -> None:
        follow = (
            b"\\getprofile\\\\sesskey\\1\\profileid\\\xb2\\id\\2\\final\\"
            b"\\addbuddy\\\\sesskey\\1\\newprofileid\\\xb2\\reason\\\\final\\"
            b"\\delbuddy\\\\sesskey\\1\\delprofileid\\\xb2\\final\\"
            b"\\ka\\\\final\\"
        )
        with _presence(friend_games=_FRIENDS) as running:
            replies = _exchange_all(
                running.nas, running.address, "4", "YFEP", "42", follow, "ka"
            )
        self.assertEqual(replies[-1]["__cmd__"], "ka")
        self.assertIn("pi", [item["__cmd__"] for item in replies])

    def test_addbuddy_after_the_profile_was_deleted_is_ignored(self) -> None:
        with _presence(friend_games=_FRIENDS) as running:
            _status, body = running.nas.handle(
                "/ac", {"action": "login", "userid": "4", "gamecd": "YFEP"}
            )
            fields = parse_form(body)
            with socket.create_connection(running.address, timeout=2) as sock:
                sock.settimeout(2)
                challenge = _read_message(sock)["challenge"]
                response = generate_response(
                    challenge, fields["challenge"], "CLIENTCHAL", fields["token"]
                )
                login = (
                    "\\login\\\\challenge\\CLIENTCHAL\\authtoken\\"
                    + fields["token"]
                    + "\\response\\"
                    + response
                    + "\\profileid\\42\\gamename\\fireemblemds\\id\\1\\final\\"
                )
                sock.sendall(login.encode("ascii") + b"\\ka\\\\final\\")
                _read_until(sock, "ka")
                self.assertTrue(running.players.delete_profile("42"))
                sock.sendall(
                    b"\\addbuddy\\\\sesskey\\1\\newprofileid\\7\\reason\\\\final\\"
                    b"\\ka\\\\final\\"
                )
                replies = _read_until(sock, "ka")
            self.assertEqual([item["__cmd__"] for item in replies], ["ka"])
            self.assertEqual(running.players.list_buddies("42"), [])

    def test_addbuddy_is_listed_on_the_next_login(self) -> None:
        with _presence(friend_games=_FRIENDS) as running:
            running.profiles.resolve("4", "YFEP", "42")
            added = _exchange_all(
                running.nas,
                running.address,
                "4",
                "YFEP",
                "42",
                b"\\addbuddy\\\\sesskey\\1\\newprofileid\\900000001\\reason\\\\final\\",
                "bm",
            )
            authorized = [
                item
                for item in added
                if item["__cmd__"] == "bm" and item["__cmd_val__"] == "1"
            ]
            self.assertEqual(len(authorized), 1)
            self.assertIn("authorized", authorized[0]["msg"])
            replies = _login_replies(running.nas, running.address, "4", "YFEP", "42", until="bm")
        listed = [item for item in replies if item["__cmd__"] == "bdy"]
        self.assertEqual(listed[-1]["__cmd_val__"], "1")
        self.assertEqual(listed[-1]["list"], "900000001")
        friends_at = next(index for index, item in enumerate(replies) if item["__cmd__"] == "bdy")
        login_at = next(
            index
            for index, item in enumerate(replies)
            if item["__cmd__"] == "lc" and item["__cmd_val__"] == "2"
        )
        authorized_at = next(
            index
            for index, item in enumerate(replies)
            if item["__cmd__"] == "bm" and item["__cmd_val__"] == "1"
        )
        self.assertLess(friends_at, login_at)
        self.assertLess(login_at, authorized_at)

    def test_an_older_sdk_gets_login_before_the_friend_list(self) -> None:
        with _presence(friend_games=_FRIENDS) as running:
            replies = _login_replies(
                running.nas,
                running.address,
                "3000000000",
                "YFEP",
                "42",
                until="bdy",
                sdk="",
                gamename="fireemblemds",
            )
        self.assertEqual(replies[0]["__cmd__"], "lc")
        self.assertEqual(replies[0]["__cmd_val__"], "2")
        self.assertEqual(replies[0]["userid"], "42")
        self.assertEqual(replies[0]["profileid"], "42")
        friends_at = next(index for index, item in enumerate(replies) if item["__cmd__"] == "bdy")
        self.assertGreater(friends_at, 0)

    def test_a_game_without_friends_gets_only_the_login(self) -> None:
        with _presence(friend_games=_FRIENDS) as running:
            replies = _login_replies(
                running.nas,
                running.address,
                "3000000000",
                "ACBP",
                "42",
                until="lc",
                sdk="",
                gamename="draculagolds",
                trail=True,
            )
        self.assertEqual([item["__cmd__"] for item in replies], ["lc"])
        self.assertEqual(replies[0]["__cmd_val__"], "2")
        self.assertEqual(replies[0]["userid"], "42")
        self.assertEqual(replies[0]["profileid"], "42")
        self.assertEqual(replies[0]["uniquenick"], "")

    def test_a_game_without_its_own_nick_uses_the_gsbrcd(self) -> None:
        with _presence() as running:
            portrait = _login_replies(
                running.nas,
                running.address,
                "4",
                "ACBP",
                "42",
                until="lc",
                sdk="",
                gamename="draculagolds",
                gsbrcd="ACBPxyz1234",
            )
            emblem = _login_replies(
                running.nas,
                running.address,
                "4",
                "YFEP",
                "7",
                until="lc",
                sdk="3",
                gamename="fireemblemds",
                gsbrcd="YFEPxyz1234",
            )
            refreshed = _login_replies(
                running.nas,
                running.address,
                "4",
                "ACBP",
                "42",
                until="lc",
                sdk="",
                gamename="draculagolds",
                gsbrcd="ACBPnew9999",
            )
            running.players.update_profile("42", {"uniquenick": "marth"})
            kept = _login_replies(
                running.nas,
                running.address,
                "4",
                "ACBP",
                "42",
                until="lc",
                sdk="",
                gamename="draculagolds",
                gsbrcd="ACBPzzz0000",
            )
            stored = running.players.profile_for("4", "ACBP")
        self.assertEqual(console_nick("443357202", "ADAJ20m3lj3"), "000d6q60iADAJ20m3lj3")
        self.assertEqual(portrait[0]["uniquenick"], "000000004ACBPxyz1234")
        self.assertEqual(len(portrait[0]["lt"]), 24)
        self.assertTrue(portrait[0]["lt"].endswith("__"))
        self.assertEqual(emblem[0]["uniquenick"], "fe7")
        self.assertEqual(refreshed[0]["uniquenick"], "000000004ACBPnew9999")
        self.assertEqual(kept[0]["uniquenick"], "marth")
        assert stored is not None
        self.assertEqual(stored.uniquenick, "marth")

    def test_a_reused_profile_drops_another_games_nick(self) -> None:
        with _presence() as running:
            running.profiles.resolve("4", "ACBP", "42")
            running.players.update_profile("42", {"uniquenick": "fe818351861"})
            replies = _login_replies(
                running.nas,
                running.address,
                "4",
                "ACBP",
                "",
                until="lc",
                sdk="",
                gamename="draculagolds",
                gsbrcd="ACBE04sksmc",
            )
            stored = running.players.profile_for("4", "ACBP")
        self.assertEqual(replies[0]["profileid"], "42")
        self.assertEqual(replies[0]["uniquenick"], "000000004ACBE04sksmc")
        assert stored is not None
        self.assertEqual(stored.uniquenick, "000000004ACBE04sksmc")

    def test_keepalive_is_answered(self) -> None:
        with socket.create_connection(self.address, timeout=2) as sock:
            sock.settimeout(2)
            _read_message(sock)
            sock.sendall(b"\\ka\\\\final\\")
            reply = _read_message(sock)
        self.assertEqual(reply["__cmd__"], "ka")


def _profile_from_fresh_file(path: Path, userid: str, gamecd: str) -> str:
    with _presence(path) as running:
        return _login(running.nas, running.address, userid, gamecd, "")["profileid"]


def _login_replies(
    nas: NasService,
    address: tuple[str, int],
    userid: str,
    gamecd: str,
    profileid: str,
    until: str = "lc",
    sdk: str = "3",
    gamename: str = "fireemblemds",
    trail: bool = False,
    gsbrcd: str = "",
) -> list[dict[str, str]]:
    form = {"action": "login", "userid": userid, "gamecd": gamecd}
    if gsbrcd:
        form["gsbrcd"] = gsbrcd
    _status, body = nas.handle("/ac", form)
    fields = parse_form(body)
    with socket.create_connection(address, timeout=2) as sock:
        sock.settimeout(2)
        challenge = _read_message(sock)["challenge"]
        response = generate_response(challenge, fields["challenge"], "CLIENTCHAL", fields["token"])
        requested = f"\\profileid\\{profileid}" if profileid else ""
        revision = f"\\sdkrevision\\{sdk}" if sdk else ""
        login = (
            "\\login\\\\challenge\\CLIENTCHAL\\authtoken\\"
            + fields["token"]
            + "\\response\\"
            + response
            + requested
            + "\\gamename\\"
            + gamename
            + revision
            + "\\id\\1\\final\\"
        )
        sock.sendall(login.encode("ascii"))
        found = _read_until(sock, until)
        if trail:
            found.extend(_read_rest(sock))
        return found


def _login(
    nas: NasService,
    address: tuple[str, int],
    userid: str,
    gamecd: str,
    profileid: str,
) -> dict[str, str]:
    return _exchange(nas, address, userid, gamecd, profileid, b"", "lc")


def _exchange(
    nas: NasService,
    address: tuple[str, int],
    userid: str,
    gamecd: str,
    profileid: str,
    follow: bytes,
    command: str,
) -> dict[str, str]:
    found = _exchange_all(nas, address, userid, gamecd, profileid, follow, command)
    for item in reversed(found):
        if item["__cmd__"] == command:
            return item
    raise AssertionError(found)


def _exchange_all(
    nas: NasService,
    address: tuple[str, int],
    userid: str,
    gamecd: str,
    profileid: str,
    follow: bytes,
    command: str,
) -> list[dict[str, str]]:
    _status, body = nas.handle("/ac", {"action": "login", "userid": userid, "gamecd": gamecd})
    fields = parse_form(body)
    with socket.create_connection(address, timeout=2) as sock:
        sock.settimeout(2)
        challenge = _read_message(sock)["challenge"]
        response = generate_response(challenge, fields["challenge"], "CLIENTCHAL", fields["token"])
        requested = f"\\profileid\\{profileid}" if profileid else ""
        login = (
            "\\login\\\\challenge\\CLIENTCHAL\\authtoken\\"
            + fields["token"]
            + "\\response\\"
            + response
            + requested
            + "\\gamename\\fireemblemds\\id\\1\\final\\"
        )
        sock.sendall(login.encode("ascii") + follow)
        return _read_until(sock, command)


def _read_until(sock: socket.socket, command: str) -> list[dict[str, str]]:
    found: list[dict[str, str]] = []
    pending = ""
    while True:
        chunk = sock.recv(4096)
        if not chunk:
            break
        pending += chunk.decode("ascii")
        messages, pending = parse_messages(pending)
        found.extend(messages)
        if any(item["__cmd__"] == command for item in found):
            return found
    raise AssertionError(found)


def _read_rest(sock: socket.socket) -> list[dict[str, str]]:
    """Messages that arrive after the one the test was waiting for."""
    found: list[dict[str, str]] = []
    pending = ""
    sock.settimeout(0.2)
    try:
        while True:
            chunk = sock.recv(4096)
            if not chunk:
                break
            pending += chunk.decode("ascii")
            messages, pending = parse_messages(pending)
            found.extend(messages)
    except TimeoutError:
        return found
    return found


class AvailableTests(unittest.TestCase):
    def test_probe_names_the_game(self) -> None:
        packet = b"\x09\x00\x00\x00\x00fireemblemds\x00"
        parsed = availability_reply(packet)
        self.assertIsNotNone(parsed)
        assert parsed is not None
        reply, name = parsed
        self.assertEqual(name, "fireemblemds")
        self.assertEqual(reply, b"\xfe\xfd\x09\x00\x00\x00\x00")

    def test_server_answers_the_probe(self) -> None:
        server = AvailableServer("127.0.0.1", 0)
        server.start()
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
                sock.settimeout(2)
                sock.sendto(b"\x09\x00\x00\x00\x00fireemblemds\x00", server.address)
                reply, _peer = sock.recvfrom(32)
            self.assertEqual(reply, b"\xfe\xfd\x09\x00\x00\x00\x00")
        finally:
            server.stop()
            server.join(timeout=2)


def _read_message(sock: socket.socket) -> dict[str, str]:
    data = ""
    while "\\final\\" not in data:
        chunk = sock.recv(4096)
        if not chunk:
            break
        data += chunk.decode("ascii")
    messages, _rest = parse_messages(data)
    if not messages:
        raise AssertionError(data)
    return messages[0]


class ParseTests(unittest.TestCase):
    def test_incomplete_tail_is_kept(self) -> None:
        messages, rest = parse_messages("\\ka\\\\final\\\\login\\")
        self.assertEqual(messages[0]["__cmd__"], "ka")
        self.assertEqual(rest, "\\login\\")

    def test_backslash_in_a_value_cannot_split_the_reply(self) -> None:
        raw = gamespy_message("pi", "", [("lastname", "ab\\cd\n")])
        self.assertEqual(raw, b"\\pi\\\\lastname\\abcd\\final\\")


if __name__ == "__main__":
    unittest.main()
