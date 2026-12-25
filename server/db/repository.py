"""Accounts, profiles, and player-uploaded records.

The engine comes from a URL. A filesystem path is SQLite. Accounts and
profiles survive a restart, so a friend code still names the same console.
Records are the shared deposit any game can write: a loan unit, a shop
listing, or whatever that game uploads. Static download files stay on disk.
"""

from __future__ import annotations

import hashlib
import logging
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, TypeVar

from sqlalchemy import and_, delete, false, func, not_, or_, select, text, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, aliased, sessionmaker
from sqlalchemy.sql import ColumnElement

from server.db.models import (
    COLUMN_MAX,
    PROFILE_MAX,
    Account,
    Buddy,
    ProfileRow,
    RecordRow,
    Setting,
)
from server.db.session import open_engine
from server.seed import apply_seeds

LOGGER = logging.getLogger(__name__)

_MAX_PAYLOAD = 256 * 1024
_MAX_LABEL = 128
_MAX_KEY = 32
_PROFILE_FIELDS = ("firstname", "lastname", "nick", "uniquenick", "email", "partnerid")
_DELETED_USERID = "deleted_userid"
_T = TypeVar("_T")

NickRule = Callable[[int | None, int, str], str]
"""``(previous_id, chosen_id, current_nick)`` to the nick to store.

A new profile row has ``previous_id`` None and an empty ``current_nick``. The rule
runs inside the store's transaction, so it must not call the store.
"""


@dataclass(frozen=True)
class Profile:
    profileid: str
    userid: str
    gamecd: str
    uniquenick: str
    lastname: str
    firstname: str
    nick: str
    email: str
    partnerid: str


@dataclass(frozen=True)
class Record:
    gamecd: str
    kind: str
    owner_profileid: str
    slot: str
    label: str
    payload: bytes
    updated_at: int = 0


@dataclass(frozen=True)
class ProfileSummary:
    """A profile with what an overview shows about it."""

    profile: Profile
    updated_at: int
    friend_count: int
    record_count: int
    account_label: str
    account_created_at: int


@dataclass(frozen=True)
class AccountSummary:
    userid: str
    label: str
    created_at: int
    profiles: tuple[ProfileSummary, ...]


@dataclass(frozen=True)
class ProfilePage:
    """Some profiles in order, whether others follow, and how many there are in all."""

    profiles: tuple[ProfileSummary, ...]
    more: bool
    total: int


@dataclass(frozen=True)
class StoreCounts:
    accounts: int
    profiles: int
    records: int
    friends: int


