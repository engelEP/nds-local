"""Tables shared by every game. The migrations freeze this shape."""

from __future__ import annotations

from sqlalchemy import BigInteger, ForeignKey, Integer, LargeBinary, Text, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column

PROFILE_MAX = 0x7FFFFFFF
"""The highest profile id a console can store."""

COLUMN_MAX = 2**63 - 1
"""The highest number a ``BigInteger`` column holds."""


class Base(DeclarativeBase):
    """Metadata Alembic compares against the database."""


class Account(Base):
    __tablename__ = "accounts"

    userid: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    created_at: Mapped[int] = mapped_column(BigInteger)
    label: Mapped[str] = mapped_column(Text, default="", server_default="")


class ProfileRow(Base):
    __tablename__ = "profiles"
    __table_args__ = (UniqueConstraint("userid", "gamecd", name="uq_profiles_userid_gamecd"),)

    profileid: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    userid: Mapped[int] = mapped_column(BigInteger, ForeignKey("accounts.userid"))
    gamecd: Mapped[str] = mapped_column(Text)
    uniquenick: Mapped[str] = mapped_column(Text, default="", server_default="")
    lastname: Mapped[str] = mapped_column(Text, default="", server_default="")
    firstname: Mapped[str] = mapped_column(Text, default="", server_default="")
    nick: Mapped[str] = mapped_column(Text, default="", server_default="")
    email: Mapped[str] = mapped_column(Text, default="", server_default="")
    partnerid: Mapped[str] = mapped_column(Text, default="", server_default="")
    updated_at: Mapped[int] = mapped_column(BigInteger)


class RecordRow(Base):
    __tablename__ = "records"
    __table_args__ = (
        UniqueConstraint(
            "gamecd",
            "kind",
            "owner_profileid",
            "slot",
            name="uq_records_slot",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    gamecd: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(Text)
    owner_profileid: Mapped[int] = mapped_column(
        BigInteger,
        ForeignKey("profiles.profileid", onupdate="CASCADE"),
    )
    slot: Mapped[str] = mapped_column(Text, default="", server_default="")
    label: Mapped[str] = mapped_column(Text, default="", server_default="")
    payload: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[int] = mapped_column(BigInteger)
    updated_at: Mapped[int] = mapped_column(BigInteger)


class Buddy(Base):
    __tablename__ = "buddies"

    owner_profileid: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    friend_profileid: Mapped[int] = mapped_column(BigInteger, primary_key=True)


class Setting(Base):
    """A value the server keeps across restarts."""

    __tablename__ = "settings"

    key: Mapped[str] = mapped_column(Text, primary_key=True)
    value: Mapped[str] = mapped_column(Text)
