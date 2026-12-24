"""Routes that are read when they are first used keep what their routers demand."""

from fastapi import Depends, HTTPException
from fastapi.testclient import TestClient

from kohakuterrarium.api.routing import Api, Router


def _refuse():
    raise HTTPException(403, "administrators only")


def test_a_guard_holds_wherever_it_was_put():
    async def lifespan(_app):
        yield

    def answers(router):
        @router.get("/{number}")
        async def read(number: int):
            return number

        return router

    guarded = Router()
    guarded.include_router(
        answers(Router(dependencies=[Depends(_refuse)])), prefix="/a"
    )
    outer = Router(prefix="/outer", dependencies=[Depends(_refuse)])
    outer.include_router(answers(Router()), prefix="/b")
    app = Api(lifespan=lifespan)
    app.include_router(guarded, prefix="/api")
    app.include_router(outer, prefix="/api")
    app.include_router(
        answers(Router()), prefix="/api/c", dependencies=[Depends(_refuse)]
    )
    app.include_router(answers(Router()), prefix="/api/open")
    client = TestClient(app)
    for guarded_path in ("/api/a/1", "/api/outer/b/1", "/api/c/1"):
        assert client.get(guarded_path).status_code == 403
    assert client.get("/api/open/7").json() == 7
    assert client.get("/api/open/seven").status_code == 422
    assert client.post("/api/open/7").status_code == 405
