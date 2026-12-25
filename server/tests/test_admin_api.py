"""The admin API, through the test client."""

from __future__ import annotations

import base64
import tempfile
import unittest
from datetime import datetime
from pathlib import Path
from typing import Any
from unittest import mock

from fastapi.testclient import TestClient

from server.admin.app import create_app
from server.admin.context import AdminContext, ListeningPort
from server.config import ServerConfig
from server.db.repository import PlayerStore
from server.games import load_games
from server.services.account.friend_codes import friend_code
from server.services.account.nas import NasService
from server.services.account.profiles import ProfileDirectory
from server.services.account.sessions import SessionStore
from server.services.clock import ServerClock
from server.services.forms import parse_form

_SAMPLE = "900000001"
_HUGE = "9007199254740993"  # 2**53 + 1
_STARTED = 1_800_000_000
_JSON = {"Content-Type": "application/json"}


class _ApiTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.web = self.root / "web"
        self.players = PlayerStore(self.root / "nds.sqlite")
        self.addCleanup(self.players.close)
        self.clock = ServerClock(self.players)
        self.games = load_games(self.clock.now)
        context = AdminContext(
            players=self.players,
            games=self.games,
            clock=self.clock,
            config=ServerConfig(),
            started_at=_STARTED,
            ports=lambda: [ListeningPort("dns", "udp", 53), ListeningPort("ssl", "tcp", 443)],
            ssl_running=lambda: False,
        )
        app = create_app(context, self.web)
        self.client = TestClient(app, base_url="http://localhost:8080")
        self.addCleanup(self.client.close)

    def claim(self, userid: str, gamecd: str, profileid: str) -> str:
        directory = ProfileDirectory(self.players, self.games)
        return directory.resolve(userid, gamecd, profileid).profileid

    def call(self, method: str, path: str, status: int = 200, **kwargs: Any) -> Any:
        if method not in ("GET", "HEAD"):
            kwargs["headers"] = {**_JSON, **kwargs.get("headers", {})}
        response = self.client.request(method, path, **kwargs)
        self.assertEqual(response.status_code, status, response.text)
        if status == 204:
            self.assertEqual(response.content, b"")
            return None
        return response.json()

    def walk(self, game: str, limit: int, cursor: str | None = None) -> list[str]:
        """The profile ids of every slice from ``cursor`` to the end."""
        seen: list[str] = []
        while True:
            query = {"limit": limit} if cursor is None else {"limit": limit, "cursor": cursor}
            body = self.call("GET", f"/api/games/{game}/profiles", params=query)
            self.assertLessEqual(len(body["items"]), limit)
            seen += [item["profileid"] for item in body["items"]]
            cursor = body["next_cursor"]
            if cursor is None:
                return seen
            self.assertEqual(len(body["items"]), limit)

    def refused(self, method: str, path: str, status: int, code: str, **kwargs: Any) -> str:
        body = self.call(method, path, status, **kwargs)
        self.assertEqual(list(body), ["error"])
        self.assertEqual(sorted(body["error"]), ["code", "message"])
        self.assertEqual(body["error"]["code"], code, body)
        return body["error"]["message"]


