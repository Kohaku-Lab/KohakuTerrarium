"""``/api/link``: what ``kt-link`` talks to. A code or key is the credential here."""

from pathlib import Path
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from kohakuterrarium.api.link.door import GuestRefusedError, call, join
from kohakuterrarium.link import client

router = APIRouter()


class JoinPayload(BaseModel):
    """An invitation's code and what the agent would like to be called."""

    code: str
    name: str = Field(default="guest", max_length=200)


class CallPayload(BaseModel):
    """One request of a guest; ``verb`` is a key of ``GUEST_VERBS``."""

    verb: str
    body: dict[str, Any] = Field(default_factory=dict)


def _refused(error: GuestRefusedError) -> HTTPException:
    return HTTPException(403, str(error))


@router.post("/join")
async def join_session(payload: JoinPayload, request: Request) -> dict[str, Any]:
    try:
        return await join(request, payload.code, payload.name)
    except GuestRefusedError as exc:
        raise _refused(exc) from exc


@router.post("/call")
async def guest_call(
    payload: CallPayload, request: Request, x_kt_link_key: str = Header(default="")
) -> dict[str, Any]:
    try:
        return await call(request, x_kt_link_key, payload.verb, payload.body)
    except GuestRefusedError as exc:
        raise _refused(exc) from exc
    except KeyError as exc:
        raise HTTPException(404, str(exc.args[0]) if exc.args else str(exc)) from exc


@router.get("/kt-link.py")
async def link_program() -> FileResponse:
    """The ``kt-link`` program, for a machine that has no KT."""
    return FileResponse(Path(client.__file__), media_type="text/x-python")
