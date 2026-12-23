"""The chat apps of a Gem: its bots, their places and who is heard there."""

from typing import Any

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from kohakuterrarium.api.managers.keeper import AccountManagers
from kohakuterrarium.api.remote_access.pairing.qr import qr_path
from kohakuterrarium.api.routes.gems import get_gems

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
async def show_chat(
    gem_id: str, gems: AccountManagers = Depends(get_gems)
) -> dict[str, Any]:
    chat = await gems.ask("chat", gem_id=gem_id)
    return {**chat, "links": [_with_code(link) for link in chat["links"]]}


@router.post("/{gem_id}/chat/links")
async def add_link(
    gem_id: str, body: LinkBody, gems: AccountManagers = Depends(get_gems)
) -> dict[str, Any]:
    return _with_code(await gems.ask("add_link", gem_id=gem_id, **body.model_dump()))


@router.post("/{gem_id}/chat/links/{link_id}/check")
async def check_link(
    gem_id: str, link_id: str, gems: AccountManagers = Depends(get_gems)
) -> dict[str, Any]:
    return _with_code(await gems.ask("check_link", gem_id=gem_id, link_id=link_id))


@router.delete("/{gem_id}/chat/links/{link_id}")
async def remove_link(
    gem_id: str, link_id: str, gems: AccountManagers = Depends(get_gems)
) -> dict:
    await gems.ask("remove_link", gem_id=gem_id, link_id=link_id)
    return {"status": "removed"}


@router.patch("/{gem_id}/chat/links/{link_id}/places/{place_id:path}")
async def change_place(
    gem_id: str,
    link_id: str,
    place_id: str,
    body: PlaceBody,
    gems: AccountManagers = Depends(get_gems),
) -> dict[str, Any]:
    return await gems.ask(
        "change_place",
        gem_id=gem_id,
        link_id=link_id,
        place_id=place_id,
        values=body.model_dump(exclude_unset=True),
    )


@router.delete("/{gem_id}/chat/links/{link_id}/places/{place_id:path}")
async def remove_place(
    gem_id: str, link_id: str, place_id: str, gems: AccountManagers = Depends(get_gems)
) -> dict:
    await gems.ask("remove_place", gem_id=gem_id, link_id=link_id, place_id=place_id)
    return {"status": "removed"}


def _with_code(link: dict[str, Any]) -> dict[str, Any]:
    """A bot; its pairing link also as a code to scan."""
    pair = link["pair"]
    if not pair or not pair["url"]:
        return link
    return {**link, "pair": {**pair, "qr": qr_path(pair["url"])}}


__all__ = ["router"]