class AccountTests(_ApiTest):
    def test_one_account_carries_its_profiles(self) -> None:
        with mock.patch("time.time", return_value=1_800_000_000):
            self.claim(_HUGE, "ZZZZ", "77")
        self.players.set_account_label(_HUGE, "Ana")
        account = self.call("GET", f"/api/accounts/{_HUGE}")
        self.assertEqual(
            (account["userid"], account["label"], account["created_at"], account["is_sample"]),
            (_HUGE, "Ana", "2027-01-15T08:00:00Z", False),
        )
        (unknown,) = account["profiles"]
        self.assertEqual((unknown["userid"], unknown["account_label"]), (_HUGE, "Ana"))
        self.assertEqual(
            (unknown["game_id"], unknown["game_title"], unknown["friend_code"]),
            (None, None, None),
        )
        self.assertFalse(unknown["has_friend_list"])
        self.assertTrue(self.call("GET", f"/api/accounts/{_SAMPLE}")["is_sample"])
        for userid in ("5", "abc", "9" * 30):
            self.refused("GET", f"/api/accounts/{userid}", 404, "not_found")

    def test_a_label_is_trimmed_and_limited(self) -> None:
        self.claim(_HUGE, "YFEP", "42")
        renamed = self.call("PATCH", f"/api/accounts/{_HUGE}", json={"label": "  Ana  "})
        self.assertEqual((renamed["userid"], renamed["label"]), (_HUGE, "Ana"))
        cleared = self.call("PATCH", f"/api/accounts/{_HUGE}", json={"label": ""})
        self.assertEqual(cleared["label"], "")
        for body in ({"label": "x" * 41}, {}, {"label": None}, {"label": "a", "userid": "1"}):
            self.refused("PATCH", f"/api/accounts/{_HUGE}", 422, "invalid", json=body)
        for userid in ("5", "abc", "9" * 30):
            self.refused("PATCH", f"/api/accounts/{userid}", 404, "not_found", json={"label": "a"})

    def test_delete_takes_profiles_records_and_links(self) -> None:
        self.claim("4", "YFEP", "42")
        self.players.put_record("YFEP", "loan_unit", "42", "0", "", b"a")
        self.players.add_buddy(_SAMPLE, "42")
        self.call("DELETE", "/api/accounts/4", 204)
        counts = self.players.counts()
        self.assertEqual((counts.accounts, counts.profiles, counts.friends), (1, 1, 0))
        self.refused("DELETE", "/api/accounts/4", 404, "not_found")
        for userid in (_SAMPLE, f"0{_SAMPLE}"):
            self.refused("DELETE", f"/api/accounts/{userid}", 409, "sample_profile")

    def test_other_digits_do_not_name_the_sample_account(self) -> None:
        for userid in ("%D9%A900000001", "%EF%BC%9900000001"):  # arabic and fullwidth nine
            self.refused("DELETE", f"/api/accounts/{userid}", 404, "not_found")
        self.call("GET", f"/api/accounts/{_SAMPLE}")


