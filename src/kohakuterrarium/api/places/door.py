"""The door for machines that call: ``/hand/<code>`` and the line behind it."""

import re
from typing import Any

from starlette.datastructures import QueryParams
from starlette.responses import FileResponse, PlainTextResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from kohakuterrarium.hypha.calling.desk import CallDesk
from kohakuterrarium.hypha.calling.script import script_for
from kohakuterrarium.hypha.errors import LineError
from kohakuterrarium.hypha.lines.called import CALLERS, CalledLine
from kohakuterrarium.hypha.lines.line import NoPythonError
from kohakuterrarium.hypha.lines.python import archive
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

DOOR = "/hand/"
_FETCH = re.compile(r"/hand/([\w-]{16,64})")
_LINE = re.compile(r"/hand/([\w-]{16,64})/line")
_PYTHON = re.compile(r"/hand/([\w-]{16,64})/python/(\w{1,20})/(\w{1,20})/(gnu|musl)")
_OVER = "echo 'This line has run out. Copy a new one from KohakuTerrarium.'; exit 1\n"
_NOT_IN_A_NAME = re.compile(r"[^A-Za-z0-9_.-]+")


class _Pipe:
    """What a line writes to a caller."""

    def __init__(self, send: Send) -> None:
        self._send = send
        self._closed = False

    async def send(self, data: bytes) -> None:
        await self._send({"type": "websocket.send", "bytes": data})

    async def close(self, code: int) -> None:
        if not self._closed:
            self._closed = True
            try:
                await self._send({"type": "websocket.close", "code": code})
            except (OSError, RuntimeError):
                pass


class HandDoor:
    """The outermost part of the app: answers its own paths and passes the rest on."""

    def __init__(self, app: ASGIApp, desk: CallDesk) -> None:
        self._app, self._desk = app, desk

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        path = scope.get("path", "")
        if scope["type"] not in ("http", "websocket") or not path.startswith(DOOR):
            await self._app(scope, receive, send)
        elif scope["type"] == "websocket":
            await self._line(scope, receive, send)
        else:
            await (await self._fetch(scope))(scope, receive, send)

    async def _fetch(self, scope: Scope) -> Response:
        if scope["method"] != "GET":
            return Response(status_code=405)
        path = scope["path"]
        if found := _FETCH.fullmatch(path):
            address = self._desk.address_of(found[1])
            if self._desk.state(found[1]) != "waiting":
                return PlainTextResponse(_OVER)
            return PlainTextResponse(script_for(address, found[1]))
        found = _PYTHON.fullmatch(path)
        if found is None or self._desk.state(found[1]) != "waiting":
            return Response(status_code=404)
        try:
            return FileResponse(await archive(NoPythonError(*found.groups()[1:])))
        except LineError as error:
            return PlainTextResponse(str(error), 404)

    async def _line(self, scope: Scope, receive: Receive, send: Send) -> None:
        await receive()
        found = _LINE.fullmatch(scope["path"])
        entry = self._desk.let_in(found[1]) if found else None
        if entry is None:
            logger.warning("A machine called with a code that is not valid")
            await send({"type": "websocket.close", "code": 4404})
            return
        name, token = entry
        again = found[1] == token
        asked = QueryParams(scope.get("query_string", b"")).get("name", "")
        name = name or _NOT_IN_A_NAME.sub("-", asked).strip("-.")[:40] or "computer"
        line = CalledLine(name, _Pipe(send))
        called = CALLERS.add(line, again=again)
        self._desk.called(token, called)
        headers = [(b"x-kt-again", token.encode())]
        await send({"type": "websocket.accept", "headers": headers})
        logger.info("A machine calls", machine=called)
        try:
            await self._carry(line, receive)
        finally:
            line.end()
            CALLERS.drop(line)
            logger.info("A machine calls no more", machine=called)

    async def _carry(self, line: CalledLine, receive: Receive) -> None:
        while not line.over.is_set():
            message: dict[str, Any] = await receive()
            if message["type"] == "websocket.disconnect":
                return
            if data := message.get("bytes"):
                line.feed(data)


__all__ = ["DOOR", "HandDoor"]
