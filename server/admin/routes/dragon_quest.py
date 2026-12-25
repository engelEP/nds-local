"""``/dragon-quest``."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from server.admin import schemas
from server.admin.context import AdminContext
from server.admin.paging import Page, PageQuery
from server.games.dq9 import SHOP_COUNT, DragonQuest9Catalog, ShopWeek


def router(context: AdminContext) -> APIRouter:
    routes = APIRouter(prefix="/dragon-quest")

    def catalog() -> DragonQuest9Catalog:
        for found in context.games.catalogs:
            if isinstance(found, DragonQuest9Catalog):
                return found
        raise HTTPException(404)

    @routes.get("/weeks", response_model=Page[schemas.Week])
    def weeks(paging: PageQuery) -> Page[ShopWeek]:
        return paging.page(SHOP_COUNT, catalog().shop_weeks)

    @routes.get("/weeks/current", response_model=schemas.Week)
    def current() -> ShopWeek:
        return catalog().shop_weeks(count=1)[0]

    return routes
