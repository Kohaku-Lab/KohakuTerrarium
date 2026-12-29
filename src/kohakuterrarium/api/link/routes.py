"""``/api/link``: what ``kt-link`` talks to. A code or key is the credential here."""

import asyncio
from collections.abc import Coroutine
from typing import Any, TypeVar
from uuid import uuid4

from fastapi import Header, HTTPException, Request
from fastapi.responses import Response
from pydantic import BaseModel, Field, ValidationError

from kohakuterrarium.api.link.door import GuestRefusedError, call, join
from kohakuterrarium.api.remote_access.pairing.body import read_at_most
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import error_text
from kohakuterrarium.link.one_file import one_file
from kohakuterrarium.utils.async_utils import end_tasks

router = Router()
_Payload = TypeVar("_Payload", bound=BaseModel)


# Nobody has shown a code before these bytes are read.
_MAX_JOIN = 16 * 1024
_MAX_CALL = 16 * 1024 * 1024
# The files of a call may take long on a slow line, but something has to come.
_CALL_SILENCE = 30


class JoinPayload(BaseModel):
    """An invitation's code and what the agent would like to be called."""

    code: str
    name: str = Field(default="guest", max_length=200)


class CallPayload(BaseModel):
    """One request of a guest; ``verb`` is a key of ``GUEST_VERBS``."""

    verb: str
    body: dict[str, Any] = Field(default_factory=dict)


async def _body_of_call(request: Request) -> bytes:
    """The body; one that is too long or stops coming is not read to its end."""
    parts, size, stream = [], 0, request.stream()
    while True:
        try:
            part = await asyncio.wait_for(anext(stream, None), _CALL_SILENCE)
        except asyncio.TimeoutError as exc:
            raise HTTPException(408, "The rest of this request did not come.") from exc
        if part is None:
            return b"".join(parts)
        size += len(part)
        if size > _MAX_CALL:
            raise HTTPException(413, "This request is too large.")
        parts.append(part)


def _parsed(body: bytes, model: type[_Payload]) -> _Payload:
    try:
        return model.model_validate_json(body)
    except ValidationError as exc:
        raise HTTPException(422, "This request cannot be read.") from exc


class _HungUpError(Exception):
    """The client is gone before it had an answer."""


async def _while_somebody_waits(
    request: Request, waits: asyncio.Event, work: Coroutine[Any, Any, dict[str, Any]]
) -> dict[str, Any]:
    """The result of ``work``. Once ``waits`` is set the client may hang up meanwhile."""

    async def hung_up() -> None:
        await waits.wait()
        while (await request.receive())["type"] != "http.disconnect":
            continue

    asked, gone = asyncio.ensure_future(work), asyncio.ensure_future(hung_up())
    try:
        await asyncio.wait({asked, gone}, return_when=asyncio.FIRST_COMPLETED)
        if not asked.done():
            raise _HungUpError
        return asked.result()
    finally:
        await end_tasks(asked, gone)


def _refused(error: GuestRefusedError) -> HTTPException:
    code = "link_void" if error.void else "link_refused"
    return HTTPException(403, {"code": code, "message": str(error)})


@router.post("/join")
async def join_session(request: Request) -> dict[str, Any]:
    body = await read_at_most(request, _MAX_JOIN)
    if body is None:
        raise HTTPException(413, "This request is too large, or comes too slowly.")
    payload = _parsed(body, JoinPayload)
    try:
        return await join(request, payload.code, payload.name)
    except GuestRefusedError as exc:
        raise _refused(exc) from exc


@router.post("/call")
async def guest_call(
    request: Request, x_kt_link_key: str = Header(default="")
) -> dict[str, Any]:
    waits, name = asyncio.Event(), uuid4().hex

    async def read() -> tuple[str, dict[str, Any]]:
        payload = _parsed(await _body_of_call(request), CallPayload)
        if payload.verb != "wait":
            return payload.verb, payload.body
        waits.set()
        return "wait", {**payload.body, "name": name}

    async def hang_up() -> tuple[str, dict[str, Any]]:
        return "hang_up", {"name": name}

    try:
        done = call(request, x_kt_link_key, read)
        try:
            return await _while_somebody_waits(request, waits, done)
        except _HungUpError:
            # Where the agent has its seat, maybe in another process, nobody knows yet.
            return await call(request, x_kt_link_key, hang_up)
    except GuestRefusedError as exc:
        raise _refused(exc) from exc
    except KeyError as exc:
        raise HTTPException(404, error_text(exc)) from exc


@router.get("/kt-link.py")
async def link_program() -> Response:
    """The ``kt-link`` program, for a machine that has no KT."""
    program = await asyncio.to_thread(one_file)
    return Response(program, media_type="text/x-python")