class GameProfileTests(_ApiTest):
    def setUp(self) -> None:
        super().setUp()
        # Three share a second, so the profile id decides between them.
        for userid, created in ((11, 100), (12, 200), (13, 200), (14, 200), (15, 300)):
            self.claim_at(created, str(userid), "YFEP", str(userid))
        self.order = ["15", "14", "13", "12", "11", _SAMPLE]

    def claim_at(self, created: int, userid: str, gamecd: str, profileid: str) -> None:
        with mock.patch("time.time", return_value=created):
            self.claim(userid, gamecd, profileid)

    def first(self, limit: int) -> tuple[list[str], str]:
        body = self.call("GET", f"/api/games/fe11/profiles?limit={limit}")
        return [item["profileid"] for item in body["items"]], body["next_cursor"]

    def test_every_limit_walks_each_profile_once_with_the_sample_last(self) -> None:
        for limit in (1, 2, 3, 5, 6, 20):
            with self.subTest(limit=limit):
                self.assertEqual(self.walk("fe11", limit), self.order)

    def test_the_default_is_five_and_the_total_counts_the_game(self) -> None:
        body = self.call("GET", "/api/games/fe11/profiles")
        self.assertEqual((len(body["items"]), body["total"]), (5, 6))
        rest = self.call(
            "GET", "/api/games/fe11/profiles", params={"cursor": body["next_cursor"]}
        )
        self.assertEqual([item["profileid"] for item in rest["items"]], [_SAMPLE])
        self.assertEqual((rest["next_cursor"], rest["total"]), (None, 6))

    def test_two_profiles_of_one_console_are_both_listed(self) -> None:
        self.claim_at(200, "13", "YFEE", "99")
        order = ["15", "99", "14", "13", "12", "11", _SAMPLE]
        for limit in (1, 2):
            self.assertEqual(self.walk("fe11", limit), order)

    def test_other_games_are_not_mixed_in(self) -> None:
        self.claim_at(250, "11", "YDQP", "50")
        self.claim_at(250, "12", "ZZZZ", "60")
        self.claim_at(250, "16", "yfep", "70")
        self.assertEqual(self.walk("fe11", 2), self.order)
        self.assertEqual(self.walk("dq9", 2), ["50"])
        self.assertEqual(self.walk("other", 1), ["70", "60"])
        self.assertEqual(self.call("GET", "/api/games/other/profiles")["total"], 2)

    def test_a_game_without_profiles_is_empty(self) -> None:
        body = self.call("GET", "/api/games/dq9/profiles")
        self.assertEqual(body, {"items": [], "next_cursor": None, "total": 0})

    def test_unknown_games_are_not_found(self) -> None:
        for game in ("nothing", "FE11", "other"):
            with self.subTest(game=game):
                self.refused("GET", f"/api/games/{game}/profiles", 404, "not_found")

    def test_limits_outside_the_bounds_are_refused(self) -> None:
        for limit in ("0", "21", "-1", "five", "", "9" * 30):
            with self.subTest(limit=limit):
                self.refused("GET", f"/api/games/fe11/profiles?limit={limit}", 422, "invalid")

    def test_the_cursors_profile_may_be_deleted(self) -> None:
        seen, cursor = self.first(3)
        self.call("DELETE", f"/api/profiles/{seen[-1]}", 204)
        self.assertEqual(seen + self.walk("fe11", 2, cursor), self.order)

    def test_additions_and_edits_between_requests_shift_nothing(self) -> None:
        seen, cursor = self.first(2)
        self.claim_at(400, "16", "YFEP", "16")
        self.call("PATCH", "/api/profiles/14", json={"nick": "a"})
        self.call("PATCH", "/api/profiles/12", json={"nick": "b"})
        self.assertEqual(seen + self.walk("fe11", 2, cursor), self.order)
        self.assertEqual(self.walk("fe11", 4), ["16", *self.order])

    def test_counts_and_labels_are_right_on_a_later_slice(self) -> None:
        self.players.add_buddy("11", "15")
        self.players.put_record("YFEP", "loan_unit", "11", "0", "", b"a")
        _seen, cursor = self.first(4)
        self.call("PATCH", "/api/accounts/11", json={"label": "Ana"})
        body = self.call("GET", "/api/games/fe11/profiles", params={"cursor": cursor})
        profile = body["items"][0]
        self.assertEqual(
            (profile["profileid"], profile["friend_count"], profile["record_count"]), ("11", 1, 1)
        )
        self.assertEqual(profile["account_label"], "Ana")
        self.assertEqual(body["items"][1]["account_label"], "")
        self.call("PATCH", "/api/accounts/11", json={"label": "Bo"})
        self.assertEqual(self.call("GET", "/api/profiles/11")["account_label"], "Bo")

    def test_a_malformed_cursor_is_refused(self) -> None:
        def encoded(text: bytes) -> str:
            return base64.urlsafe_b64encode(text).decode("ascii").rstrip("=")

        _seen, good = self.first(1)
        self.assertEqual(good, encoded(b"300.15"))
        bad = [
            "",
            "!",
            "a",
            "abc",
            good + "=",
            good + "!",
            good + "A" * 500,
            "é",
            *map(
                encoded,
                (
                    b"300",
                    b"300.15.1",
                    b"300.",
                    b"-1.15",
                    b"+1.15",
                    b" 1.15",
                    b"1_0.15",
                    b"0300.15",
                    b"3e2.15",
                    b"300.abc",
                    b"9223372036854775808.1",
                    b"1." + b"9" * 19,
                    b"1." + b"9" * 40,
                    b'["300", 15]',
                    b"\xff\xfe.1",
                    "١.1".encode(),
                ),
            ),
        ]
        for cursor in bad:
            with self.subTest(cursor=cursor[:40]):
                message = self.refused(
                    "GET", "/api/games/fe11/profiles", 422, "invalid", params={"cursor": cursor}
                )
                self.assertTrue(message.startswith("cursor:"), message)
        largest = encoded(b"9223372036854775807.9223372036854775807")
        self.assertEqual(self.walk("fe11", 20, largest), self.order)


