"""A task for a creature that runs, answered once its work is done."""

import asyncio
import json
from collections.abc import AsyncIterator
from dataclasses import asdict

from fastapi import Depends
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from kohakuterrarium.api.deps import get_command_authority, get_service
from kohakuterrarium.api.routes.sessions_v2._helpers import (
    machine_of,
    resolve_creature_id,
)
from kohakuterrarium.api.routes.sessions_v2.creatures.chat import require_chat_workspace
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import error_text
from kohakuterrarium.studio.node import operations
from kohakuterrarium.terrarium.creature.authority import CommandAuthority
from kohakuterrarium.terrarium.service.limited import typing_as
from kohakuterrarium.terrarium.service.node.stream import NodeStream
from kohakuterrarium.terrarium.service.service import TerrariumService
from kohakuterrarium.terrarium.task.order import TaskOrder
from kohakuterrarium.utils.language import DEFAULT

operations.load()
router = Router()

# How often a line keeps the connection of a long task open.
_PING_SECONDS = 15.0


class GivenTask(BaseModel):
    """A ``TaskOrder``; ``background_wait`` may be ``"inf"``."""

    text: str
    timeout: float | None = None
    background_wait: float | None = None
    commands: bool = True
    language: str = DEFAULT


@router.post("/{session_id}/creatures/{creature_id}/task")
async def give_task(
    session_id: str,
    creature_id: str,
    body: GivenTask,
    service: TerrariumService = Depends(get_service),
    authority: CommandAuthority = Depends(get_command_authority),
) -> StreamingResponse:
    """Let a creature work on a task and wait for the answer, as lines of JSON.

    Each line is a piece of ``news`` (``waiting``, ``left``, ``outage``, ``returns``,
    ``question``, ``file``, ``failed``), ``{"ping": true}``, or the last one: ``done`` with
    the ``answer``, the ``status`` and what the task used, or ``lost`` with the reason.
    Closing the connection takes the task back.
    """
    cid = await resolve_creature_id(service, creature_id, session_id)
    await require_chat_workspace(service, cid)
    rights = authority.on(await machine_of(service, cid))
    given = body.model_dump(exclude={"language"})
    with typing_as(authority):
        stream = await service.node_stream(
            "sessions.task",
            {
                "creature_id": cid,
                "order": asdict(TaskOrder(**given)),
                "authority": rights.identity(),
                "language": body.language,
            },
            creature=cid,
        )
    return StreamingResponse(
        _lines(stream),
        media_type="application/x-ndjson",
        headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
    )


async def _lines(stream: NodeStream) -> AsyncIterator[str]:
    """The frames of ``stream``, with a ping while there is none."""
    coming = asyncio.ensure_future(anext(stream, None))
    try:
        while True:
            done, _ = await asyncio.wait({coming}, timeout=_PING_SECONDS)
            if not done:
                yield _line({"ping": True})
                continue
            frame = coming.result()
            if frame is None:
                return
            yield _line(frame)
            coming = asyncio.ensure_future(anext(stream, None))
    except Exception as exc:
        yield _line({"lost": error_text(exc)})
    finally:
        coming.cancel()
        await stream.aclose()


def _line(frame: dict) -> str:
    return json.dumps(frame, ensure_ascii=False) + "\n"


__all__ = ["router"]
