"""Nintendo form bodies: the request and reply encoding of NAS and downloads."""

from __future__ import annotations

import base64
import binascii
import time
from urllib.parse import unquote


def parse_form(body: bytes) -> dict[str, str]:
    """Split a form body without treating '+' as a space.

    Nintendo's base64 uses '+', and the console does not percent-encode it.
    """
    text = body.decode("utf-8", errors="replace")
    fields: dict[str, str] = {}
    for part in text.split("&"):
        if not part:
            continue
        key, sep, value = part.partition("=")
        if sep and key not in fields:
            fields[key] = value
    return fields


def decode_form(form: dict[str, str]) -> tuple[dict[str, str], bool]:
    """Decode Nintendo base64 values. The flag is true when any value changed.

    The download request writes the padding star as ``%2A``. Account requests
    send the star itself. Percent-decoding happens before the base64 step.
    """
    decoded = {key: decode_nintendo(unquote(value)) for key, value in form.items()}
    return decoded, decoded != form


def encode_form_body(body: bytes) -> bytes:
    """Encode each value the way the console decodes a NAS reply."""
    fields = {key: encode_nintendo(value) for key, value in parse_form(body).items()}
    return form_body(fields)


def decode_nintendo(token: str) -> str:
    """Return the text behind a Nintendo base64 token, or the token itself.

    Padding is '*' instead of '='. A value is left unchanged unless decoding
    it and encoding it again produces the same token, and the text is printable.
    That keeps a plain word such as 'acctcreate' or a code such as 'YDQE'.
    """
    if not token:
        return token
    padded = token.replace("*", "=")
    padded += "=" * ((-len(padded)) % 4)
    try:
        text = base64.b64decode(padded, validate=True).decode("ascii")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return token
    if any(ord(char) < 32 or ord(char) > 126 for char in text):
        return token
    if encode_nintendo(text) != token.replace("=", "*"):
        return token
    return text


def encode_nintendo(text: str) -> str:
    return base64.b64encode(text.encode("ascii")).decode("ascii").replace("=", "*")


def form_body(fields: dict[str, str]) -> bytes:
    parts = [f"{_form_token(key)}={_form_token(value)}" for key, value in fields.items()]
    return "&".join(parts).encode("ascii")


def _form_token(value: str) -> str:
    """Keep the body on one line. A value with '&' or a newline would split fields."""
    return "".join(char for char in value if 32 <= ord(char) < 127 and char != "&")


def now_stamp(now: float) -> str:
    return time.strftime("%Y%m%d%H%M%S", time.gmtime(now))
