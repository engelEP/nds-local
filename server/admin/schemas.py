"""Bodies of the admin API."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Annotated, Literal

from pydantic import (
    AwareDatetime,
    BaseModel,
    BeforeValidator,
    ConfigDict,
    Field,
    PlainSerializer,
    StringConstraints,
)

from server.admin.context import PortName
from server.services.clock import EARLIEST, LATEST


def _iso(value: datetime) -> str:
    return value.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _text_only(value: object) -> object:
    """Pydantic would also read a number, or a number in a text, as epoch seconds."""
    if not isinstance(value, str) or not re.match(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError("must be an ISO 8601 text")
    return value


Time = Annotated[datetime, PlainSerializer(_iso, return_type=str)]
"""Built from epoch seconds or a datetime, sent as UTC with a ``Z``."""

_PRINTABLE = r"^[ -\[\]-~]*$"  # printable ASCII without the backslash
UniqueNick = Annotated[str, StringConstraints(max_length=64, pattern=_PRINTABLE)]
Name = Annotated[str, StringConstraints(max_length=32, pattern=_PRINTABLE)]


class _Body(BaseModel):
    model_config = ConfigDict(extra="forbid")


class AccountPatch(_Body):
    label: Annotated[str, StringConstraints(strip_whitespace=True, max_length=40)]


class ProfilePatch(_Body):
    """Only the fields that were sent are stored."""

    uniquenick: UniqueNick = ""
    nick: Name = ""
    firstname: Name = ""
    lastname: Name = ""


class FriendAdd(_Body):
    friend: Annotated[str, StringConstraints(max_length=64)]


class ClockSet(_Body):
    server_time: Annotated[
        AwareDatetime, BeforeValidator(_text_only), Field(ge=EARLIEST, le=LATEST)
    ]


class _View(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Profile(_View):
    profileid: str
    userid: str
    gamecd: str
    game_id: str | None
    game_title: str | None
    uniquenick: str
    nick: str
    firstname: str
    lastname: str
    friend_code: str | None
    has_friend_list: bool
    friend_count: int
    record_count: int
    updated_at: Time
    is_sample: bool
    account_label: str


class Account(_View):
    userid: str
    label: str
    created_at: Time
    is_sample: bool
    profiles: list[Profile]


class Friend(_View):
    profileid: str
    known: bool
    uniquenick: str
    friend_code: str | None
    account_label: str


class Week(_View):
    index: int
    name: str
    starts_at: Time
    ends_at: Time


class Clock(_View):
    server_time: Time
    real_time: Time
    offset_seconds: int


class Port(_View):
    name: PortName
    protocol: Literal["udp", "tcp"]
    port: int
    open: bool


class Game(_View):
    id: str
    title: str | None
    has_downloads: bool
    has_records: bool
    has_friends: bool
    profile_count: int


class Counts(_View):
    accounts: int
    profiles: int
    records: int
    friends: int


class Server(_View):
    started_at: Time
    answer_ip: str
    bind_host: str
    ssl_running: bool
    ports: list[Port]
    counts: Counts
    clock: Clock