class GameTests(_ApiTest):
    def test_games_count_their_profiles(self) -> None:
        self.claim("4", "YFEP", "42")
        self.claim("5", "YFEE", "43")
        self.claim("4", "YDQP", "44")
        self.claim("4", "ZZZZ", "45")
        games = {game["id"]: game for game in self.call("GET", "/api/games")}
        self.assertEqual(list(games), ["dq9", "fe11", "other"])
        self.assertEqual(
            games["other"],
            {
                "id": "other",
                "title": None,
                "has_downloads": False,
                "has_records": False,
                "has_friends": False,
                "profile_count": 1,
            },
        )
        self.assertEqual(self.call("GET", "/api/games/other"), games["other"])
        self.assertEqual(
            games["dq9"],
            {
                "id": "dq9",
                "title": "Dragon Quest IX",
                "has_downloads": True,
                "has_records": False,
                "has_friends": False,
                "profile_count": 1,
            },
        )
        self.assertTrue(games["fe11"]["has_records"] and games["fe11"]["has_friends"])
        # The two claimed here and the stand-in profile.
        self.assertEqual(games["fe11"]["profile_count"], 3)
        self.assertEqual(self.call("GET", "/api/games/fe11"), games["fe11"])
        for game_id in ("nothing", "FE11"):
            self.refused("GET", f"/api/games/{game_id}", 404, "not_found")
        self.call("DELETE", "/api/profiles/45", 204)
        listed = [game["id"] for game in self.call("GET", "/api/games")]
        self.assertEqual(listed, ["dq9", "fe11"])
        self.refused("GET", "/api/games/other", 404, "not_found")


class DragonQuestTests(_ApiTest):
    def weeks(self, query: str = "") -> Any:
        return self.call("GET", f"/api/dragon-quest/weeks{query}")

    def test_the_weeks_come_in_pages(self) -> None:
        self.call("PUT", "/api/server/clock", json={"server_time": "2030-01-02T00:00:00Z"})
        pages = [self.weeks(f"?page={number}") for number in (1, 2, 3)]
        self.assertEqual([len(page["items"]) for page in pages], [20, 20, 12])
        self.assertEqual(pages[0], self.weeks())
        for number, page in enumerate(pages, 1):
            self.assertEqual(
                (page["page"], page["page_size"], page["total"], page["pages"]),
                (number, 20, 52, 3),
            )
        found = [week for page in pages for week in page["items"]]
        self.assertEqual(sorted(week["index"] for week in found), list(range(52)))
        for before, after in zip(found, found[1:]):
            self.assertEqual(before["ends_at"], after["starts_at"])
        self.assertEqual(self.call("GET", "/api/dragon-quest/weeks/current"), found[0])
        small = self.weeks("?page=2&page_size=7")
        self.assertEqual((small["items"], small["pages"]), (found[7:14], 8))

    def test_past_the_end_is_empty_and_bounds_are_refused(self) -> None:
        for number in (4, 10**30):
            body = self.weeks(f"?page={number}")
            self.assertEqual((body["items"], body["page"], body["total"]), ([], number, 52))
        for query in ("page=0", "page=-1", "page=a", "page_size=0", "page_size=21"):
            with self.subTest(query=query):
                self.refused("GET", f"/api/dragon-quest/weeks?{query}", 422, "invalid")


