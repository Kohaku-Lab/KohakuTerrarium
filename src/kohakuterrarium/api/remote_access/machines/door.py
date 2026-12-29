"""The machines' door: in front of the gate, and never a way to KT itself.

It answers the three paths of :mod:`kohakuterrarium.laboratory.pairing.address`, and only
while machines are let in at this address; every other request is passed on.
"""

import platform
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

from starlette.datastructures import Headers
from starlette.requests import Request
from starlette.responses import JSONResponse, PlainTextResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from kohakuterrarium.api.remote_access.entrance.gate import EntranceGate
from kohakuterrarium.api.remote_access.machines.line import LineConnection
from kohakuterrarium.api.remote_access.pairing.body import read_small_json
from kohakuterrarium.laboratory.pairing.address import LINE, START, WAIT
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.api.remote_access.machines.machines import Machines

logger = get_logger(__name__)

_NO_PAGE = (
    "Here a computer joins a KohakuTerrarium with the command that Settings > Machines "
    "shows, and no page of a browser does."
)
_HEADERS = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"}


class MachinesDoor:
    """ASGI app of an entrance that machines may use as well."""

    def __init__(
        self,
        inner: ASGIApp,
        gate: EntranceGate,
        machines: "Machines",
        is_on: Callable[[], bool],
    ) -> None:
        self._inner = inner
        self._gate = gate
        self._machines = machines
        self._is_on = is_on

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        await self._app_for(scope)(scope, receive, send)

    def _app_for(self, scope: Scope) -> ASGIApp:
        steps = {
            ("http", START): self._start,
            ("http", WAIT): self._wait,
            ("websocket", LINE): self._line,
        }
        mine = steps.get((scope["type"], scope.get("path", "")))
        if mine is None or self._gate.closing or not self._is_on():
            return self._inner
        headers = Headers(scope=scope)
        if not self._gate.is_for_here(headers):
            return self._inner
        # A page in a browser says where it is from; a machine is no page.
        if "origin" in headers:
            return PlainTextResponse(_NO_PAGE, 403)
        if scope["type"] == "http" and scope["method"] != "POST":
            return Response(status_code=405)
        return mine

    async def _body(self, scope: Scope, receive: Receive) -> dict[str, Any] | None:
        """The body of a step; None when the address closed while it came."""
        body = await read_small_json(Request(scope, receive))
        return None if self._gate.closing or not self._is_on() else body

    async def _start(self, scope: Scope, receive: Receive, send: Send) -> None:
        body = await self._body(scope, receive)
        if body is None:
            return await Response(status_code=503)(scope, receive, send)
        request = self._machines.claim(body, self._gate.address.origin)
        if request is None:
            logger.warning("A machine tried a pairing code that is not valid")
            answer = JSONResponse({"error": "code_not_valid"}, 401, _HEADERS)
        else:
            said = {"ticket": request.ticket, "number": request.number}
            answer = JSONResponse({**said, "host": platform.node()}, headers=_HEADERS)
        await answer(scope, receive, send)

    async def _wait(self, scope: Scope, receive: Receive, send: Send) -> None:
        body = await self._body(scope, receive)
        if body is None:
            return await Response(status_code=503)(scope, receive, send)
        origin = self._gate.address.origin
        said = await self._machines.look(str(body.get("ticket", "")), origin)
        code = 401 if said["state"] == "gone" else 200
        await JSONResponse(said, code, _HEADERS)(scope, receive, send)

    async def _line(self, scope: Scope, receive: Receive, send: Send) -> None:
        await receive()
        address = self._gate.address
        line = LineConnection(scope, receive, send, private=address.secure)
        await self._machines.serve(line, address.origin)


__all__ = ["MachinesDoor"]
