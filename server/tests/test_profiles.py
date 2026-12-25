"""Profile id and nick chosen for one login."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from server.db.repository import PlayerStore
from server.games import load_games
from server.services.account.profiles import ProfileDirectory

_USER = "900000002"
_OTHER = "900000003"
_GSBRCD = "YDQE2ml3d1m"


class ProfileDirectoryTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.store = PlayerStore(Path(tmp.name) / "nds.sqlite")
        self.addCleanup(self.store.close)
        self.profiles = ProfileDirectory(self.store, load_games())

    def test_a_new_profile_is_stored_and_returned(self) -> None:
        profile = self.profiles.resolve(_USER, "YFEE", "")
        self.assertTrue(profile.profileid.isdigit())
        self.assertEqual(profile.uniquenick, f"fe{profile.profileid}")
        self.assertEqual(self.store.profile_for(_USER, "YFEE"), profile)

    def test_the_saved_id_comes_back(self) -> None:
        profile = self.profiles.resolve(_USER, "YFEE", "42")
        self.assertEqual(profile.profileid, "42")
        self.assertEqual(self.profiles.resolve(_USER, "YFEE", "42"), profile)

    def test_the_account_number_is_not_used_as_a_profile_id(self) -> None:
        profile = self.profiles.resolve("3213702132725", "ACBP", "")
        self.assertNotEqual(profile.profileid, "3213702132725")
        self.assertTrue(1 <= int(profile.profileid) <= 0x7FFFFFFF)

    def test_an_id_taken_by_another_profile_stays_there(self) -> None:
        self.profiles.resolve(_USER, "YFEE", "42")
        with self.assertLogs("server.db.repository", "WARNING"):
            other = self.profiles.resolve(_OTHER, "YFEE", "42")
        self.assertNotEqual(other.profileid, "42")
        with self.assertLogs("server.db.repository", "WARNING"):
            again = self.profiles.resolve(_OTHER, "YFEE", "42")
        self.assertEqual(again, other)
        owner = self.store.profile_by_id("42")
        assert owner is not None
        self.assertEqual(owner.userid, _USER)

    def test_a_blank_or_out_of_range_request_keeps_the_id(self) -> None:
        self.profiles.resolve(_USER, "YFEE", "42")
        for requested in ("", "0", "2147483648", "abc"):
            with self.subTest(requested=requested):
                profile = self.profiles.resolve(_USER, "YFEE", requested)
                self.assertEqual(profile.profileid, "42")

    def test_an_out_of_range_id_on_a_new_profile_gets_a_free_one(self) -> None:
        profile = self.profiles.resolve(_USER, "YFEE", "2147483648")
        self.assertTrue(1 <= int(profile.profileid) <= 0x7FFFFFFF)

    def test_a_moved_id_carries_records_buddies_and_the_nick(self) -> None:
        self.profiles.resolve(_USER, "YFEP", "42")
        self.profiles.resolve(_OTHER, "YFEP", "7")
        self.store.add_buddy("42", "7")
        self.store.add_buddy("7", "42")
        self.store.put_record("YFEP", "loan_unit", "42", "0", "Abel", b"unit")
        self.store.update_profile("42", {"lastname": "kept"})
        moved = self.profiles.resolve(_USER, "YFEP", "99")
        self.assertEqual((moved.profileid, moved.uniquenick), ("99", "fe99"))
        self.assertEqual(moved.lastname, "kept")
        self.assertEqual(self.store.profile_by_id("99"), moved)
        self.assertIsNone(self.store.profile_by_id("42"))
        self.assertIsNotNone(self.store.get_record("YFEP", "loan_unit", "99", "0"))
        self.assertEqual(self.store.list_buddies("99"), ["7"])
        self.assertEqual(self.store.list_buddies("7"), ["99"])

    def test_the_gsbrcd_nick_for_a_game_without_its_own(self) -> None:
        profile = self.profiles.resolve(_USER, "YDQE", "42", _GSBRCD)
        self.assertEqual(profile.uniquenick, "000qq9q82" + _GSBRCD)
        self.assertEqual(self.store.profile_by_id("42"), profile)

    def test_a_long_gsbrcd_nick_is_not_cut_to_the_key_length(self) -> None:
        profile = self.profiles.resolve(_USER, "YDQE", "42", "x" * 80)
        self.assertEqual(len(profile.uniquenick), 64)

    def test_a_blank_gsbrcd_leaves_the_nick_blank(self) -> None:
        self.assertEqual(self.profiles.resolve(_USER, "YDQE", "42").uniquenick, "")

    def test_another_games_nick_is_replaced(self) -> None:
        self.profiles.resolve(_USER, "ACBP", "42")
        for stale in ("fe42", "fe8"):
            with self.subTest(stale=stale):
                self.store.update_profile("42", {"uniquenick": stale})
                profile = self.profiles.resolve(_USER, "ACBP", "42", _GSBRCD)
                self.assertTrue(profile.uniquenick.endswith(_GSBRCD))

    def test_the_players_own_nick_is_kept(self) -> None:
        for gamecd, profileid in (("YFEE", "42"), ("YDQE", "43")):
            with self.subTest(gamecd=gamecd):
                self.profiles.resolve(_USER, gamecd, profileid, _GSBRCD)
                self.store.update_profile(profileid, {"uniquenick": "marth"})
                profile = self.profiles.resolve(_USER, gamecd, profileid, _GSBRCD)
                self.assertEqual(profile.uniquenick, "marth")

    def test_a_userid_that_is_not_a_number_stores_nothing(self) -> None:
        profile = self.profiles.resolve("guest", "YFEE", "0042", _GSBRCD)
        self.assertEqual((profile.profileid, profile.uniquenick), ("42", "fe42"))
        self.assertIsNone(self.store.profile_by_id("42"))
        blank = self.profiles.resolve("guest", "YFEE", "")
        self.assertEqual((blank.profileid, blank.uniquenick), ("", ""))


if __name__ == "__main__":
    unittest.main()
