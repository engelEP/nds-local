"""The date the server tells consoles.

It is real time moved by an offset that is kept across restarts. NAS replies and
the Dragon Quest IX shop week follow it. Everything else keeps real time.
"""

from __future__ import annotations

import math
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime

from server.db.repository import PlayerStore

EARLIEST = datetime(2000, 1, 1, tzinfo=UTC)
LATEST = datetime(2099, 12, 31, 23, 59, 59, tzinfo=UTC)
"""The first and last time that may be set."""

# A clock set near ``LATEST`` runs on, so a stored offset gets one more year.
_STORED_END = datetime(2101, 1, 1, tzinfo=UTC)
_SETTING = "clock_offset"


class ServerClock:
    def __init__(self, players: PlayerStore, source: Callable[[], float] = time.time) -> None:
        self._players = players
        self._source = source
        self._lock = threading.Lock()
        self._offset = _stored_offset(players, source())

    @property
    def offset(self) -> int:
        """Seconds the server is ahead of real time."""
        return self._offset

    def now(self) -> float:
        return self._source() + self._offset

    def real(self) -> float:
        return self._source()

    def set_time(self, timestamp: float) -> None:
        """Make ``now`` read ``timestamp``, never less, and run on from there.

        The offset is whole seconds. Rounding down would fall in the week before
        when ``timestamp`` is the start of one.
        """
        with self._lock:
            offset = math.ceil(timestamp - self._source())
            self._players.set_setting(_SETTING, str(offset))
            self._offset = offset

    def reset(self) -> None:
        with self._lock:
            self._players.delete_setting(_SETTING)
            self._offset = 0


def _stored_offset(players: PlayerStore, real: float) -> int:
    """The kept offset. 0 when it is unreadable or leads outside the years served."""
    try:
        offset = int(players.get_setting(_SETTING) or 0)
    except ValueError:
        return 0
    # Compared this way round, a huge offset is never turned into a float.
    if not EARLIEST.timestamp() - real <= offset < _STORED_END.timestamp() - real:
        return 0
    return offset
