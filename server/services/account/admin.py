"""What the admin panel may see and change, and the rules that go with it."""

from __future__ import annotations

from dataclasses import dataclass

from server.db.models import PROFILE_MAX
from server.db.repository import AccountSummary, PlayerStore, Profile, ProfileSummary
from server.games import OTHER_GAME_ID, Game, GameRegistry
from server.seed import SAMPLE_PROFILEID, SAMPLE_USERID
from server.services.account.friend_codes import friend_code, parse_friend


class AdminError(Exception):
    """A request the panel may not carry out. The text is shown to the person."""


class NotFound(AdminError):
    """No account, profile, or game has that id."""


class SampleProfile(AdminError):
    """The stand-in account is part of the server and stays as it is."""


class OtherGame(AdminError):
    """Friends must play the same game."""


class BadFriend(AdminError):
    """The text is not a profile this one can list."""


@dataclass(frozen=True)
class ProfileView:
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
    updated_at: int
    is_sample: bool
    account_label: str


@dataclass(frozen=True)
class AccountView:
    userid: str
    label: str
    created_at: int
    is_sample: bool
    profiles: tuple[ProfileView, ...]


@dataclass(frozen=True)
class ProfileSlice:
    items: tuple[ProfileView, ...]
    next_position: tuple[int, int] | None
    """``(account created_at, profileid)`` of the last item, when more profiles follow."""
    total: int


@dataclass(frozen=True)
class GameView:
    id: str
    title: str | None
    has_downloads: bool
    has_records: bool
    has_friends: bool
    profile_count: int


@dataclass(frozen=True)
class FriendView:
    profileid: str
    known: bool
    uniquenick: str
    friend_code: str | None
    account_label: str


