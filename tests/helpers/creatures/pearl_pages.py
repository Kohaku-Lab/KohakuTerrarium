"""The routes of the pearls' page and of a resume, over the service of one server."""

from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI

from kohakuterrarium.api import deps
from kohakuterrarium.api.answers.errors import add_error_handlers
from kohakuterrarium.api.routes.persistence import pearls
from kohakuterrarium.api.routes.persistence.resume import resume
from kohakuterrarium.api.routes.sessions_v2.creatures import pearls as creature_pearls


@asynccontextmanager
async def pearl_pages(one):
    """A client of these routes for the server ``one`` of ``host_and_worker``."""
    app = FastAPI()
    add_error_handlers(app)
    app.dependency_overrides[deps.get_service] = lambda: one.service
    app.dependency_overrides[deps.resolve_request_session_dir] = lambda: one.sessions
    app.include_router(pearls.router, prefix="/api/pearls")
    app.include_router(resume.router, prefix="/api/sessions")
    app.include_router(creature_pearls.router, prefix="/api/sessions")
    transport = httpx.ASGITransport(app=app)
    deps.set_service(one.service)
    async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
        try:
            yield http
        finally:
            deps.set_service(None)
