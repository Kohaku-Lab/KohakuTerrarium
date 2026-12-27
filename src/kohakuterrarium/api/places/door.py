"""The door for machines that call: ``/hand/<code>`` and the line behind it."""

import asyncio
import re

from starlette.datastructures import QueryParams
from starlette.responses import FileResponse, PlainTextResponse, Response
from starlette.types import ASGIApp, Receive, Scope, Send

from kohakuterrarium.errors import KTError
from kohakuterrarium.hypha.calling.desk import CallDesk
from kohakuterrarium.hypha.errors import LineError
from kohakuterrarium.terrarium.multi_node.service import HOST_NODE
from kohakuterrarium.terrarium.service.node.stream import NodeStream
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

script_for = deferred("kohakuterrarium.hypha.calling.script:script_for")
NoPythonError = deferred("kohakuterrarium.hypha.lines.line:NoPythonError")
archive = deferred("kohakuterrarium.hypha.lines.python:archive")

logger = get_logger(__name__)

DOOR = "/hand/"
_FETCH = re.compile(r"/hand/([\w-]{16,64})")
_KEY = re.compile(rb"[\w-]{16,64}")
_MARK = re.compile(r"[0-9a-f]{16}")
_PYTHON = re.compile(r"/hand/([\w-]{16,64})/python/(\w{1,20})/(\w{1,20})/(gnu|musl)")
_OVER = "echo 'This line has run out. Copy a new one from KohakuTerrarium.'; exit 1\n"
_NOT_IN_A_NAME = re.compile(r"[^A-Za-z0-9_.-]+")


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
            entry = self._desk.read(found[1])
            if entry is None or entry.used:
                return PlainTextResponse(_OVER)
            return PlainTextResponse(script_for(entry.address, found[1]))
        found = _PYTHON.fullmatch(path)
        if found is None or self._desk.state(found[1]) != "waiting":
            return Response(status_code=404)
        try:
            file = await archive(NoPythonError(*found.groups()[1:]))
            return FileResponse(file, media_type="application/gzip")
        except LineError as error:
            return PlainTextResponse(str(error), 404)

    async def _line(self, scope: Scope, receive: Receive, send: Send) -> None:
        await receive()
        # In a header, which no proxy writes into its log as it does with addresses.
        key = dict(scope["headers"]).get(b"x-kt-hand", b"")
        is_line = scope["path"] == f"{DOOR}line" and _KEY.fullmatch(key)
        entry = self._desk.let_in(key.decode()) if is_line else None
        if entry is None:
            logger.warning("A machine called with a code that is not valid")
            await send({"type": "websocket.close", "code": 4404})
            return
        again = key.decode() == entry.token
        asked = QueryParams(scope.get("query_string", b""))
        said = _NOT_IN_A_NAME.sub("-", asked.get("name", "")).strip("-.")[:40]
        mark = asked.get("mark", "")
        lent = {
            "name": entry.name or said or "computer",
            "again": again,
            "chosen": bool(entry.name),
            "mark": mark if _MARK.fullmatch(mark) else "",
        }
        try:
            stream = await entry.service().node_stream(
                "places.lend", lent, node=HOST_NODE
            )
        except KTError as error:
            logger.warning("A machine could not lend its hands", error=str(error))
            await send({"type": "websocket.close", "code": 1013})
            return
        name = stream.setup["name"]
        logger.info("A machine calls", machine=name)
        self._desk.called(entry.token, name)
        try:
            async with stream:
                await self._carry(stream, entry.token, receive, send)
        finally:
            self._desk.gone(entry.token)
        logger.info("A machine calls no more", machine=name)

    async def _carry(
        self, stream: NodeStream, token: str, receive: Receive, send: Send
    ) -> None:
        """Let the machine in and carry both ways until one side ends."""
        headers = [(b"x-kt-again", token.encode())]
        await send({"type": "websocket.accept", "headers": headers})
        coming = asyncio.create_task(self._bring(receive, stream))
        try:
            await self._take(stream, send)
        finally:
            coming.cancel()

    async def _bring(self, receive: Receive, stream: NodeStream) -> None:
        """Hand what the machine sends to the node."""
        while (message := await receive())["type"] != "websocket.disconnect":
            if data := message.get("bytes"):
                await stream.send({"data": data})
        await stream.send({"gone": True})

    async def _take(self, stream: NodeStream, send: Send) -> None:
        """Send the machine what the node has for it, until one of them ends."""
        code = 1001
        try:
            async for frame in stream:
                if data := frame.get("data"):
                    await send({"type": "websocket.send", "bytes": data})
                code = frame.get("close", code)
            await send({"type": "websocket.close", "code": code})
        except (OSError, RuntimeError, KTError) as error:
            logger.info("The line of a machine broke", error=str(error))


__all__ = ["DOOR", "HandDoor"]