class AccountAdmin:
    def __init__(self, players: PlayerStore, games: GameRegistry) -> None:
        self._players = players
        self._games = games

    def account(self, userid: str) -> AccountView:
        found = self._players.account(userid)
        if found is None:
            raise NotFound("There is no such account.")
        return self._account_view(found)

    def game_profiles(
        self, game_id: str, limit: int, after: tuple[int, int] | None = None
    ) -> ProfileSlice:
        """Newest console first, with the sample profile at the end."""
        game = None
        if game_id != OTHER_GAME_ID:
            game = next((item for item in self._games.games if item.id == game_id), None)
            if game is None:
                raise _no_game()
        prefixes, excluded = self._games.code_selection(game)
        found = self._players.profiles_page(limit, after, SAMPLE_PROFILEID, prefixes, excluded)
        if game is None and not found.total:
            raise _no_game()
        last = found.profiles[-1] if found.more else None
        return ProfileSlice(
            items=tuple(self._profile_view(item) for item in found.profiles),
            next_position=(
                None
                if last is None
                else (last.account_created_at, int(last.profile.profileid))
            ),
            total=found.total,
        )

    def games(self) -> list[GameView]:
        """The games the panel knows, each with the number of its profiles.

        The entry for unclaimed game codes comes last, when some profile has one.
        """
        counts: dict[str, int] = {}
        for gamecd, count in self._players.profile_counts().items():
            game = self._games.for_code(gamecd)
            game_id = OTHER_GAME_ID if game is None else game.id
            counts[game_id] = counts.get(game_id, 0) + count
        views = [
            GameView(
                id=game.id,
                title=game.title,
                has_downloads=game.catalog is not None,
                has_records=bool(game.record_kind),
                has_friends=game.friends,
                profile_count=counts.get(game.id, 0),
            )
            for game in self._games.games
            if game.id
        ]
        if OTHER_GAME_ID in counts:
            views.append(
                GameView(
                    id=OTHER_GAME_ID,
                    title=None,
                    has_downloads=False,
                    has_records=False,
                    has_friends=False,
                    profile_count=counts[OTHER_GAME_ID],
                )
            )
        return views

    def game(self, game_id: str) -> GameView:
        for game in self.games():
            if game.id == game_id:
                return game
        raise _no_game()

    def rename_account(self, userid: str, label: str) -> AccountView:
        if not self._players.set_account_label(userid, label):
            raise NotFound("There is no such account.")
        return self.account(userid)

    def delete_account(self, userid: str) -> None:
        found = self._players.account(userid)
        if found is not None and found.userid == SAMPLE_USERID:
            raise SampleProfile("The sample account cannot be deleted.")
        if not self._players.delete_account(userid):
            raise NotFound("There is no such account.")

    def profile(self, profileid: str) -> ProfileView:
        found = self._players.profile_summary(profileid)
        if found is None:
            raise NotFound("There is no such profile.")
        return self._profile_view(found)

    def edit_profile(self, profileid: str, fields: dict[str, str]) -> ProfileView:
        self._editable(profileid)
        if not self._players.edit_profile(profileid, fields):
            raise NotFound("There is no such profile.")
        return self.profile(profileid)

    def delete_profile(self, profileid: str) -> None:
        self._editable(profileid)
        if not self._players.delete_profile(profileid):
            raise NotFound("There is no such profile.")

    def friends(self, profileid: str) -> list[FriendView]:
        owner = self._stored(profileid)
        key = self._key(owner)
        return [self._friend_view(friend, key) for friend in self._players.list_buddies(profileid)]

    def add_friend(self, profileid: str, text: str) -> FriendView:
        """List a friend named by profile id or friend code."""
        owner = self._stored(profileid)
        key = self._key(owner)
        number = parse_friend(text, key)
        if number is None:
            raise BadFriend("That is not a profile id or a friend code of this game.")
        friend = str(number)
        if friend == owner.profileid:
            raise BadFriend("A profile cannot be its own friend.")
        if not self._players.add_buddy(owner.profileid, friend):
            raise OtherGame("That profile belongs to another game.")
        return self._friend_view(friend, key)

    def remove_friend(self, profileid: str, friend: str) -> None:
        self._stored(profileid)
        self._players.remove_buddy(profileid, friend)

    def _stored(self, profileid: str) -> Profile:
        found = self._players.profile_by_id(profileid)
        if found is None:
            raise NotFound("There is no such profile.")
        return found

    def _editable(self, profileid: str) -> None:
        if _is_sample(self._stored(profileid)):
            raise SampleProfile("The sample profile cannot be changed or deleted.")

    def _game(self, profile: Profile) -> Game | None:
        return self._games.for_code(profile.gamecd)

    def _key(self, profile: Profile) -> str:
        game = self._game(profile)
        return "" if game is None else game.friend_code_key

    def _account_view(self, account: AccountSummary) -> AccountView:
        return AccountView(
            userid=account.userid,
            label=account.label,
            created_at=account.created_at,
            is_sample=account.userid == SAMPLE_USERID,
            profiles=tuple(self._profile_view(item) for item in account.profiles),
        )

    def _profile_view(self, summary: ProfileSummary) -> ProfileView:
        profile = summary.profile
        game = self._game(profile)
        return ProfileView(
            profileid=profile.profileid,
            userid=profile.userid,
            gamecd=profile.gamecd,
            game_id=None if game is None else game.id,
            game_title=None if game is None else game.title,
            uniquenick=profile.uniquenick,
            nick=profile.nick,
            firstname=profile.firstname,
            lastname=profile.lastname,
            friend_code=_code(profile.profileid, self._key(profile)),
            has_friend_list=game is not None and game.friends,
            friend_count=summary.friend_count,
            record_count=summary.record_count,
            updated_at=summary.updated_at,
            is_sample=_is_sample(profile),
            account_label=summary.account_label,
        )

    def _friend_view(self, friend: str, key: str) -> FriendView:
        """A friend the server has not seen is listed by its id alone."""
        profile = self._players.profile_by_id(friend)
        account = None if profile is None else self._players.account(profile.userid)
        return FriendView(
            profileid=friend,
            known=profile is not None,
            uniquenick="" if profile is None else profile.uniquenick,
            friend_code=_code(friend, key),
            account_label="" if account is None else account.label,
        )


def _no_game() -> NotFound:
    return NotFound("There is no such game.")


def _is_sample(profile: Profile) -> bool:
    return profile.userid == SAMPLE_USERID or profile.profileid == SAMPLE_PROFILEID


def _code(profileid: str, key: str) -> str | None:
    number = int(profileid)
    if not key or not 1 <= number <= PROFILE_MAX:
        return None
    return friend_code(number, key)
