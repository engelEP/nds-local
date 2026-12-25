"""The GameSpy backslash protocol shared by presence, search and player data."""

from __future__ import annotations

import base64
import hashlib
import secrets
import socket
from collections.abc import Iterator

from server.net.listeners import MessageTooLarge

_CHALLENGE_ALPHABET = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
_MAX_BUFFER = 64 * 1024


def random_challenge(length: int) -> str:
    """Uppercase letters for a server challenge."""
    return "".join(secrets.choice(_CHALLENGE_ALPHABET) for _ in range(length))


def new_sesskey() -> str:
    """A nine-digit session key."""
    return str(secrets.randbelow(900000000) + 100000000)


def login_ticket() -> str:
    """The ``lt`` field of a login reply.

    Sixteen random bytes, written as GameSpy base64. ``=+/`` become ``_[]``.
    """
    return gamespy_base64(secrets.token_bytes(16))


def gamespy_base64(raw: bytes) -> str:
    """Base64 as GameSpy writes it. ``=+/`` become ``_[]``."""
    encoded = base64.b64encode(raw).decode("ascii")
    return encoded.replace("+", "[").replace("/", "]").replace("=", "_")


def generate_response(
    server_challenge: str,
    nas_challenge: str,
    client_challenge: str,
    authtoken: str,
) -> str:
    """The ``response`` field the console sends with its login."""
    return _digest(server_challenge, nas_challenge, client_challenge, authtoken, proof=False)


def generate_proof(
    server_challenge: str,
    nas_challenge: str,
    client_challenge: str,
    authtoken: str,
) -> str:
    """The ``proof`` the console checks in the login reply.

    Same material as the response, with the two challenges swapped.
    """
    return _digest(server_challenge, nas_challenge, client_challenge, authtoken, proof=True)


def _digest(
    server_challenge: str,
    nas_challenge: str,
    client_challenge: str,
    authtoken: str,
    *,
    proof: bool,
) -> str:
    nas_hash = hashlib.md5(nas_challenge.encode("ascii")).hexdigest()
    if proof:
        left, right = server_challenge, client_challenge
    else:
        left, right = client_challenge, server_challenge
    material = f"{nas_hash}{' ' * 0x30}{authtoken}{left}{right}{nas_hash}"
    return hashlib.md5(material.encode("ascii")).hexdigest()


def parse_messages(data: str) -> tuple[list[dict[str, str]], str]:
    """Split complete ``\\final\\`` messages. The tail is an unfinished one."""
    messages: list[dict[str, str]] = []
    while True:
        end = data.find("\\final\\")
        if end < 0:
            return messages, data
        chunk = data[:end]
        data = data[end + len("\\final\\") :]
        if not chunk.startswith("\\"):
            continue
        parts = chunk.split("\\")[1:]
        if len(parts) < 2:
            continue
        fields = {"__cmd__": parts[0], "__cmd_val__": parts[1]}
        rest = parts[2:]
        if len(rest) % 2:
            rest = rest[:-1]
        for index in range(0, len(rest), 2):
            fields[rest[index]] = rest[index + 1]
        messages.append(fields)


def _wire(value: str) -> str:
    """Keep a field on one line. A backslash would split the message."""
    return "".join(char for char in value if 32 <= ord(char) < 127 and char != "\\")


def gamespy_message(command: str, value: str, fields: list[tuple[str, str]]) -> bytes:
    body = "".join(f"\\{_wire(key)}\\{_wire(item)}" for key, item in fields)
    return f"\\{_wire(command)}\\{_wire(value)}{body}\\final\\".encode("ascii")


def read_messages(conn: socket.socket) -> Iterator[dict[str, str]]:
    """Messages from one connection, until the peer closes it."""
    pending = ""
    while True:
        chunk = conn.recv(4096)
        if not chunk:
            return
        pending += chunk.decode("latin1")
        if len(pending) > _MAX_BUFFER:
            raise MessageTooLarge("message too large")
        messages, pending = parse_messages(pending)
        yield from messages
