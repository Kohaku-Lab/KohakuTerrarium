"""What a user says, and what is read to them.

``POST /api/voice/hear`` writes a recording down; ``GET /api/voice/voices`` and
``POST /api/voice/say`` are the voices that packages bring.
"""

import asyncio
import json
from typing import Any

from fastapi import Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field, ValidationError

from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.llm.voice.service import VoiceError
from kohakuterrarium.utils.deferred import deferred

write_down = deferred("kohakuterrarium.studio.voice.heard:write_down")
read_aloud = deferred("kohakuterrarium.studio.voice.spoken:read_aloud")
voices = deferred("kohakuterrarium.studio.voice.spoken:voices")

router = Router(dependencies=[Depends(get_service)])

# An hour of sound.
MOST_BYTES = 120_000_000
_STATUS = {"silent": 422, "too_long": 413, "too_many": 429, "unreachable": 502}


class SaidAlong(BaseModel):
    """What stands before the sound."""

    names: list[str] = Field(default_factory=list, max_length=500)
    folder: str = Field("", max_length=4096)
    language: str = Field("", max_length=20)
    model: str = Field("", max_length=256)


class SayBody(BaseModel):
    text: str = Field(max_length=20_000)
    voice: str = Field(max_length=256)
    language: str = Field("", max_length=20)


def _kind(sound: bytes) -> str:
    """The media type of a sound file, by its first bytes."""
    starts = {b"RIFF": "wav", b"OggS": "ogg", b"fLaC": "flac"}
    return f"audio/{starts.get(sound[:4], 'mpeg')}"


def _refusal(exc: VoiceError) -> HTTPException:
    detail = {"code": exc.code, "message": str(exc), "wait": exc.wait}
    return HTTPException(_STATUS.get(exc.code, 409), detail)


async def _received(request: Request) -> tuple[SaidAlong, bytes]:
    """The line of JSON and the sound behind it, kept in the memory alone."""
    whole = bytearray()
    async for chunk in request.stream():
        whole += chunk
        if len(whole) > MOST_BYTES:
            raise HTTPException(413, "The recording is longer than an hour")
    line, _, sound = bytes(whole).partition(b"\n")
    try:
        return SaidAlong.model_validate(json.loads(line)), sound
    except (ValueError, ValidationError) as exc:
        raise HTTPException(400, "The first line must be JSON") from exc


@router.post("/hear")
async def hear(
    request: Request, user: User | None = Depends(get_optional_user)
) -> dict[str, Any]:
    """Write a recording down: `text`, and the `model` that heard it.

    The body is a line of JSON, `{"names", "folder", "language"}`, and behind it a WAV file, 16 kHz
    with one channel of 16 bit. The recording is not kept."""
    along, sound = await _received(request)
    try:
        return await write_down(
            sound,
            user_id=user.id if user else None,
            here=along.names,
            # Accounts see only folders of their own.
            folder="" if user else along.folder,
            language=along.language,
            model=along.model,
        )
    except VoiceError as exc:
        raise _refusal(exc) from exc
    except InvalidRequestError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.get("/voices")
async def list_voices(
    user: User | None = Depends(get_optional_user),
) -> dict[str, Any]:
    """The voices that packages bring, beside those of the browser."""
    return {"voices": await asyncio.to_thread(voices, user.id if user else None)}


@router.post("/say")
async def say(
    body: SayBody, user: User | None = Depends(get_optional_user)
) -> Response:
    """A text as a sound file, in the voice of a package."""
    try:
        data = await read_aloud(
            body.text, body.voice, body.language, user.id if user else None
        )
    except VoiceError as exc:
        raise _refusal(exc) from exc
    return Response(data, media_type=_kind(data), headers={"Cache-Control": "no-store"})
