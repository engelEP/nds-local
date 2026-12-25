"""Login tokens from the authentication step.

The console creates an account, logs in, then asks where its download service
lives. Each reply carries a fresh token. The presence server looks that token
up again when the console opens the GameSpy connection.
"""

from __future__ import annotations

import secrets
import threading
import time
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass

_LOGIN_LIFETIME = 24 * 60 * 60


@dataclass(frozen=True)
class Session:
    token: str
    challenge: str


@dataclass(frozen=True)
class LoginRecord:
    """The NAS login the console will present to the presence server."""

    userid: str
    challenge: str
    gamecd: str
    gsbrcd: str = ""


class SessionStore:
    """The NAS logins of the last 24 hours."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._lock = threading.Lock()
        # Token to (stored at, record). Insertion order is age order.
        self._logins: OrderedDict[str, tuple[float, LoginRecord]] = OrderedDict()

    def login(self, userid: str, gamecd: str = "", gsbrcd: str = "") -> Session:
        session = Session(token=_token(), challenge=_challenge())
        record = LoginRecord(
            userid=userid,
            challenge=session.challenge,
            gamecd=gamecd,
            gsbrcd=gsbrcd,
        )
        with self._lock:
            now = self._clock()
            self._drop_expired(now)
            self._logins[session.token] = (now, record)
        return session

    def recall(self, token: str) -> LoginRecord | None:
        with self._lock:
            entry = self._logins.get(token)
            if entry is None or self._expired(entry[0], self._clock()):
                return None
            return entry[1]

    def _drop_expired(self, now: float) -> None:
        while self._logins:
            stored_at, _record = next(iter(self._logins.values()))
            if not self._expired(stored_at, now):
                return
            self._logins.popitem(last=False)

    @staticmethod
    def _expired(stored_at: float, now: float) -> bool:
        return now - stored_at >= _LOGIN_LIFETIME


def _token() -> str:
    return secrets.token_hex(16)


def _challenge() -> str:
    alphabet = "abcdefghijklmnopqrstuvwxyz0123456789"
    return "".join(secrets.choice(alphabet) for _ in range(8))
