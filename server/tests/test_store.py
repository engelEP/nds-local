"""Accounts, profiles, and player records."""

from __future__ import annotations

import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from server import seed
from server.config import ServerConfig
from server.db.repository import PlayerStore
from server.db.session import NoRevision, downgrade_database, to_database_url
from server.games import load_games
from server.services.account.profiles import ProfileDirectory

_GAMES = load_games()
_ROOT = Path(__file__).resolve().parents[2]


def _claim(store: PlayerStore, userid: str, gamecd: str, profileid: str) -> str:
    """The profile id a login of this game ends up with."""
    return ProfileDirectory(store, _GAMES).resolve(userid, gamecd, profileid).profileid


class LayeringTests(unittest.TestCase):
    def test_the_database_layer_imports_no_game_or_service(self) -> None:
        code = (
            "import importlib, pkgutil, sys, server.db\n"
            "for found in pkgutil.walk_packages(server.db.__path__, 'server.db.'):\n"
            "    importlib.import_module(found.name)\n"
            "assert 'server.db.repository' in sys.modules\n"
            "print([name for name in sys.modules\n"
            "       if name.startswith(('server.games', 'server.services'))])\n"
        )
        done = subprocess.run(
            [sys.executable, "-c", code],
            cwd=_ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(done.stdout.strip(), "[]")


class AccountTests(unittest.TestCase):
    def test_userids_continue_after_the_file_is_reopened(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nds.sqlite"
            first = PlayerStore(path)
            opened = first.create_account()
            first.close()
            second = PlayerStore(path)
            try:
                continued = second.create_account()
            finally:
                second.close()
        self.assertEqual(opened, "900000002")
        self.assertEqual(continued, "900000003")

    def test_a_userid_at_the_column_limit_does_not_stop_new_accounts(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nds.sqlite"
            first = PlayerStore(path)
            _claim(first, str(2**63 - 1), "YFEE", "")
            opened = first.create_account()
            first.close()
            second = PlayerStore(path)
            try:
                continued = [second.create_account(), second.create_account()]
            finally:
                second.close()
        self.assertEqual(opened, "900000002")
        self.assertEqual(continued, ["900000003", "900000004"])


class ProfileTests(unittest.TestCase):
    def test_profile_survives_reopening_the_file(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nds.sqlite"
            store = PlayerStore(path)
            kept = _claim(store, "4", "YFEE", "42")
            store.update_profile("42", {"lastname": "000000000YFEE2ml3d1m", "partnerid": "11"})
            store.close()
            reopened = PlayerStore(path)
            try:
                profile = reopened.profile_for("4", "YFEE")
            finally:
                reopened.close()
        self.assertEqual(kept, "42")
        self.assertIsNotNone(profile)
        assert profile is not None
        self.assertEqual(profile.profileid, "42")
        self.assertEqual(profile.lastname, "000000000YFEE2ml3d1m")
        self.assertEqual(profile.partnerid, "11")

    def test_a_taken_profile_id_is_not_given_to_another_account(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = PlayerStore(Path(tmp) / "nds.sqlite")
            try:
                _claim(store, "4", "YFEE", "42")
                store.update_profile("42", {"uniquenick": "marth"})
                other = _claim(store, "5", "YFEE", "42")
                _claim(store, "4", "YFEE", "42")
                owner = store.profile_by_id("42")
                moved = store.profile_for("5", "YFEE")
            finally:
                store.close()
        self.assertNotEqual(other, "42")
        assert owner is not None
        self.assertEqual(owner.userid, "4")
        self.assertEqual(owner.uniquenick, "marth")
        assert moved is not None
        self.assertEqual(moved.profileid, other)

    def test_another_game_gets_its_own_profile_id(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = PlayerStore(Path(tmp) / "nds.sqlite")
            try:
                _claim(store, "3213702132725", "YFEP", "818351861")
                first = _claim(store, "3213702132725", "ACBP", "")
                second = _claim(store, "3213702132725", "ACBP", "")
                kept = store.profile_for("3213702132725", "YFEP")
                portrait = store.profile_for("3213702132725", "ACBP")
            finally:
                store.close()
        self.assertNotEqual(first, "818351861")
        self.assertNotEqual(first, "3213702132725")
        self.assertEqual(second, first)
        assert kept is not None and portrait is not None
        self.assertEqual(kept.profileid, "818351861")
        self.assertEqual(portrait.profileid, first)

    def test_a_profile_id_taken_by_another_game_stays_there(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = PlayerStore(Path(tmp) / "nds.sqlite")
            try:
                _claim(store, "4", "YFEP", "818351861")
                other = _claim(store, "4", "ACBP", "818351861")
                again = _claim(store, "4", "ACBP", "818351861")
                owner = store.profile_by_id("818351861")
            finally:
                store.close()
        self.assertNotEqual(other, "818351861")
        self.assertEqual(again, other)
        assert owner is not None
        self.assertEqual(owner.gamecd, "YFEP")

    def test_moving_a_profile_id_keeps_its_friends_and_records(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = PlayerStore(Path(tmp) / "nds.sqlite")
            try:
                _claim(store, "4", "YFEP", "42")
                _claim(store, "5", "YFEP", "7")
                store.add_buddy("42", "7")
                store.add_buddy("7", "42")
                store.put_record("YFEP", "loan_unit", "42", "0", "Abel", b"unit")
                moved = _claim(store, "4", "YFEP", "99")
                profile = store.profile_by_id("99")
                record = store.get_record("YFEP", "loan_unit", "99", "0")
                friends = store.list_buddies("99")
                left = store.list_buddies("42")
                inbound = store.list_buddies("7")
            finally:
                store.close()
        self.assertEqual(moved, "99")
        assert profile is not None
        self.assertEqual(profile.uniquenick, "fe99")
        assert record is not None
        self.assertEqual(record.payload, b"unit")
        self.assertEqual(friends, ["7"])
        self.assertEqual(inbound, ["99"])
        self.assertEqual(left, [])

    def test_a_friend_from_another_game_is_left_out(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = PlayerStore(Path(tmp) / "nds.sqlite")
            try:
                _claim(store, "4", "YFEP", "42")
                _claim(store, "4", "ACBP", "77")
                _claim(store, "5", "YFEP", "7")
                refused = store.add_buddy("42", "77")
                store.add_buddy("42", "7")
                store.add_buddy("42", "900000001")
                friends = store.list_buddies("42")
            finally:
                store.close()
        self.assertFalse(refused)
        self.assertEqual(friends, ["7", "900000001"])

    def test_a_profile_keeps_only_its_games_nick(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = PlayerStore(Path(tmp) / "nds.sqlite")
            try:
                _claim(store, "4", "YFEP", "42")
                _claim(store, "4", "ACBP", "77")
                store.update_profile("77", {"uniquenick": "fe77"})
                _claim(store, "4", "ACBP", "77")
                emblem = store.profile_for("4", "YFEP")
                portrait = store.profile_for("4", "ACBP")
            finally:
                store.close()
        assert emblem is not None and portrait is not None
        self.assertEqual(emblem.uniquenick, "fe42")
        self.assertEqual(portrait.uniquenick, "")

    def test_moving_to_an_id_a_friend_list_already_has(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = PlayerStore(Path(tmp) / "nds.sqlite")
            try:
                _claim(store, "4", "YFEP", "42")
                _claim(store, "5", "YFEP", "7")
                for owner, friend in (("7", "42"), ("7", "99"), ("42", "7"), ("99", "7")):
                    store.add_buddy(owner, friend)
                store.add_buddy("42", "99")
                moved = _claim(store, "4", "YFEP", "99")
                lists = [store.list_buddies(owner) for owner in ("7", "99", "42")]
            finally:
                store.close()
        self.assertEqual(moved, "99")
        self.assertEqual(lists, [["99"], ["7"], []])

    def test_a_store_reopens_after_the_stand_in_profile_moved(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "nds.sqlite"
            store = PlayerStore(path)
            _claim(store, "900000001", "YFEP", "5")
            store.close()
            with self.assertLogs("server.seed.fe11_loan_units", "WARNING") as logs:
                reopened = PlayerStore(path)
            try:
                gone = reopened.profile_by_id("900000001")
                unit = reopened.get_record("YFEP", "loan_unit", "5", "3:0")
            finally:
                reopened.close()
        self.assertIsNone(gone)
        self.assertIsNotNone(unit)
        self.assertNotIn("900000001", "".join(logs.output))


class SeedTests(unittest.TestCase):
    def test_the_sample_ids_are_those_of_the_seeded_rows(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            store = PlayerStore(Path(tmp) / "nds.sqlite")
            try:
                profile = store.profile_by_id(seed.SAMPLE_PROFILEID)
                counts = store.counts()
            finally:
                store.close()
        assert profile is not None
        self.assertEqual(profile.userid, seed.SAMPLE_USERID)
        self.assertEqual((counts.accounts, counts.profiles), (1, 1))


class RecordTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.store = PlayerStore(Path(self._tmp.name) / "nds.sqlite")
        _claim(self.store, "4", "YFEE", "42")
        _claim(self.store, "5", "YCOE", "7")

    def tearDown(self) -> None:
        self.store.close()
        self._tmp.cleanup()

    def test_records_are_listed_read_and_deleted_per_game(self) -> None:
        self.store.put_record("YFEE", "loan_unit", "42", "0", "Abel", b"unit-a")
        self.store.put_record("YFEE", "loan_unit", "42", "1", "Cain", b"unit-b")
        self.store.put_record("YCOE", "shop_listing", "7", "0", "potion", b"shop")
        listed = self.store.list_records("YFEE", "loan_unit")
        self.assertEqual([item.label for item in listed], ["Abel", "Cain"])
        self.assertEqual(listed[0].payload, b"unit-a")
        self.assertEqual(self.store.list_records("YCOE", "loan_unit"), [])
        found = self.store.get_record("YFEE", "loan_unit", "42", "0")
        self.assertIsNotNone(found)
        assert found is not None
        self.assertEqual(found.payload, b"unit-a")
        self.store.put_record("YFEE", "loan_unit", "42", "0", "Abel", b"unit-a2")
        replaced = self.store.get_record("YFEE", "loan_unit", "42", "0")
        assert replaced is not None
        self.assertEqual(replaced.payload, b"unit-a2")
        self.assertTrue(self.store.delete_record("YFEE", "loan_unit", "42", "0"))
        self.assertIsNone(self.store.get_record("YFEE", "loan_unit", "42", "0"))
        self.assertFalse(self.store.delete_record("YFEE", "loan_unit", "42", "0"))

    def test_an_id_the_database_cannot_hold_is_not_found(self) -> None:
        for bad in ("\u00b2", "9" * 19, "9" * 20):
            with self.subTest(bad=bad):
                self.assertIsNone(self.store.profile_for(bad, "YFEE"))
                self.assertIsNone(self.store.profile_by_id(bad))
                self.assertIsNone(self.store.get_record("YFEE", "loan_unit", bad, "0"))
                self.assertFalse(self.store.delete_record("YFEE", "loan_unit", bad, "0"))
                self.assertFalse(self.store.add_buddy("42", bad))
                self.assertFalse(self.store.add_buddy(bad, "42"))
                self.store.remove_buddy("42", bad)
                self.store.remove_buddy(bad, "42")
                self.assertEqual(self.store.list_buddies(bad), [])
                self.store.update_profile(bad, {"lastname": "abel"})
                with self.assertRaisesRegex(ValueError, "owner profile id is not a number"):
                    self.store.put_record("YFEE", "loan_unit", bad, "0", "", b"unit")
                unstored = self.store.claim_profile(bad, "YFEE", "", lambda _p, _c, nick: nick)
                self.assertEqual((unstored.userid, unstored.profileid), (bad, ""))
                asked = self.store.claim_profile("6", "YFEE", bad, lambda _p, _c, nick: nick)
                self.assertNotEqual(asked.profileid, bad)

    def test_a_profile_cannot_befriend_itself_under_another_spelling(self) -> None:
        self.assertFalse(self.store.add_buddy("42", "042"))

    def test_the_mock_profile_offers_four_loan_units(self) -> None:
        fresh = PlayerStore(Path(self._tmp.name) / "catalog.sqlite")
        try:
            _claim(fresh, "4", "YFEP", "42")
            fresh.put_record("YFEP", "loan_unit", "42", "0", "Abel", b"unit-a")
            unit = fresh.get_record("YFEP", "loan_unit", "900000001", "3:0")
            kept = fresh.get_record("YFEP", "loan_unit", "42", "0")
            profile = fresh.profile_for("900000001", "YFEP")
            buddies = fresh.list_buddies("900000001")
        finally:
            fresh.close()
        self.assertIsNotNone(profile)
        assert profile is not None
        self.assertEqual(profile.profileid, "900000001")
        self.assertEqual(profile.nick, "")
        self.assertIsNotNone(unit)
        assert unit is not None
        text = unit.payload.decode("latin1")
        for key in ("rental00", "rental01", "rental02", "rental03"):
            self.assertIn(f"\\{key}\\", text)
        self.assertNotIn("\\rental04\\", text)
        assert kept is not None
        self.assertEqual(kept.payload, b"unit-a")
        self.assertEqual(buddies, [])

    def test_oversized_payload_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            self.store.put_record("YFEE", "loan_unit", "42", "0", "Abel", b"x" * (256 * 1024 + 1))

    def test_an_existing_file_is_stamped_and_keeps_its_rows(self) -> None:
        path = Path(self._tmp.name) / "legacy.sqlite"
        connection = sqlite3.connect(path)
        connection.executescript(
            """
            CREATE TABLE accounts (
                userid INTEGER PRIMARY KEY,
                created_at INTEGER NOT NULL
            );
            CREATE TABLE profiles (
                profileid INTEGER PRIMARY KEY,
                userid INTEGER NOT NULL REFERENCES accounts(userid),
                gamecd TEXT NOT NULL,
                uniquenick TEXT NOT NULL DEFAULT '',
                lastname TEXT NOT NULL DEFAULT '',
                firstname TEXT NOT NULL DEFAULT '',
                nick TEXT NOT NULL DEFAULT '',
                email TEXT NOT NULL DEFAULT '',
                partnerid TEXT NOT NULL DEFAULT '',
                updated_at INTEGER NOT NULL,
                UNIQUE (userid, gamecd)
            );
            CREATE TABLE records (
                id INTEGER PRIMARY KEY,
                gamecd TEXT NOT NULL,
                kind TEXT NOT NULL,
                owner_profileid INTEGER NOT NULL REFERENCES profiles(profileid)
                    ON UPDATE CASCADE,
                slot TEXT NOT NULL DEFAULT '',
                label TEXT NOT NULL DEFAULT '',
                payload BLOB NOT NULL,
                created_at INTEGER NOT NULL,
                updated_at INTEGER NOT NULL,
                UNIQUE (gamecd, kind, owner_profileid, slot)
            );
            CREATE TABLE buddies (
                owner_profileid INTEGER NOT NULL,
                friend_profileid INTEGER NOT NULL,
                PRIMARY KEY (owner_profileid, friend_profileid)
            );
            INSERT INTO accounts (userid, created_at) VALUES (4, 10);
            INSERT INTO profiles (
                profileid, userid, gamecd, uniquenick, updated_at
            ) VALUES (42, 4, 'YFEP', 'fe42', 10);
            """
        )
        connection.commit()
        connection.close()
        opened = PlayerStore(path)
        try:
            profile = opened.profile_for("4", "YFEP")
        finally:
            opened.close()
        self.assertIsNotNone(profile)
        assert profile is not None
        self.assertEqual(profile.profileid, "42")
        stamped = sqlite3.connect(path)
        try:
            revision = stamped.execute("SELECT version_num FROM alembic_version").fetchone()
        finally:
            stamped.close()
        assert revision is not None
        self.assertEqual(revision[0], "0002_admin")

    def test_down_removes_the_tables(self) -> None:
        path = Path(self._tmp.name) / "down.sqlite"
        store = PlayerStore(path)
        store.close()
        downgrade_database(path)
        self.assertEqual(_revision(path), "0001_initial")
        downgrade_database(path)
        connection = sqlite3.connect(path)
        try:
            rows = connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            names = {row[0] for row in rows}
        finally:
            connection.close()
        self.assertNotIn("accounts", names)
        self.assertNotIn("profiles", names)
        self.assertNotIn("records", names)

    def test_a_retired_catalog_revision_returns_to_the_schema(self) -> None:
        path = Path(self._tmp.name) / "retired.sqlite"
        store = PlayerStore(path)
        store.close()
        downgrade_database(path)
        _stamp(path, "0002_fe11_loan_units")
        opened = PlayerStore(path)
        try:
            unit = opened.get_record("YFEP", "loan_unit", "900000001", "3:0")
        finally:
            opened.close()
        self.assertIsNotNone(unit)
        self.assertEqual(_revision(path), "0002_admin")
        held = Path(self._tmp.name) / "held.sqlite"
        held_store = PlayerStore(held)
        held_store.close()
        downgrade_database(held)
        _stamp(held, "0002_fe11_loan_units")
        with self.assertRaises(NoRevision):
            downgrade_database(held)
        self.assertEqual(_revision(held), "0001_initial")
        connection = sqlite3.connect(held)
        try:
            names = {
                row[0]
                for row in connection.execute("SELECT name FROM sqlite_master WHERE type = 'table'")
            }
        finally:
            connection.close()
        self.assertIn("records", names)

    def test_down_without_a_file_does_not_create_one(self) -> None:
        path = Path(self._tmp.name) / "missing.sqlite"
        with self.assertRaises(NoRevision):
            downgrade_database(path)
        self.assertFalse(path.exists())


def _stamp(path: Path, revision: str) -> None:
    connection = sqlite3.connect(path)
    connection.execute("UPDATE alembic_version SET version_num = ?", (revision,))
    connection.commit()
    connection.close()


def _revision(path: Path) -> str:
    connection = sqlite3.connect(path)
    try:
        row = connection.execute("SELECT version_num FROM alembic_version").fetchone()
    finally:
        connection.close()
    assert row is not None
    return str(row[0])


class DatabaseUrlTests(unittest.TestCase):
    def test_a_path_or_a_postgres_url_is_accepted(self) -> None:
        self.assertEqual(to_database_url(Path("/tmp/nds.sqlite")), "sqlite:////tmp/nds.sqlite")
        file_config = ServerConfig(database="/tmp/nds.sqlite")
        self.assertEqual(file_config.database, "sqlite:////tmp/nds.sqlite")
        url = "postgresql+psycopg://nds:secret@db:5432/nds"
        remote = ServerConfig(database=url)
        self.assertEqual(remote.database, url)


if __name__ == "__main__":
    unittest.main()
