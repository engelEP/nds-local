"""The 12-digit friend code of a profile id.

The low 32 bits are the profile id. The bits above are a check made from the id
and the game's key, so a code only works in its own game.
"""

from __future__ import annotations

import hashlib
import struct

from server.db.models import PROFILE_MAX


def friend_code(profileid: int, key: str) -> str:
    digest = hashlib.md5(struct.pack("<I", profileid) + key[::-1].encode("ascii")).digest()
    return f"{(digest[0] >> 1) << 32 | profileid:012d}"


def parse_friend(text: str, key: str) -> int | None:
    """The profile id behind a typed id or friend code. None when it is neither.

    Without a key there is nothing to check a code against, so only ids pass.
    """
    digits = text.replace(" ", "").replace("-", "")
    if not digits.isascii() or not digits.isdecimal() or len(digits) > 19:
        return None
    number = int(digits)
    if number <= PROFILE_MAX:
        return number or None
    profileid = number & 0xFFFFFFFF
    if not key or not 1 <= profileid <= PROFILE_MAX:
        return None
    return profileid if friend_code(profileid, key) == f"{number:012d}" else None
