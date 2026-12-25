"""How long a NAS login is remembered."""

from __future__ import annotations

import unittest

from server.services.account.sessions import SessionStore

_DAY = 24 * 60 * 60


class SessionStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.now = 1000.0
        self.sessions = SessionStore(clock=lambda: self.now)

    def test_a_login_expires_after_a_day(self) -> None:
        token = self.sessions.login("4", "YFEP").token
        self.now += _DAY - 1
        self.assertIsNotNone(self.sessions.recall(token))
        self.now += 1
        self.assertIsNone(self.sessions.recall(token))

    def test_a_new_login_drops_only_the_expired_ones(self) -> None:
        old = self.sessions.login("4").token
        self.now += 60
        recent = self.sessions.login("5").token
        self.now += _DAY - 60
        newest = self.sessions.login("6").token
        self.now -= _DAY
        # Back in time, so only removal can hide a login.
        self.assertIsNone(self.sessions.recall(old))
        self.assertIsNotNone(self.sessions.recall(recent))
        self.assertIsNotNone(self.sessions.recall(newest))

    def test_several_logins_are_kept_within_the_limit(self) -> None:
        tokens = []
        for userid in ("4", "5", "4"):
            tokens.append((userid, self.sessions.login(userid).token))
            self.now += 3600
        for userid, token in tokens:
            record = self.sessions.recall(token)
            assert record is not None
            self.assertEqual(record.userid, userid)


if __name__ == "__main__":
    unittest.main()
