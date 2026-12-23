"""Answer requests for API routes this version does not have.

A page of another version tells by the header, which holds this server's
version, that a route is missing here, and not something it asked for.
"""

from fastapi import FastAPI, WebSocket
from fastapi.responses import JSONResponse
from starlette.convertors import StringConvertor, register_url_convertor
from starlette.types import Receive, Scope, Send

from kohakuterrarium import __version__

UNKNOWN_ROUTE_HEADER = "X-KT-Unknown-Route"


class PageConvertor(StringConvertor):
    """``{name:page}``: any path that is not one of the API."""

    regex = "(?!(?:api|ws)/).*"


register_url_convertor("page", PageConvertor())


def answer_unknown_routes(app: FastAPI) -> None:
    """Have ``app`` answer what no route takes below ``/api`` and ``/ws``."""
    not_found = app.router.default

    async def default(scope: Scope, receive: Receive, send: Send) -> None:
        if not scope["path"].startswith(("/api/", "/ws/")):
            return await not_found(scope, receive, send)
        answer = JSONResponse(
            {"detail": "Not Found"},
            status_code=404,
            headers={UNKNOWN_ROUTE_HEADER: __version__},
        )
        if scope["type"] == "http":
            return await answer(scope, receive, send)
        socket = WebSocket(scope, receive, send)
        if "websocket.http.response" in scope.get("extensions", {}):
            return await socket.send_denial_response(answer)
        await socket.close()

    app.router.default = default
