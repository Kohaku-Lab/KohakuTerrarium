"""A task that ``kt resume --task`` gives to a session which this server runs."""

import asyncio
import json
from collections.abc import AsyncIterator
from typing import Any

from fastapi import Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from kohakuterrarium.api.deps import get_command_authority, get_service
from kohakuterrarium.api.routes.sessions_v2._helpers import machine_of
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import error_text
from kohakuterrarium.studio.attach.session_creature import find_spoken_to
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.limited import typing_as
from kohakuterrarium.terrarium.service.node.stream import NodeStream
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.utils.language import DEFAULT
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

router = Router()

# How often it is looked whether the caller is still there.
_LOOK_SECONDS = 1.0
# The caller hears something this often, so that it can tell a silent server.
_SIGN_SECONDS = 10.0


class TaskOrder(BaseModel):
    """The task and its limits, those of ``Order``; ``background_wait`` may be ``"inf"``."""

    text: str = Field(min_length=1)
    timeout: float | None = None
    background_wait: float | None = None
    commands: bool = True
    language: str = DEFAULT


@router.post("/{session_id}/task")
async def give_task(
    session_id: str,
    order: TaskOrder,
    request: Request,
    service: TerrariumService = Depends(get_service),
    authority: CommandAuthority = Depends(get_command_authority),
) -> StreamingResponse:
    """Have the creature a user would talk to work on a task.

    The answer is lines of JSON: the ``news`` of the work, ``{"ping": true}`` while there
    is none, and last ``done`` with the answer and what the task used, or ``lost`` with the
    reason. The work stops when the caller leaves.
    """
    creature = await find_spoken_to(service, session_id)
    if creature is None:
        raise HTTPException(404, f"session {session_id!r} not found")
    rights = authority.on(await machine_of(service, creature.creature_id))
    args = {
        "creature_id": creature.creature_id,
        "order": order.model_dump(exclude={"language"}),
        "authority": rights.identity(),
        "language": order.language,
    }
    with typing_as(authority):
        stream = await service.node_stream(
            "creatures.task", args, creature=creature.creature_id
        )
    return StreamingResponse(
        _lines(stream, request),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


async def _lines(stream: NodeStream, request: Request) -> AsyncIterator[str]:
    coming: asyncio.Task[dict[str, Any] | None] | None = None
    silent = 0.0
    async with stream:
        try:
            while not await request.is_disconnected():
                coming = coming or asyncio.ensure_future(anext(stream, None))
                await asyncio.wait({coming}, timeout=_LOOK_SECONDS)
                if not coming.done():
                    silent += _LOOK_SECONDS
                    if silent >= _SIGN_SECONDS:
                        silent = 0.0
                        yield _line({"ping": True})
                    continue
                frame, coming, silent = coming.result(), None, 0.0
                if frame is None:
                    return
                yield _line(frame)
        except Exception as exc:  # noqa: BLE001 - the answer has begun already
            logger.warning("a task broke off", error=str(exc))
            yield _line({"lost": error_text(exc)})
        finally:
            if coming is not None:
                coming.cancel()


def _line(frame: dict[str, Any]) -> str:
    return json.dumps(frame, ensure_ascii=False) + "\n"


__all__ = ["router"]