class PlayerStore:
    """One database. A lock covers every transaction."""

    def __init__(self, database: Path | str) -> None:
        self._lock = threading.Lock()
        self._engine = open_engine(database)
        self._sessions = sessionmaker(self._engine, expire_on_commit=False)
        try:
            apply_seeds(self)
        except Exception:
            self._engine.dispose()
            raise

    def close(self) -> None:
        with self._lock:
            self._engine.dispose()

    def apply_script(self, script: str) -> None:
        """Run a seed script and commit it."""
        statements = _statements(script)

        def run(session: Session) -> None:
            for statement in statements:
                session.execute(text(statement))

        self._commit(run)

    def create_account(self) -> str:
        """The next userid. Reopening the database continues the sequence.

        The userid of a deleted account is not given out again: the console that
        had it still sends it.
        """

        def run(session: Session) -> str:
            current = session.scalar(
                select(Account.userid).order_by(Account.userid.desc()).limit(1)
            )
            userid = max(int(current or 0), _deleted_userid(session)) + 1
            if userid > COLUMN_MAX:
                userid = _free_userid(session)
            session.add(Account(userid=userid, created_at=int(time.time())))
            return str(userid)

        return self._commit(run)

    def profile_for(self, userid: str, gamecd: str) -> Profile | None:
        uid = _row_id(userid)
        if uid is None:
            return None

        def run(session: Session) -> Profile | None:
            row = _game_row(session, uid, _key(gamecd))
            return _profile(row) if row is not None else None

        return self._commit(run)

    def profile_by_id(self, profileid: str) -> Profile | None:
        number = _row_id(profileid)
        if number is None:
            return None

        def run(session: Session) -> Profile | None:
            row = session.get(ProfileRow, number)
            return _profile(row) if row is not None else None

        return self._commit(run)

    def claim_profile(
        self,
        userid: str,
        gamecd: str,
        requested: str,
        nick_for: NickRule,
    ) -> Profile:
        """Settle this game's profile id and nick in one transaction.

        A requested id that is free, or already on this row, is taken. Otherwise
        the row keeps its id, or receives a free one when it does not exist yet.
        Nothing is stored for a userid that is not a number.
        """
        game = _key(gamecd)
        wanted = _requested_profile_id(requested)
        uid = _row_id(userid)
        if uid is None:
            return _unstored_profile(userid, game, wanted, nick_for)
        now = int(time.time())

        def run(session: Session) -> Profile:
            _ensure_account(session, uid, now)
            current = _game_row(session, uid, game)
            chosen = _choose_profile_id(session, current, wanted, uid, game)
            if current is None:
                return _insert_profile(session, uid, game, chosen, nick_for, now)
            return _move_profile(session, current, chosen, nick_for, now)

        return self._commit(run)

    def update_profile(self, profileid: str, fields: dict[str, str]) -> None:
        """Store the fields that carry a value. The console sends blanks it means to skip."""
        chosen = {key: value for key, value in fields.items() if value}
        if chosen:
            self._write_profile(profileid, chosen)

    def edit_profile(self, profileid: str, fields: dict[str, str]) -> bool:
        """Store the fields as given, blanks included. False when there is no such profile."""
        return self._write_profile(profileid, fields)

    def _write_profile(self, profileid: str, fields: dict[str, str]) -> bool:
        chosen = {key: value for key, value in fields.items() if key in _PROFILE_FIELDS}
        number = _row_id(profileid)
        if number is None:
            return False

        def run(session: Session) -> bool:
            row = session.get(ProfileRow, number)
            if row is None:
                return False
            for key, value in chosen.items():
                setattr(row, key, value)
            if chosen:
                row.updated_at = int(time.time())
            return True

        return self._commit(run)

    def profiles_page(
        self,
        limit: int,
        after: tuple[int, int] | None,
        last_profileid: str,
        prefixes: Sequence[str] | None,
        excluded: Sequence[str] = (),
    ) -> ProfilePage:
        """Up to ``limit`` profiles of some game codes, newest account first.

        A code is wanted when it starts with one of ``prefixes`` (None: any code)
        and with none of ``excluded``. ``last_profileid`` comes after all others.
        ``after`` is the ``(account created_at, profileid)`` of the profile before
        the first one wanted. That profile need not exist any more. It must not be
        ``last_profileid``.
        """
        last = _row_id(last_profileid)
        is_last = ProfileRow.profileid == (-1 if last is None else last)
        wanted = _code_conditions(prefixes, excluded)
        query = (
            select(ProfileRow.profileid)
            .join(Account, Account.userid == ProfileRow.userid)
            .where(*wanted)
            .order_by(is_last, Account.created_at.desc(), ProfileRow.profileid.desc())
            .limit(limit + 1)
        )
        if after is not None:
            created_at, profileid = after
            query = query.where(
                or_(
                    is_last,
                    Account.created_at < created_at,
                    and_(Account.created_at == created_at, ProfileRow.profileid < profileid),
                )
            )

        def run(session: Session) -> ProfilePage:
            ids = [int(found) for found in session.scalars(query)]
            summaries = {
                int(item.profile.profileid): item
                for item in _profile_summaries(session, ProfileRow.profileid.in_(ids[:limit]))
            }
            total = session.scalar(select(func.count()).select_from(ProfileRow).where(*wanted))
            return ProfilePage(
                profiles=tuple(summaries[found] for found in ids[:limit]),
                more=len(ids) > limit,
                total=total or 0,
            )

        return self._commit(run)

    def account(self, userid: str) -> AccountSummary | None:
        uid = _row_id(userid)
        if uid is None:
            return None

        def run(session: Session) -> AccountSummary | None:
            row = session.get(Account, uid)
            return _account_summaries(session, [row])[0] if row is not None else None

        return self._commit(run)

    def profile_summary(self, profileid: str) -> ProfileSummary | None:
        number = _row_id(profileid)
        if number is None:
            return None

        def run(session: Session) -> ProfileSummary | None:
            found = _profile_summaries(session, ProfileRow.profileid == number)
            return found[0] if found else None

        return self._commit(run)

    def set_account_label(self, userid: str, label: str) -> bool:
        uid = _row_id(userid)
        if uid is None:
            return False

        def run(session: Session) -> bool:
            row = session.get(Account, uid)
            if row is None:
                return False
            row.label = label
            return True

        return self._commit(run)

    def delete_profile(self, profileid: str) -> bool:
        """Remove a profile, its records, and every friend link that names it."""
        number = _row_id(profileid)
        if number is None:
            return False

        def run(session: Session) -> bool:
            if session.get(ProfileRow, number) is None:
                return False
            _delete_profile(session, number)
            return True

        return self._commit(run)

    def delete_account(self, userid: str) -> bool:
        """Remove an account and all of its profiles, as ``delete_profile`` does."""
        uid = _row_id(userid)
        if uid is None:
            return False

        def run(session: Session) -> bool:
            row = session.get(Account, uid)
            if row is None:
                return False
            owned = session.scalars(
                select(ProfileRow.profileid).where(ProfileRow.userid == uid)
            ).all()
            for profileid in owned:
                _delete_profile(session, int(profileid))
            session.delete(row)
            highest = max(uid, _deleted_userid(session))
            _put_setting(session, _DELETED_USERID, str(highest))
            return True

        return self._commit(run)

    def counts(self) -> StoreCounts:
        def run(session: Session) -> StoreCounts:
            accounts, profiles, records, friends = (
                session.scalar(select(func.count()).select_from(table)) or 0
                for table in (Account, ProfileRow, RecordRow, Buddy)
            )
            return StoreCounts(accounts, profiles, records, friends)

        return self._commit(run)

    def profile_counts(self) -> dict[str, int]:
        """How many profiles each game code has."""

        def run(session: Session) -> dict[str, int]:
            rows = session.execute(
                select(ProfileRow.gamecd, func.count()).group_by(ProfileRow.gamecd)
            )
            return {gamecd: count for gamecd, count in rows}

        return self._commit(run)

    def get_setting(self, key: str) -> str | None:
        def run(session: Session) -> str | None:
            row = session.get(Setting, key)
            return row.value if row is not None else None

        return self._commit(run)

    def set_setting(self, key: str, value: str) -> None:
        def run(session: Session) -> None:
            _put_setting(session, key, value)

        self._commit(run)

    def delete_setting(self, key: str) -> None:
        def run(session: Session) -> None:
            session.execute(delete(Setting).where(Setting.key == key))

        self._commit(run)

    def put_record(
        self,
        gamecd: str,
        kind: str,
        owner_profileid: str,
        slot: str,
        label: str,
        payload: bytes,
    ) -> int:
        if len(payload) > _MAX_PAYLOAD:
            raise ValueError(f"record is larger than {_MAX_PAYLOAD} bytes")
        owner = _row_id(owner_profileid)
        if owner is None:
            raise ValueError("owner profile id is not a number")
        game = _key(gamecd)
        record_kind = _key(kind)
        if not game or not record_kind:
            raise ValueError("game code and kind are required")
        now = int(time.time())

        def run(session: Session) -> int:
            insert_row = _dialect_insert(session)
            statement = insert_row(RecordRow).values(
                gamecd=game,
                kind=record_kind,
                owner_profileid=owner,
                slot=_key(slot, limit=64),
                label=_key(label, limit=_MAX_LABEL),
                payload=payload,
                created_at=now,
                updated_at=now,
            )
            statement = statement.on_conflict_do_update(
                index_elements=["gamecd", "kind", "owner_profileid", "slot"],
                set_={
                    "label": statement.excluded.label,
                    "payload": statement.excluded.payload,
                    "updated_at": statement.excluded.updated_at,
                },
            )
            try:
                session.execute(statement)
            except IntegrityError as exc:
                raise ValueError(f"profile {owner_profileid} is not stored") from exc
            return now

        return self._commit(run)

    def list_records(self, gamecd: str, kind: str) -> list[Record]:
        def run(session: Session) -> list[Record]:
            rows = session.scalars(
                select(RecordRow)
                .where(RecordRow.gamecd == _key(gamecd), RecordRow.kind == _key(kind))
                .order_by(RecordRow.id)
            )
            return [_record(row) for row in rows]

        return self._commit(run)

    def get_record(self, gamecd: str, kind: str, owner_profileid: str, slot: str) -> Record | None:
        owner = _row_id(owner_profileid)
        if owner is None:
            return None

        def run(session: Session) -> Record | None:
            row = _find_record(session, gamecd, kind, owner, slot)
            return _record(row) if row is not None else None

        return self._commit(run)

    def delete_record(self, gamecd: str, kind: str, owner_profileid: str, slot: str) -> bool:
        owner = _row_id(owner_profileid)
        if owner is None:
            return False

        def run(session: Session) -> bool:
            row = _find_record(session, gamecd, kind, owner, slot)
            if row is None:
                return False
            session.delete(row)
            return True

        return self._commit(run)

    def add_buddy(self, owner: str, friend: str) -> bool:
        """Remember that one profile lists another as a friend.

        A friend whose profile already belongs to another game is refused.
        """
        owner_id, friend_id = _row_id(owner), _row_id(friend)
        if owner_id is None or friend_id is None or owner_id == friend_id:
            return False

        def run(session: Session) -> bool:
            if _other_game(session, owner_id, friend_id):
                return False
            statement = _dialect_insert(session)(Buddy).values(
                owner_profileid=owner_id,
                friend_profileid=friend_id,
            )
            session.execute(
                statement.on_conflict_do_nothing(
                    index_elements=["owner_profileid", "friend_profileid"]
                )
            )
            return True

        return self._commit(run)

    def remove_buddy(self, owner: str, friend: str) -> None:
        owner_id, friend_id = _row_id(owner), _row_id(friend)
        if owner_id is None or friend_id is None:
            return

        def run(session: Session) -> None:
            row = session.get(Buddy, (owner_id, friend_id))
            if row is not None:
                session.delete(row)

        self._commit(run)

    def list_buddies(self, owner: str) -> list[str]:
        owner_id = _row_id(owner)
        if owner_id is None:
            return []

        def run(session: Session) -> list[str]:
            rows = session.scalars(
                select(Buddy.friend_profileid)
                .where(Buddy.owner_profileid == owner_id)
                .order_by(Buddy.friend_profileid)
            )
            return [
                str(friend)
                for friend in rows
                if not _other_game(session, owner_id, int(friend))
            ]

        return self._commit(run)

    def _commit(self, work: Callable[[Session], _T]) -> _T:
        with self._lock:
            with self._sessions.begin() as session:
                return work(session)


