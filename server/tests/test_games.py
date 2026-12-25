"""The game registry and its nick rules."""

from __future__ import annotations

import unittest
from unittest import mock

from server.games import Game, GameRegistry, NickPolicy, load_games, registry
from server.games.dq9 import DragonQuest9Catalog


class NickPolicyTests(unittest.TestCase):
    def setUp(self) -> None:
        self.policy = NickPolicy(code_prefix="YFE", nick_prefix="fe")

    def test_assigns_only_to_its_own_game_codes(self) -> None:
        self.assertEqual(self.policy.assign("YFEP", 5), "fe5")
        self.assertEqual(self.policy.assign("ACBP", 5), "")

    def test_recognises_the_prefix_followed_by_ascii_digits(self) -> None:
        self.assertTrue(self.policy.recognises("fe5"))
        self.assertTrue(self.policy.recognises("fe818351861"))
        for nick in ("", "fe", "5", "xfe5", "fe5x", "fe 5", "fe\u0665", "marth"):
            self.assertFalse(self.policy.recognises(nick), nick)


class RegistryTests(unittest.TestCase):
    def test_loaded_packages(self) -> None:
        games = load_games()
        self.assertEqual([type(catalog) for catalog in games.catalogs], [DragonQuest9Catalog])
        self.assertEqual(games.record_kinds, {"fireemblemds": "loan_unit"})
        self.assertEqual(games.friend_games, frozenset({"fireemblemds"}))
        self.assertEqual(games.assigned_nick("YFEE", 7), "fe7")
        self.assertEqual(games.assigned_nick("YDQE", 7), "")

    def test_each_load_scans_the_packages_once(self) -> None:
        with mock.patch.object(registry, "game_packages", wraps=registry.game_packages) as scan:
            games = load_games()
            games.assigned_nick("YFEE", 7)
            games.is_generated_nick("ACBP", 7, "fe8")
        self.assertEqual(scan.call_count, 1)

    def test_an_empty_registry(self) -> None:
        games = GameRegistry([Game()])
        self.assertEqual(games.catalogs, [])
        self.assertEqual(games.record_kinds, {})
        self.assertEqual(games.friend_games, frozenset())
        self.assertEqual(games.assigned_nick("YFEE", 7), "")
        self.assertTrue(games.is_generated_nick("YFEE", 7, ""))
        self.assertFalse(games.is_generated_nick("YFEE", 7, "fe7"))

    def test_which_nicks_may_be_replaced(self) -> None:
        games = load_games()
        cases = [
            ("YFEE", "", True),
            ("YFEE", "fe7", True),
            ("YFEE", "fe8", False),
            ("YFEE", "marth", False),
            ("ACBP", "", True),
            ("ACBP", "fe7", True),
            ("ACBP", "fe8", True),
            ("ACBP", "marth", False),
        ]
        for gamecd, current, expected in cases:
            with self.subTest(gamecd=gamecd, current=current):
                self.assertIs(games.is_generated_nick(gamecd, 7, current), expected)


if __name__ == "__main__":
    unittest.main()
