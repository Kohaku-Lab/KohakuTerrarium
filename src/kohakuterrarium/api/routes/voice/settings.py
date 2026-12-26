"""The model that writes down what is said, those for this computer, and the user's words.

``GET`` / ``PUT /api/settings/voice``, ``POST`` / ``DELETE /api/settings/voice/models``,
``POST /api/settings/voice/services``, ``POST`` / ``DELETE /api/settings/voice/local/{name}``,
``PUT /api/settings/voice/words``.
"""

import asyncio
from collections.abc import Callable
from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from kohakuterrarium.api.auth import User, get_optional_user, verify_admin_token
from kohakuterrarium.api.routing import Router
from kohakuterrarium.utils.deferred import deferred_module

voice = deferred_module("kohakuterrarium.studio.identity.llm.voice")
router = Router()
_OF_ADMIN = [Depends(verify_admin_token)]


class VoiceSettings(BaseModel):
    model: str | None = Field(None, max_length=256)


class VoiceModelBody(BaseModel):
    provider: str
    model: str = Field(max_length=200)


class VoiceServiceBody(BaseModel):
    service: str
    key: str = Field(max_length=20_000)


class VoiceWords(BaseModel):
    words: list[str] = Field(max_length=500)


def _id(user: User | None) -> int | None:
    return user.id if user else None


async def _done(user: User | None, work: Callable[..., Any], *args: Any) -> Any:
    """Do ``work`` in a thread, then answer with the settings as they are now."""
    try:
        await asyncio.to_thread(work, *args)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return await asyncio.to_thread(voice.settings_payload, _id(user))


@router.get("/voice")
async def get_voice_settings(
    user: User | None = Depends(get_optional_user),
) -> dict[str, Any]:
    """The chosen model, empty while the `usual` one hears, every model there is, those
    for this computer with their downloads, and the user's own `words`."""
    return await asyncio.to_thread(voice.settings_payload, _id(user))


@router.put("/voice", dependencies=_OF_ADMIN)
async def put_voice_settings(
    body: VoiceSettings, user: User | None = Depends(get_optional_user)
) -> dict[str, Any]:
    """Choose the model; null for the usual one."""
    return await _done(user, voice.change_model, body.model or "")


@router.put("/voice/words")
async def put_voice_words(
    body: VoiceWords, user: User | None = Depends(get_optional_user)
) -> dict[str, Any]:
    """Keep the names the user says, for this account."""
    kept = await asyncio.to_thread(voice.change_words, body.words, _id(user))
    return {"words": kept}


@router.post("/voice/models", dependencies=_OF_ADMIN)
async def post_voice_model(body: VoiceModelBody) -> dict[str, Any]:
    """Add a model to a provider."""
    try:
        return await asyncio.to_thread(voice.add_model, body.provider, body.model)
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.delete("/voice/models", dependencies=_OF_ADMIN)
async def delete_voice_model(
    provider: str, model: str, user: User | None = Depends(get_optional_user)
) -> dict[str, Any]:
    """Take a model that the user added out of the list."""
    if not await asyncio.to_thread(voice.remove_model, provider, model):
        raise HTTPException(404, f"No such model for speech: {provider}/{model}")
    return await asyncio.to_thread(voice.settings_payload, _id(user))


@router.post("/voice/services", dependencies=_OF_ADMIN)
async def post_voice_service(
    body: VoiceServiceBody, user: User | None = Depends(get_optional_user)
) -> dict[str, Any]:
    """Keep the key of a service that KT offers for speech."""
    return await _done(user, voice.add_service, body.service, body.key)


@router.get("/voice/local")
async def get_local_models() -> dict[str, Any]:
    """The models for this computer, and how far a download is."""
    return {"local": await asyncio.to_thread(voice.local_models)}


@router.post("/voice/local/{name}", dependencies=_OF_ADMIN)
async def fetch_local_model(name: str) -> dict[str, Any]:
    """Begin to download a model; the list tells how far it is and how it ended."""
    try:
        await voice.fetch(name)
    except ValueError as exc:
        raise HTTPException(404, str(exc)) from exc
    return {"local": await asyncio.to_thread(voice.local_models)}


@router.delete("/voice/local/{name}", dependencies=_OF_ADMIN)
async def delete_local_model(name: str, stop: bool = False) -> dict[str, Any]:
    """Delete a model, or with `stop` only break off its download."""
    if stop:
        voice.stop_fetching(name)
        await asyncio.sleep(0)
    else:
        try:
            await asyncio.to_thread(voice.delete, name)
        except OSError as exc:
            raise HTTPException(409, f"It is in use: {exc}") from exc
    return {"local": await asyncio.to_thread(voice.local_models)}
