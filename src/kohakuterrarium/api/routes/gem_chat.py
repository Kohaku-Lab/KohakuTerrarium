"""The chat apps of a Gem: its bots, their places and who is heard there."""

import asyncio
from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from kohakuterrarium.api.remote_access.pairing.qr import qr_path
from kohakuterrarium.api.routes.gems import get_gem
from kohakuterrarium.studio.chat.apps import chat_apps
from kohakuterrarium.studio.gems.host.gem import LivingGem

router = APIRouter()


class LinkBody(BaseModel):
    """``language`` is the one the user reads KT in, for notices in the chat."""

    app: str
    token: str
    language: str = ""


class PlaceBody(BaseModel):
    """``people`` holds a name for the id of everybody who is heard."""

    kind: str | None = None
    everybody: bool | None = None
    people: dict[str, str] | None = None
    # How long messages are collected before the Gem reads them.
    collect_seconds: float | None = None
    shows_typing: bool | None = None


@router.get("/{gem_id}/chat")
async def show_chat(gem: LivingGem = Depends(get_gem)) -> dict[str, Any]:
    apps = await asyncio.to_thread(chat_apps)
    return {"apps": apps, "links": _rows(gem)}


@router.post("/{gem_id}/chat/links")
async def add_link(body: LinkBody, gem: LivingGem = Depends(get_gem)) -> dict[str, Any]:
    link = await gem.places.add_link(body.app, body.token, body.language)
    return _link_row(gem, link.id)


@router.post("/{gem_id}/chat/links/{link_id}/check")
async def check_link(link_id: str, gem: LivingGem = Depends(get_gem)) -> dict[str, Any]:
    await gem.places.door.check_link(link_id)
    return _link_row(gem, link_id)


@router.delete("/{gem_id}/chat/links/{link_id}")
async def remove_link(link_id: str, gem: LivingGem = Depends(get_gem)) -> dict:
    await gem.places.door.remove_link(link_id)
    return {"status": "removed"}


@router.patch("/{gem_id}/chat/links/{link_id}/places/{place_id:path}")
async def change_place(
    link_id: str, place_id: str, body: PlaceBody, gem: LivingGem = Depends(get_gem)
) -> dict[str, Any]:
    key = f"{link_id}/{place_id}"
    gem.places.door.change_place(key, body.model_dump(exclude_unset=True))
    rows = _link_row(gem, link_id)["places"]
    return next(row for row in rows if row["key"] == key)


@router.delete("/{gem_id}/chat/links/{link_id}/places/{place_id:path}")
async def remove_place(
    link_id: str, place_id: str, gem: LivingGem = Depends(get_gem)
) -> dict:
    await gem.places.door.remove_place(f"{link_id}/{place_id}")
    return {"status": "removed"}


def _rows(gem: LivingGem) -> list[dict[str, Any]]:
    """Every bot; a pairing link also as a code to scan."""
    rows = gem.places.door.show()
    for row in rows:
        if row["pair"] and row["pair"]["url"]:
            row["pair"]["qr"] = qr_path(row["pair"]["url"])
    return rows


def _link_row(gem: LivingGem, link_id: str) -> dict[str, Any]:
    return next(row for row in _rows(gem) if row["id"] == link_id)


__all__ = ["router"]
