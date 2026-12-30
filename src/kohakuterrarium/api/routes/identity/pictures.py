"""The picture model of every creature, and the picture models a user added.

``GET`` / ``PUT /api/settings/pictures``, ``POST`` / ``DELETE /api/settings/pictures/models``.
"""

import asyncio
from typing import Any

from fastapi import Depends, HTTPException
from pydantic import BaseModel, Field

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.identity.llm.pictures import (
    add_model,
    change_settings,
    remove_model,
    settings_payload,
)

router = Router()


class PictureSettings(BaseModel):
    model: str | None = Field(None, max_length=256)
    last_pictures: int | None = None


class PictureModel(BaseModel):
    provider: str
    model: str = Field(max_length=200)
    format: str = ""


@router.get("/pictures")
async def get_picture_settings() -> dict[str, Any]:
    """The default model, empty while the `usual` one draws, how many of the last
    pictures go along, and every picture model with what it can do."""
    return await asyncio.to_thread(settings_payload)


@router.put("/pictures", dependencies=[Depends(verify_admin_token)])
async def put_picture_settings(body: PictureSettings) -> dict[str, Any]:
    """Store what is given; null for the usual model, or for as each creature decides."""
    try:
        return await asyncio.to_thread(
            change_settings, body.model_dump(exclude_unset=True)
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.post("/pictures/models", dependencies=[Depends(verify_admin_token)])
async def post_picture_model(body: PictureModel) -> dict[str, Any]:
    """Add a model to a provider; `format` is one of the provider's `formats` or empty for its usual."""
    try:
        return await asyncio.to_thread(
            add_model, body.provider, body.model, body.format
        )
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc


@router.delete("/pictures/models", dependencies=[Depends(verify_admin_token)])
async def delete_picture_model(provider: str, model: str) -> dict[str, Any]:
    """Take a model that the user added out of the list."""
    if not await asyncio.to_thread(remove_model, provider, model):
        raise HTTPException(404, f"No such picture model: {provider}/{model}")
    return await asyncio.to_thread(settings_payload)
