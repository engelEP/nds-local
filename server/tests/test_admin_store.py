"""Overviews, edits, deletes, and settings of the player store."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from server.db.repository import PlayerStore, ProfilePage, StoreCounts
from server.games import Game, GameRegistry, load_games
from server.services.account.profiles import ProfileDirectory

_GAMES = load_games()
_SAMPLE = "900000001"


class _StoreTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "nds.sqlite"
        self.store = PlayerStore(self.path)
        self.addCleanup(self.store.close)

    def claim(self, userid: str, gamecd: str, profileid: str) -> str:
        return ProfileDirectory(self.store, _GAMES).resolve(userid, gamecd, profileid).profileid

    def rows(self, query: str) -> list[tuple[object, ...]]:
        connection = sqlite3.connect(self.path)
        try:
            return connection.execute(query).fetchall()
        finally:
            connection.close()


class OverviewTests(_StoreTest):
    def test_accounts_carry_their_profiles_and_counts(self) -> None:
        self.claim("4", "YFEP", "42")
        self.claim("4", "ACBP", "77")
        self.claim("5", "YFEP", "7")
        empty = self.store.create_account()
        # A friend of another game is stored but not listed. An unknown id is listed.
        self.store.add_buddy("42", "500")
        self.store.add_buddy("42", "7")
        self.store.add_buddy("500", "42")
        self.store.add_buddy("42", "600")
        self.claim("6", "ACBP", "600")
        self.store.put_record("YFEP", "loan_unit", "42", "0", "", b"a")
        self.store.put_record("YFEP", "loan_unit", "42", "1", "", b"b")

        found = {userid: self.store.account(userid) for userid in ("4", "5", "6", empty)}
        accounts = {userid: account for userid, account in found.items() if account}
        self.assertEqual(sorted(accounts), sorted(found))
        self.assertEqual(accounts[empty].profiles, ())
        self.assertEqual(accounts["4"].label, "")
        self.assertGreater(accounts["4"].created_at, 0)
        portrait, emblem = accounts["4"].profiles
        self.assertEqual((portrait.profile.profileid, portrait.friend_count), ("77", 0))
        self.assertEqual((emblem.friend_count, emblem.record_count), (2, 2))
        self.assertEqual(emblem.friend_count, len(self.store.list_buddies("42")))
        self.assertGreater(emblem.updated_at, 0)
        self.assertEqual(emblem.account_created_at, accounts["4"].created_at)
        self.assertEqual(emblem.profile, self.store.profile_by_id("42"))
        self.assertEqual(self.store.profile_summary("42"), emblem)
        self.assertEqual(self.store.counts(), StoreCounts(5, 5, 3, 4))

    def test_profile_pages_are_newest_first_and_counted_on_their_own(self) -> None:
        with mock.patch("time.time", return_value=1_000):
            self.claim("4", "YFEP", "42")
            self.claim("5", "YFEP", "7")
        with mock.patch("time.time", return_value=2_000):
            self.claim("3", "YFEP", "9")
        self.store.add_buddy("7", "42")
        self.store.put_record("YFEP", "loan_unit", "7", "0", "", b"a")
        self.store.set_account_label("5", "Bo")

        def ids(page: ProfilePage) -> list[str]:
            return [item.profile.profileid for item in page.profiles]

        first = self.store.profiles_page(1, None, _SAMPLE, ("YFE",))
        self.assertEqual((ids(first), first.more, first.total), (["9"], True, 4))
        rest = self.store.profiles_page(2, (2_000, 9), _SAMPLE, ("YFE",))
        self.assertEqual((ids(rest), rest.more), (["42", "7"], True))
        seven = rest.profiles[1]
        self.assertEqual(
            (seven.friend_count, seven.record_count, seven.account_label), (1, 1, "Bo")
        )
        last = self.store.profiles_page(2, (1_000, 7), _SAMPLE, ("YFE",))
        self.assertEqual((ids(last), last.more), ([_SAMPLE], False))
        self.assertEqual(self.store.profile_counts(), {"YFEP": 4})

    def test_game_codes_are_picked_as_the_registry_picks_them(self) -> None:
        codes = [
            "YFEP",
            "yfep",
            "Yfep",
            "YFE",
            "YF",
            "",
            "%",
            "_",
            "YF%",
            "YF_",
            "%FEP",
            "_FEP",
            "A%B",
            "AxB",
            "A_B",
            "A\\B",
            "a_b",
            "ÿFEP",
            "YFE\x00",
            "YF\x00E",
            "YDQE",
            "YDQZ",
        ]
        with sqlite3.connect(self.path) as connection:
            for number, code in enumerate(codes, 1):
                connection.execute(
                    "INSERT INTO accounts (userid, created_at) VALUES (?, 0)", (number,)
                )
                connection.execute(
                    "INSERT INTO profiles (profileid, userid, gamecd, updated_at) "
                    "VALUES (?, ?, ?, 0)",
                    (number, number, code),
                )
        connection.close()
        stored = {int(_SAMPLE): "YFEP", **dict(enumerate(codes, 1))}
        registries = {
            "loaded": _GAMES,
            "literal": GameRegistry(
                [
                    Game(id="a", code_prefixes=("YF%", "A_", "%")),
                    Game(id="b", code_prefixes=("_", "A%", "yf", "A\\")),
                    # Overlaps with both, and with itself.
                    Game(id="c", code_prefixes=("YF", "A", "Y")),
                    Game(code_prefixes=("YD",)),
                    Game(id="d"),
                ]
            ),
            "everything": GameRegistry([Game(id="a", code_prefixes=("",)), Game(id="b")]),
            "nothing": GameRegistry([]),
        }
        for name, games in registries.items():
            for game in (None, *games.games):
                with self.subTest(registry=name, game=None if game is None else game.id):
                    prefixes, excluded = games.code_selection(game)
                    page = self.store.profiles_page(100, None, _SAMPLE, prefixes, excluded)
                    expected = {
                        number
                        for number, code in stored.items()
                        if games.for_code(code) == game
                    }
                    found = {int(item.profile.profileid) for item in page.profiles}
                    self.assertEqual(found, expected)
                    self.assertEqual(page.total, len(expected))

    def test_a_label_is_kept(self) -> None:
        self.assertTrue(self.store.set_account_label(_SAMPLE, "Sample"))
        self.store.close()
        reopened = PlayerStore(self.path)
        self.addCleanup(reopened.close)
        account = reopened.account(_SAMPLE)
        assert account is not None
        self.assertEqual(account.label, "Sample")

    def test_missing_and_unusable_ids(self) -> None:
        for bad in ("123", "", "\u00b2", "9" * 20):
            with self.subTest(bad=bad):
                self.assertIsNone(self.store.account(bad))
                self.assertIsNone(self.store.profile_summary(bad))
                self.assertFalse(self.store.set_account_label(bad, "x"))
                self.assertFalse(self.store.edit_profile(bad, {"nick": "x"}))
                self.assertFalse(self.store.delete_profile(bad))
                self.assertFalse(self.store.delete_account(bad))


class EditTests(_StoreTest):
    def test_an_edit_stores_blanks_and_an_update_does_not(self) -> None:
        self.claim("4", "YFEP", "42")
        self.assertTrue(self.store.edit_profile("42", {"nick": "Marth", "firstname": "Prince"}))
        self.store.update_profile("42", {"nick": "", "firstname": ""})
        kept = self.store.profile_by_id("42")
        assert kept is not None
        self.assertEqual((kept.nick, kept.firstname), ("Marth", "Prince"))
        self.assertTrue(self.store.edit_profile("42", {"nick": "", "uniquenick": ""}))
        cleared = self.store.profile_by_id("42")
        assert cleared is not None
        self.assertEqual((cleared.nick, cleared.uniquenick, cleared.firstname), ("", "", "Prince"))
        # The next login assigns a cleared uniquenick again.
        self.claim("4", "YFEP", "42")
        again = self.store.profile_by_id("42")
        assert again is not None
        self.assertEqual(again.uniquenick, "fe42")


class DeleteTests(_StoreTest):
    def _populate(self) -> None:
        self.claim("4", "YFEP", "42")
        self.claim("4", "ACBP", "77")
        self.claim("5", "YFEP", "7")
        for owner, friend in (("42", "7"), ("7", "42"), ("77", "7"), ("7", _SAMPLE)):
            self.store.add_buddy(owner, friend)
        for owner in ("42", "77", "7"):
            self.store.put_record("YFEP", "loan_unit", owner, "0", "", b"unit")

    def assert_no_orphans(self) -> None:
        self.assertEqual(self.rows("PRAGMA foreign_key_check"), [])
        self.assertEqual(
            self.rows(
                "SELECT * FROM records WHERE owner_profileid NOT IN "
                "(SELECT profileid FROM profiles)"
            ),
            [],
        )

    def test_deleting_a_profile_removes_its_records_and_links(self) -> None:
        self._populate()
        self.assertTrue(self.store.delete_profile("42"))
        self.assertFalse(self.store.delete_profile("42"))
        self.assertIsNone(self.store.profile_by_id("42"))
        self.assertIsNotNone(self.store.account("4"))
        self.assertEqual(self.store.list_buddies("7"), [_SAMPLE])
        self.assertEqual(
            self.rows("SELECT * FROM buddies WHERE 42 IN (owner_profileid, friend_profileid)"), []
        )
        self.assert_no_orphans()

    def test_deleting_an_account_removes_every_profile(self) -> None:
        self._populate()
        self.assertTrue(self.store.delete_account("4"))
        self.assertFalse(self.store.delete_account("4"))
        self.assertIsNone(self.store.account("4"))
        self.assertEqual(
            self.rows("SELECT owner_profileid, friend_profileid FROM buddies"),
            [(7, int(_SAMPLE))],
        )
        # Sample: four loan units. Profile 7: one.
        self.assertEqual(self.store.counts(), StoreCounts(2, 2, 2, 1))
        self.assert_no_orphans()

    def test_a_deleted_userid_is_not_given_to_a_new_console(self) -> None:
        first = self.store.create_account()
        second = self.store.create_account()
        self.store.delete_account(second)
        self.store.delete_account(first)
        self.store.close()
        reopened = PlayerStore(self.path)
        self.addCleanup(reopened.close)
        self.assertEqual(reopened.create_account(), str(int(second) + 1))


class SettingTests(_StoreTest):
    def test_a_setting_is_written_replaced_and_deleted(self) -> None:
        self.assertIsNone(self.store.get_setting("colour"))
        self.store.set_setting("colour", "red")
        self.store.set_setting("colour", "blue")
        self.assertEqual(self.store.get_setting("colour"), "blue")
        self.store.delete_setting("colour")
        self.store.delete_setting("colour")
        self.assertIsNone(self.store.get_setting("colour"))


if __name__ == "__main__":
    unittest.main()
