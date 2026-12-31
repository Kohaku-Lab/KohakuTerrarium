"""Zhipu and Z.ai on a loopback port: the account behind a GLM Coding Plan key."""

from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, Response

from kohakuterrarium.studio.identity.glm.account import HOSTS
from tests.helpers.network.local_server import lead_hosts_to, serving


def said(data: Any) -> dict[str, Any]:
    return {"code": 200, "msg": "操作成功", "data": data, "success": True}


def refuses(message: str, code: int = 500) -> dict[str, Any]:
    """A refusal as the service words it, which comes with HTTP 200."""
    return {"code": code, "msg": message, "success": False}


def card(record: int, expires: Any, available: bool = True) -> dict[str, Any]:
    return {
        "recordId": record,
        "grantType": "DIRECT",
        "expireTime": expires,
        "available": available,
    }


class FakeGlm:
    """Accepts ``key``; a used card is gone from its lists."""

    def __init__(self) -> None:
        self.key = "glm-key"
        self.limits: list[dict[str, Any]] = []
        self.team_limits: list[dict[str, Any]] = []
        self.five_hour: list[dict[str, Any]] = []
        self.week: list[dict[str, Any]] = []
        # What the next use of a card is answered instead: a body, or an HTTP status.
        self.next_use: dict[str, Any] | int | None = None
        # The body of every request to use a card, and the hosts that were asked.
        self.used: list[dict[str, Any]] = []
        self.hosts: set[str] = set()

    def app(self) -> FastAPI:
        app = FastAPI()

        @app.middleware("http")
        async def signed_in(request: Request, call_next):
            self.hosts.add(request.headers["host"])
            if request.headers.get("authorization") != self.key:
                return JSONResponse(refuses("身份验证失败", 1000))
            return await call_next(request)

        @app.get("/api/monitor/usage/quota/limit")
        async def quota(type: str = ""):
            limits = self.team_limits if type == "2" else self.limits
            return said({"level": "pro", "limits": limits})

        @app.get("/api/biz/customer-package-reset/list")
        async def cards(targetType: str):
            assert targetType == "PERSONAL"
            return said({"fiveHourResets": self.five_hour, "weekResets": self.week})

        @app.post("/api/biz/customer-package-reset/use")
        async def use(request: Request):
            body = await request.json()
            self.used.append(body)
            answer, self.next_use = self.next_use, None
            if isinstance(answer, int):
                return Response(status_code=answer)
            if answer is not None:
                return answer
            kept = self.week if body["resetType"] == "WEEK" else self.five_hour
            kept[:] = [one for one in kept if one["recordId"] != body["recordId"]]
            return said(None)

        return app


@contextmanager
def fake_glm(monkeypatch) -> Iterator[FakeGlm]:
    """The addresses of a GLM Coding Plan lead to a local service."""
    fake = FakeGlm()
    with serving(fake.app()) as url:
        lead_hosts_to(monkeypatch, url, *HOSTS)
        yield fake
