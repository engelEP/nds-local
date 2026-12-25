"""``/games``."""

from __future__ import annotations

from fastapi import APIRouter

from server.admin import schemas
from server.admin.paging import Slice, SliceQuery
from server.services.account.admin import AccountAdmin, GameView, ProfileView


def router(admin: AccountAdmin) -> APIRouter:
    routes = APIRouter(prefix="/games")

    @routes.get("", response_model=list[schemas.Game])
    def games() -> list[GameView]:
        return admin.games()

    @routes.get("/{game_id}", response_model=schemas.Game)
    def game(game_id: str) -> GameView:
        return admin.game(game_id)

    @routes.get("/{game_id}/profiles", response_model=Slice[schemas.Profile])
    def profiles(game_id: str, slicing: SliceQuery) -> Slice[ProfileView]:
        position = slicing.after(2)
        after = None if position is None else (position[0], position[1])
        found = admin.game_profiles(game_id, slicing.limit, after)
        return slicing.slice(found.items, found.total, found.next_position)

    return routes
