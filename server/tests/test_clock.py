"""The server clock and the two replies that follow it."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from server.db.repository import PlayerStore
from server.games import load_games
from server.games.dq9 import FILES, DragonQuest9Catalog
from server.services.account.nas import NasService
from server.services.account.sessions import SessionStore
from server.services.clock import ServerClock
from server.services.forms import now_stamp, parse_form

_REAL = 1_800_000_000.25
_WEEK = 7 * 24 * 60 * 60
_EPOCH = 1279267200


class ClockTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "nds.sqlite"
        self.players = PlayerStore(self.path)
        self.addCleanup(self.players.close)
        self.real = _REAL
        self.clock = ServerClock(self.players, source=lambda: self.real)

    def test_it_runs_on_from_the_time_set(self) -> None:
        self.assertEqual((self.clock.offset, self.clock.now()), (0, _REAL))
        self.clock.set_time(1_000_000_000)
        self.assertEqual(self.clock.offset, -800_000_000)
        self.assertEqual(self.clock.real(), _REAL)
        self.real += 60
        self.assertEqual(self.clock.now(), _REAL + 60 - 800_000_000)
        self.clock.reset()
        self.assertEqual((self.clock.offset, self.clock.now()), (0, self.real))

    def test_a_time_between_two_seconds_never_reads_earlier_than_asked(self) -> None:
        start = _EPOCH + 100 * _WEEK
        for fraction in (0.0, 0.25, 0.5, 0.75):
            self.real = _REAL + fraction
            self.clock.set_time(start)
            self.assertGreaterEqual(self.clock.now(), start)
            self.assertLess(self.clock.now(), start + 1)

    def test_the_offset_survives_reopening_the_store(self) -> None:
        self.clock.set_time(_REAL + 3600)
        self.players.close()
        reopened = PlayerStore(self.path)
        self.addCleanup(reopened.close)
        self.assertEqual(ServerClock(reopened).offset, 3600)
        ServerClock(reopened).reset()
        self.assertEqual(ServerClock(reopened).offset, 0)

    def test_a_corrupt_offset_means_none(self) -> None:
        for value in ("", "soon", "1.5"):
            self.players.set_setting("clock_offset", value)
            self.assertEqual(ServerClock(self.players).offset, 0, value)

    def test_an_offset_outside_the_years_served_means_none(self) -> None:
        for value in (str(10**12), str(-(10**12)), "9" * 400):
            self.players.set_setting("clock_offset", value)
            clock = ServerClock(self.players, source=lambda: _REAL)
            self.assertEqual(clock.offset, 0, value[:20])

    def test_a_clock_that_ran_just_past_2099_keeps_its_offset(self) -> None:
        offset = 4_102_444_800 - int(_REAL) + 3600  # an hour into 2100
        self.players.set_setting("clock_offset", str(offset))
        self.assertEqual(ServerClock(self.players, source=lambda: _REAL).offset, offset)

    def _nas_dates(self) -> list[str]:
        nas = NasService(SessionStore(), self.players, "dls1.nintendowifi.net", self.clock.now)
        bodies = [
            nas.handle("/ac", {"action": "svcloc", "svc": "9000", "userid": "4"})[1],
            nas.handle("/pr", {"words": "a"})[1],
        ]
        return [parse_form(body)["datetime"] for body in bodies]

    def test_the_nas_date_follows_the_clock(self) -> None:
        self.assertEqual(self._nas_dates(), [now_stamp(_REAL)] * 2)
        self.clock.set_time(946_684_800)
        self.assertEqual(self._nas_dates(), ["20000101000000"] * 2)

    def test_the_served_shop_week_follows_the_clock(self) -> None:
        games = load_games(self.clock.now)
        game = games.for_code("YDQE")
        assert game is not None
        catalog = game.catalog
        assert isinstance(catalog, DragonQuest9Catalog)
        for index in (0, 7):
            self.clock.set_time(_EPOCH + 520 * _WEEK + index * _WEEK)
            first = catalog.shop_weeks()[0]
            self.assertEqual(first.index, index)
            folder = next((FILES / "weeks").glob(f"{index:02d}_*"))
            self.assertEqual(
                catalog.read("YDQE", "auction.bin"), (folder / "auction.bin").read_bytes()
            )


if __name__ == "__main__":
    unittest.main()
