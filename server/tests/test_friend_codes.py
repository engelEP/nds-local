"""Friend codes and what a typed friend means."""

from __future__ import annotations

import unittest

from server.services.account.friend_codes import friend_code, parse_friend

_CODE = "103979215105"


class FriendCodeTests(unittest.TestCase):
    def test_the_stand_in_code(self) -> None:
        self.assertEqual(friend_code(900000001, "YFEE"), _CODE)

    def test_ids_and_codes_are_read(self) -> None:
        for text in (_CODE, "1039-7921-5105", " 1039 7921 5105 ", "900000001", "000900000001"):
            self.assertEqual(parse_friend(text, "YFEE"), 900000001, text)
        self.assertEqual(parse_friend("2147483647", ""), 0x7FFFFFFF)
        for profileid in (1, 42, 0x7FFFFFFF):
            self.assertEqual(parse_friend(friend_code(profileid, "YFEE"), "YFEE"), profileid)

    def test_what_is_refused(self) -> None:
        for text in ("", "0", "-", "abc", "\u0661", "2147483648", "103979215106", "9" * 30):
            self.assertIsNone(parse_friend(text, "YFEE"), text)
        self.assertIsNone(parse_friend(_CODE, "ACBE"))
        self.assertIsNone(parse_friend(_CODE, ""))


if __name__ == "__main__":
    unittest.main()