def _account_summaries(session: Session, rows: Sequence[Account]) -> list[AccountSummary]:
    """These accounts, in the order given, with their profiles."""
    owned: dict[str, list[ProfileSummary]] = {}
    wanted = ProfileRow.userid.in_([row.userid for row in rows])
    for summary in _profile_summaries(session, wanted):
        owned.setdefault(summary.profile.userid, []).append(summary)
    return [
        AccountSummary(
            userid=str(row.userid),
            label=row.label,
            created_at=int(row.created_at),
            profiles=tuple(owned.get(str(row.userid), ())),
        )
        for row in rows
    ]


def _profile_summaries(
    session: Session, *conditions: ColumnElement[bool]
) -> list[ProfileSummary]:
    """The matching profiles. Friends are counted the way ``list_buddies`` lists them."""
    friend = aliased(ProfileRow)
    friends: dict[int, int] = {
        owner: count
        for owner, count in session.execute(
            select(Buddy.owner_profileid, func.count())
            .join(ProfileRow, ProfileRow.profileid == Buddy.owner_profileid)
            .outerjoin(friend, friend.profileid == Buddy.friend_profileid)
            .where(
                or_(friend.profileid.is_(None), friend.gamecd == ProfileRow.gamecd),
                *conditions,
            )
            .group_by(Buddy.owner_profileid)
        )
    }
    records: dict[int, int] = {
        owner: count
        for owner, count in session.execute(
            select(RecordRow.owner_profileid, func.count())
            .join(ProfileRow, ProfileRow.profileid == RecordRow.owner_profileid)
            .where(*conditions)
            .group_by(RecordRow.owner_profileid)
        )
    }
    rows = session.execute(
        select(ProfileRow, Account.label, Account.created_at)
        .join(Account, Account.userid == ProfileRow.userid)
        .where(*conditions)
        .order_by(ProfileRow.userid, ProfileRow.gamecd)
    )
    return [
        ProfileSummary(
            profile=_profile(row),
            updated_at=int(row.updated_at),
            friend_count=friends.get(row.profileid, 0),
            record_count=records.get(row.profileid, 0),
            account_label=label,
            account_created_at=int(created_at),
        )
        for row, label, created_at in rows
    ]


