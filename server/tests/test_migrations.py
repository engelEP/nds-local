"""Schema revisions on a database that already holds rows."""

from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from alembic import command

from server.db.repository import PlayerStore
from server.db.session import _alembic_config, _engine, downgrade_database

_TABLES = ("accounts", "profiles", "records", "buddies")


class AdminRevisionTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "nds.sqlite"

    def _rows(self) -> dict[str, list[tuple[object, ...]]]:
        connection = sqlite3.connect(self.path)
        try:
            found = {
                table: connection.execute(f"SELECT * FROM {table} ORDER BY 1, 2").fetchall()
                for table in _TABLES
            }
            found["revision"] = connection.execute("SELECT * FROM alembic_version").fetchall()
        finally:
            connection.close()
        return found

    def _database_at_initial(self) -> None:
        engine = _engine(self.path)
        try:
            config = _alembic_config(engine)
            with engine.connect() as connection:
                config.attributes["connection"] = connection
                command.upgrade(config, "0001_initial")
                connection.commit()
        finally:
            engine.dispose()
        database = sqlite3.connect(self.path)
        database.executescript(
            """
            INSERT INTO accounts VALUES (4, 10);
            INSERT INTO profiles (profileid, userid, gamecd, uniquenick, updated_at)
                VALUES (42, 4, 'YFEP', 'fe42', 10);
            INSERT INTO records (gamecd, kind, owner_profileid, payload, created_at, updated_at)
                VALUES ('YFEP', 'loan_unit', 42, x'01', 10, 10);
            INSERT INTO buddies VALUES (42, 7);
            """
        )
        database.commit()
        database.close()

    def test_upgrading_and_downgrading_keeps_the_rows(self) -> None:
        self._database_at_initial()
        before = self._rows()
        self.assertEqual(before["revision"], [("0001_initial",)])

        store = PlayerStore(self.path)
        account = store.account("4")
        store.close()
        assert account is not None
        self.assertEqual((account.label, account.created_at), ("", 10))
        upgraded = self._rows()
        self.assertEqual(upgraded["revision"], [("0002_admin",)])
        for table in _TABLES:
            kept = {row[:2] for row in upgraded[table]}
            self.assertLessEqual({row[:2] for row in before[table]}, kept, table)

        downgrade_database(self.path)
        downgraded = self._rows()
        self.assertEqual(downgraded["revision"], [("0001_initial",)])
        for table in _TABLES:
            self.assertEqual(
                downgraded[table], [row[: len(downgraded[table][0])] for row in upgraded[table]]
            )
        connection = sqlite3.connect(self.path)
        try:
            columns = [row[1] for row in connection.execute("PRAGMA table_info(accounts)")]
            settings = connection.execute(
                "SELECT name FROM sqlite_master WHERE name = 'settings'"
            ).fetchall()
        finally:
            connection.close()
        self.assertEqual(columns, ["userid", "created_at"])
        self.assertEqual(settings, [])

        PlayerStore(self.path).close()
        self.assertEqual(self._rows()["revision"], [("0002_admin",)])


if __name__ == "__main__":
    unittest.main()
