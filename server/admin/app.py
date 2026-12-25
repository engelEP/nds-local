"""The FastAPI application of the admin panel."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI

from server.admin import errors
from server.admin.context import AdminContext
from server.admin.routes import accounts, dragon_quest, games, profiles, server
from server.admin.security import LocalOnly
from server.admin.static import WebPage
from server.services.account.admin import AccountAdmin


def create_app(context: AdminContext, web_dir: Path) -> FastAPI:
    # The documentation pages load their scripts from a CDN, and nothing reads the schema.
    app = FastAPI(
        title="nds-local admin",
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        redirect_slashes=False,
    )
    admin = AccountAdmin(context.players, context.games)
    for router in (
        accounts.router(admin),
        profiles.router(admin),
        dragon_quest.router(context),
        games.router(admin),
        server.router(context),
    ):
        app.include_router(router, prefix="/api")
    # Reached only when no route matches, so a wrong method on a route stays 405.
    app.router.default = WebPage(web_dir)
    errors.install(app)
    # Added last, so it looks at a request first.
    app.add_middleware(LocalOnly)
    return app