def _code_conditions(
    prefixes: Sequence[str] | None, excluded: Sequence[str]
) -> list[ColumnElement[bool]]:
    """What ``str.startswith`` says of a game code, in SQL.

    ``substr`` compares case and takes every character literally on SQLite and
    PostgreSQL. ``LIKE`` ignores case on SQLite and reads ``%`` and ``_``.
    """

    def starts(prefix: str) -> ColumnElement[bool]:
        return func.substr(ProfileRow.gamecd, 1, len(prefix)) == prefix

    conditions = [not_(starts(prefix)) for prefix in excluded]
    if prefixes is not None:
        conditions.append(or_(false(), *(starts(prefix) for prefix in prefixes)))
    return conditions


def _delete_profile(session: Session, profileid: int) -> None:
    """Records first: they hold a foreign key to the profile."""
    session.execute(delete(RecordRow).where(RecordRow.owner_profileid == profileid))
    session.execute(
        delete(Buddy).where(
            or_(Buddy.owner_profileid == profileid, Buddy.friend_profileid == profileid)
        )
    )
    session.execute(delete(ProfileRow).where(ProfileRow.profileid == profileid))


def _deleted_userid(session: Session) -> int:
    """The highest userid an account was deleted under, or 0."""
    row = session.get(Setting, _DELETED_USERID)
    return (_row_id(row.value) or 0) if row is not None else 0


