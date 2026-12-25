"""``/accounts``."""

from __future__ import annotations

from fastapi import APIRouter, Response

from server.admin import schemas
from server.services.account.admin import AccountAdmin, AccountView


def router(admin: AccountAdmin) -> APIRouter:
    routes = APIRouter(prefix="/accounts")

    @routes.get("/{userid}", response_model=schemas.Account)
    def account(userid: str) -> AccountView:
        return admin.account(userid)

    @routes.patch("/{userid}", response_model=schemas.Account)
    def rename(userid: str, body: schemas.AccountPatch) -> AccountView:
        return admin.rename_account(userid, body.label)

    @routes.delete("/{userid}", status_code=204)
    def delete(userid: str) -> Response:
        admin.delete_account(userid)
        return Response(status_code=204)

    return routes