class ProfileTests(_ApiTest):
    def test_a_profile_carries_its_game_and_code(self) -> None:
        self.claim("4", "YFEP", "42")
        self.claim("4", "YDQP", "43")
        emblem = self.call("GET", "/api/profiles/42")
        self.assertEqual(
            (emblem["game_id"], emblem["game_title"], emblem["has_friend_list"]),
            ("fe11", "Fire Emblem: Shadow Dragon", True),
        )
        self.assertEqual(emblem["friend_code"], friend_code(42, "YFEE"))
        self.assertRegex(emblem["updated_at"], r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ$")
        quest = self.call("GET", "/api/profiles/43")
        self.assertEqual((quest["game_id"], quest["friend_code"]), ("dq9", None))
        self.assertFalse(quest["has_friend_list"])
        sample = self.call("GET", f"/api/profiles/{_SAMPLE}")
        self.assertEqual((sample["is_sample"], sample["friend_code"]), (True, "103979215105"))
        self.refused("GET", "/api/profiles/5", 404, "not_found")

    def test_edit_stores_and_clears_only_what_was_sent(self) -> None:
        self.claim("4", "YFEP", "42")
        edited = self.call("PATCH", "/api/profiles/42", json={"nick": "Marth", "lastname": "a b"})
        self.assertEqual((edited["nick"], edited["lastname"]), ("Marth", "a b"))
        self.assertEqual(edited["uniquenick"], "fe42")
        cleared = self.call("PATCH", "/api/profiles/42", json={"nick": "", "uniquenick": ""})
        self.assertEqual(
            (cleared["nick"], cleared["uniquenick"], cleared["lastname"]), ("", "", "a b")
        )
        self.claim("4", "YFEP", "42")
        self.assertEqual(self.call("GET", "/api/profiles/42")["uniquenick"], "fe42")
        self.call("PATCH", "/api/profiles/42", json={"uniquenick": "u" * 64})

    def test_edit_rejects_bad_fields(self) -> None:
        self.claim("4", "YFEP", "42")
        bad = (
            {"email": "a@b"},
            {"nick": "a\\b"},
            {"nick": "ñ"},
            {"nick": "a\n"},
            {"nick": None},
            {"nick": 3},
            {"nick": "x" * 33},
            {"uniquenick": "x" * 65},
        )
        for body in bad:
            with self.subTest(body=body):
                self.refused("PATCH", "/api/profiles/42", 422, "invalid", json=body)
        self.refused("PATCH", "/api/profiles/5", 404, "not_found", json={"nick": "a"})
        message = self.refused(
            "PATCH", "/api/profiles/42", 422, "invalid", content=b"{", headers=_JSON
        )
        self.assertEqual(message, "The body is not valid JSON.")

    def test_delete_and_sample_protection(self) -> None:
        self.claim("4", "YFEP", "42")
        self.call("DELETE", "/api/profiles/42", 204)
        self.refused("DELETE", "/api/profiles/42", 404, "not_found")
        sample = f"/api/profiles/{_SAMPLE}"
        self.refused("DELETE", sample, 409, "sample_profile")
        self.refused("PATCH", sample, 409, "sample_profile", json={"nick": "a"})
        self.assertEqual(self.call("GET", sample)["nick"], "")


class FriendTests(_ApiTest):
    def setUp(self) -> None:
        super().setUp()
        self.claim("4", "YFEP", "42")
        self.claim("5", "YFEP", "7")
        self.claim("6", "YDQP", "8")
        self.players.set_account_label("5", "Bo")

    def add(self, friend: str, status: int = 201) -> Any:
        return self.call("POST", "/api/profiles/42/friends", status, json={"friend": friend})

    def test_add_by_id_and_by_code_then_remove(self) -> None:
        added = self.add("7")
        self.assertEqual(
            added,
            {
                "profileid": "7",
                "known": True,
                "uniquenick": "fe7",
                "friend_code": friend_code(7, "YFEE"),
                "account_label": "Bo",
            },
        )
        code = friend_code(1234, "YFEE")
        unknown = self.add(f"{code[:4]}-{code[4:8]} {code[8:]}")
        self.assertEqual(
            (unknown["profileid"], unknown["known"], unknown["friend_code"]),
            ("1234", False, code),
        )
        listed = self.call("GET", "/api/profiles/42/friends")
        self.assertEqual([item["profileid"] for item in listed], ["7", "1234"])
        self.call("DELETE", "/api/profiles/42/friends/7", 204)
        self.call("DELETE", "/api/profiles/42/friends/7", 204)
        self.call("DELETE", "/api/profiles/42/friends/abc", 204)
        self.assertEqual(len(self.call("GET", "/api/profiles/42/friends")), 1)

    def test_refusals(self) -> None:
        path = "/api/profiles/42/friends"
        code = friend_code(7, "YFEE")
        wrong = f"{int(code) + (1 << 32):012d}"
        for friend in (wrong, "42", friend_code(42, "YFEE"), "0", "abc", ""):
            with self.subTest(friend=friend):
                self.refused("POST", path, 422, "invalid", json={"friend": friend})
        self.refused("POST", path, 409, "other_game", json={"friend": "8"})
        self.refused("POST", path, 422, "invalid", json={})
        missing = "/api/profiles/5/friends"
        self.refused("GET", missing, 404, "not_found")
        self.refused("POST", missing, 404, "not_found", json={"friend": "7"})
        self.refused("DELETE", f"{missing}/7", 404, "not_found")
        self.assertEqual(self.call("GET", path), [])


class ClockAndServerTests(_ApiTest):
    def test_server_overview(self) -> None:
        body = self.call("GET", "/api/server")
        self.assertEqual(body["started_at"], "2027-01-15T08:00:00Z")
        self.assertEqual((body["answer_ip"], body["bind_host"]), ("10.64.0.1", "127.0.0.1"))
        self.assertFalse(body["ssl_running"])
        self.assertEqual(
            body["ports"][1], {"name": "ssl", "protocol": "tcp", "port": 443, "open": False}
        )
        self.assertNotIn("games", body)
        self.assertEqual(sorted(body["counts"]), ["accounts", "friends", "profiles", "records"])
        self.assertEqual(body["counts"]["accounts"], 1)
        self.assertEqual(body["clock"]["offset_seconds"], 0)

    def test_the_clock_moves_the_weeks_and_the_nas_date(self) -> None:
        clock = self.call("PUT", "/api/server/clock", json={"server_time": "2010-07-23T09:00:00Z"})
        self.assertLess(clock["offset_seconds"], 0)
        self.assertTrue(clock["server_time"].startswith(("2010-07-23T09:00", "2010-07-23T08:59")))
        current = self.call("GET", "/api/dragon-quest/weeks/current")
        self.assertEqual(current["index"], 1)
        self.assertEqual(current["starts_at"], "2010-07-23T08:00:00Z")
        self.assertEqual(current["ends_at"], "2010-07-30T08:00:00Z")
        nas = NasService(SessionStore(), self.players, "dls1.nintendowifi.net", self.clock.now)
        _status, reply = nas.handle("/ac", {"action": "SVCLOC", "svc": "9000"})
        self.assertTrue(parse_form(reply)["datetime"].startswith("20100723"), reply)
        reset = self.call("DELETE", "/api/server/clock")
        self.assertEqual(reset["offset_seconds"], 0)
        self.assertEqual(
            datetime.fromisoformat(reset["server_time"]).year,
            datetime.fromisoformat(reset["real_time"]).year,
        )

    def test_clock_limits(self) -> None:
        for value in ("2000-01-01T00:00:00Z", "2099-12-31T23:59:59Z"):
            self.call("PUT", "/api/server/clock", json={"server_time": value})
        rejected: tuple[object, ...] = (
            "1999-12-31T23:59:59Z",
            "2100-01-01T00:00:00Z",
            "2010-01-01T00:00:00",
            "tomorrow",
            1_000_000_000,
            "1800000000",
            "1800000000.5",
            "+1800000000",
            "-1800000000",
            " 1800000000",
        )
        for bad in rejected:
            with self.subTest(value=bad):
                self.refused("PUT", "/api/server/clock", 422, "invalid", json={"server_time": bad})


class ShapeTests(_ApiTest):
    def test_unknown_paths_and_methods(self) -> None:
        missing = ("/api", "/api/", "/api/nothing", "/api/accounts", "/api/accounts/", "/api/docs")
        for path in (*missing, "/api/openapi.json"):
            with self.subTest(path=path):
                self.refused("GET", path, 404, "not_found")
                self.refused("POST", path, 404, "not_found")
        self.refused("PUT", "/api/games", 405, "invalid")
        self.refused("POST", "/api/accounts/4", 405, "invalid")
        self.refused("POST", "/somewhere", 405, "invalid")

    def test_a_body_that_cannot_be_read_is_invalid(self) -> None:
        for body in (b'{"label": "\xff"}', b"[" * 100_000):
            with self.subTest(body=body[:12]):
                self.refused(
                    "PATCH", "/api/accounts/4", 422, "invalid", content=body, headers=_JSON
                )

    def test_an_unexpected_failure_says_nothing_about_itself(self) -> None:
        boom = RuntimeError("secret 12345")
        with mock.patch.object(self.players, "profiles_page", side_effect=boom):
            with self.assertLogs("server.admin.errors", "ERROR") as logs:
                message = self.refused("GET", "/api/games/fe11/profiles", 500, "internal")
        self.assertNotIn("secret", message)
        self.assertNotIn("secret", "".join(logs.output))


class LocalOnlyTests(_ApiTest):
    def test_only_local_host_names_are_answered(self) -> None:
        for host in ("localhost", "LocalHost:1", "127.0.0.1:8080", "[::1]", "[::1]:5173"):
            with self.subTest(host=host):
                self.call("GET", "/api/games", headers={"Host": host})
        for host in (
            "evil.example",
            "localhost.evil.example",
            "127.0.0.1.nip.io",
            "192.168.1.2:8080",
            "localhost:80@evil",
            "::1",
            "",
        ):
            with self.subTest(host=host):
                for path in ("/api/games", "/", "/api/nothing"):
                    self.refused("GET", path, 403, "forbidden_host", headers={"Host": host})

    def test_writes_need_a_local_origin_and_json(self) -> None:
        path = "/api/server/clock"
        for origin in ("http://localhost:5173", "http://127.0.0.1:8080", "http://[::1]:8080"):
            self.call("DELETE", path, headers={"Origin": origin})
        for origin in ("http://evil.example", "null", "http://localhost.evil.example"):
            with self.subTest(origin=origin):
                self.refused("DELETE", path, 403, "forbidden_host", headers={"Origin": origin})
        self.call("GET", path, headers={"Origin": "http://evil.example"})
        self.call("DELETE", path, headers={"Content-Type": "Application/JSON; charset=utf-8"})
        for media in ("text/plain", "application/x-www-form-urlencoded", ""):
            with self.subTest(media=media):
                self.refused("DELETE", path, 415, "invalid", headers={"Content-Type": media})
        response = self.client.delete(path)
        self.assertEqual(response.status_code, 415)
        self.assertNotIn("access-control-allow-origin", response.headers)


class StaticTests(_ApiTest):
    def build(self) -> None:
        (self.web / "assets").mkdir(parents=True)
        (self.web / "index.html").write_text("<p>page</p>", encoding="utf-8")
        (self.web / "assets" / "app-1a2b.js").write_text("run()", encoding="utf-8")
        (self.web / "icon.svg").write_text("<svg/>", encoding="utf-8")
        (self.root / "secret.txt").write_text("secret", encoding="utf-8")
        (self.web / "link.txt").symlink_to(self.root / "secret.txt")

    def test_a_missing_build_says_how_to_make_it(self) -> None:
        response = self.client.get("/")
        self.assertEqual(response.status_code, 503)
        self.assertTrue(response.headers["content-type"].startswith("text/plain"))
        self.assertIn("npm run build", response.text)

    def test_files_and_the_fallback(self) -> None:
        self.build()
        for path in ("/", "/index.html", "/profiles/42", "/assets/gone.js", "/apis"):
            with self.subTest(path=path):
                response = self.client.get(path)
                self.assertEqual(response.text, "<p>page</p>")
                self.assertEqual(response.headers["cache-control"], "no-cache")
                self.assertIn("frame-ancestors 'none'", response.headers["content-security-policy"])
        asset = self.client.get("/assets/app-1a2b.js")
        self.assertEqual(asset.text, "run()")
        self.assertIn("immutable", asset.headers["cache-control"])
        self.assertEqual(self.client.get("/icon.svg").headers["cache-control"], "no-cache")
        self.assertEqual(self.client.head("/").status_code, 200)

    def test_nothing_outside_the_build_is_served(self) -> None:
        self.build()
        for path in (
            "/../secret.txt",
            "/%2e%2e/secret.txt",
            "/assets/%2e%2e/%2e%2e/secret.txt",
            "/..%2fsecret.txt",
            f"/%2f{str(self.root).lstrip('/')}/secret.txt",
            "/link.txt",
            "/%00",
            "/" + "a" * 5000,
        ):
            with self.subTest(path=path[:40]):
                response = self.client.get(path)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.text, "<p>page</p>")


if __name__ == "__main__":
    unittest.main()