def _put_setting(session: Session, key: str, value: str) -> None:
    statement = _dialect_insert(session)(Setting).values(key=key, value=value)
    session.execute(
        statement.on_conflict_do_update(
            index_elements=["key"], set_={"value": statement.excluded.value}
        )
    )


def _free_userid(session: Session) -> int:
    """The lowest free userid after an existing one, for when the maximum is taken."""
    taken = aliased(Account)
    free = session.scalar(
        select(Account.userid + 1)
        .where(
            Account.userid < COLUMN_MAX,
            ~select(taken.userid).where(taken.userid == Account.userid + 1).exists(),
        )
        .order_by(Account.userid)
        .limit(1)
    )
    return int(free or 1)


def _other_game(session: Session, owner: int, friend: int) -> bool:
    """True when both profiles exist and they belong to different games."""
    owner_row = session.get(ProfileRow, owner)
    friend_row = session.get(ProfileRow, friend)
    return (
        owner_row is not None
        and friend_row is not None
        and owner_row.gamecd != friend_row.gamecd
    )


def _game_row(session: Session, userid: int, game: str) -> ProfileRow | None:
    return session.scalar(
        select(ProfileRow).where(ProfileRow.userid == userid, ProfileRow.gamecd == game)
    )


def _choose_profile_id(
    session: Session,
    current: ProfileRow | None,
    requested: int | None,
    userid: int,
    game: str,
) -> int:
    """The requested id when this row may hold it, else the stored or a free one."""
    if requested is not None:
        owner = session.get(ProfileRow, requested)
        if owner is None or (owner.userid == userid and owner.gamecd == game):
            return requested
        LOGGER.warning("Profile id already belongs to another profile")
        LOGGER.debug(
            "Profile %s belongs to userid %s; keeping a different id for userid %s",
            requested,
            owner.userid,
            userid,
        )
    if current is not None:
        return int(current.profileid)
    return _unused_profile_id(session)


def _insert_profile(
    session: Session,
    userid: int,
    game: str,
    profileid: int,
    nick_for: NickRule,
    now: int,
) -> Profile:
    row = ProfileRow(
        profileid=profileid,
        userid=userid,
        gamecd=game,
        uniquenick=nick_for(None, profileid, ""),
        lastname="",
        firstname="",
        nick="",
        email="",
        partnerid="",
        updated_at=now,
    )
    session.add(row)
    return _profile(row)


def _move_profile(
    session: Session,
    current: ProfileRow,
    profileid: int,
    nick_for: NickRule,
    now: int,
) -> Profile:
    """Give an existing row its id and nick. Friend links follow a moved id."""
    stored = _profile(current)
    old = int(current.profileid)
    if old != profileid:
        _retarget_buddies(session, old, profileid)
    nick = nick_for(old, profileid, stored.uniquenick)
    values: dict[str, object] = {"profileid": profileid, "updated_at": now}
    if nick != stored.uniquenick:
        values["uniquenick"] = nick
    session.execute(
        update(ProfileRow)
        .where(ProfileRow.userid == current.userid, ProfileRow.gamecd == current.gamecd)
        .values(**values)
    )
    return replace(stored, profileid=str(profileid), uniquenick=nick)


