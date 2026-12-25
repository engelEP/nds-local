"""``/profiles`` and the friend list of one profile."""

from __future__ import annotations

from fastapi import APIRouter, Response

from server.admin import schemas
from server.services.account.admin import AccountAdmin, FriendView, ProfileView


def router(admin: AccountAdmin) -> APIRouter:
    routes = APIRouter(prefix="/profiles/{profileid}")

    @routes.get("", response_model=schemas.Profile)
    def profile(profileid: str) -> ProfileView:
        return admin.profile(profileid)

    @routes.patch("", response_model=schemas.Profile)
    def edit(profileid: str, body: schemas.ProfilePatch) -> ProfileView:
        return admin.edit_profile(profileid, body.model_dump(exclude_unset=True))

    @routes.delete("", status_code=204)
    def delete(profileid: str) -> Response:
        admin.delete_profile(profileid)
        return Response(status_code=204)

    @routes.get("/friends", response_model=list[schemas.Friend])
    def friends(profileid: str) -> list[FriendView]:
        return admin.friends(profileid)

    @routes.post("/friends", status_code=201, response_model=schemas.Friend)
    def add_friend(profileid: str, body: schemas.FriendAdd) -> FriendView:
        return admin.add_friend(profileid, body.friend)

    @routes.delete("/friends/{friend_id}", status_code=204)
    def remove_friend(profileid: str, friend_id: str) -> Response:
        admin.remove_friend(profileid, friend_id)
        return Response(status_code=204)

    return routes