def _unstored_profile(userid: str, game: str, requested: int | None, nick_for: NickRule) -> Profile:
    """The answer for a userid the database cannot hold."""
    return Profile(
        profileid="" if requested is None else str(requested),
        userid=userid,
        gamecd=game,
        uniquenick="" if requested is None else nick_for(None, requested, ""),
        lastname="",
        firstname="",
        nick="",
        email="",
        partnerid="",
    )


def _find_record(
    session: Session,
    gamecd: str,
    kind: str,
    owner: int,
    slot: str,
) -> RecordRow | None:
    return session.scalar(
        select(RecordRow).where(
            RecordRow.gamecd == _key(gamecd),
            RecordRow.kind == _key(kind),
            RecordRow.owner_profileid == owner,
            RecordRow.slot == _key(slot, limit=64),
        )
    )


def _ensure_account(session: Session, userid: int, now: int) -> None:
    statement = _dialect_insert(session)(Account).values(userid=userid, created_at=now)
    session.execute(statement.on_conflict_do_nothing(index_elements=["userid"]))


def _retarget_buddies(session: Session, old: int, new: int) -> None:
    """Point friend links at a profile id that just moved."""
    rows = session.scalars(
        select(Buddy).where((Buddy.owner_profileid == old) | (Buddy.friend_profileid == old))
    ).all()
    pairs = [
        (
            new if row.owner_profileid == old else int(row.owner_profileid),
            new if row.friend_profileid == old else int(row.friend_profileid),
        )
        for row in rows
    ]
    for row in rows:
        session.delete(row)
    session.flush()
    for owner, friend in pairs:
        if owner == friend:
            continue
        statement = _dialect_insert(session)(Buddy).values(
            owner_profileid=owner,
            friend_profileid=friend,
        )
        session.execute(
            statement.on_conflict_do_nothing(
                index_elements=["owner_profileid", "friend_profileid"]
            )
        )


def _row_id(text: str) -> int | None:
    """The number, when ``text`` is one a signed 64-bit column can hold."""
    if not text.isascii() or not text.isdecimal() or len(text) > 19:
        return None
    value = int(text)
    return value if value <= COLUMN_MAX else None


def _requested_profile_id(profileid: str) -> int | None:
    """The id the console sent, when it fits in the range the console stores."""
    value = _row_id(profileid)
    if value is not None and 1 <= value <= PROFILE_MAX:
        return value
    return None


def _unused_profile_id(session: Session) -> int:
    """A profile id in the range the console can store, not used yet."""
    seed = int.from_bytes(hashlib.md5(str(time.time_ns()).encode()).digest()[:4], "big")
    candidate = seed & PROFILE_MAX or 1
    for _ in range(1024):
        taken = session.get(ProfileRow, candidate)
        if taken is None:
            return candidate
        candidate = candidate + 1 if candidate < PROFILE_MAX else 1
    raise ValueError("no free profile id")


def _dialect_insert(session: Session) -> Any:
    if session.get_bind().dialect.name == "postgresql":
        return postgres_insert
    return sqlite_insert


def _statements(script: str) -> list[str]:
    lines: list[str] = []
    for line in script.splitlines():
        comment = line.find("--")
        if comment >= 0:
            line = line[:comment]
        lines.append(line)
    return [part.strip() for part in "\n".join(lines).split(";") if part.strip()]


def _key(value: str, limit: int = _MAX_KEY) -> str:
    cleaned = "".join(char for char in value if 32 <= ord(char) < 127)
    return cleaned[:limit]


def _profile(row: ProfileRow) -> Profile:
    return Profile(
        profileid=str(row.profileid),
        userid=str(row.userid),
        gamecd=row.gamecd,
        uniquenick=row.uniquenick,
        lastname=row.lastname,
        firstname=row.firstname,
        nick=row.nick,
        email=row.email,
        partnerid=row.partnerid,
    )


def _record(row: RecordRow) -> Record:
    return Record(
        gamecd=row.gamecd,
        kind=row.kind,
        owner_profileid=str(row.owner_profileid),
        slot=row.slot,
        label=row.label,
        payload=bytes(row.payload),
        updated_at=int(row.updated_at),
    )
