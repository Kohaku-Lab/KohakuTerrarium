"""The stickers of this KT: KT's own pack to download, and those of packages."""

import asyncio
from typing import Any

from fastapi import Depends
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from kohakuterrarium.api.answers.content_headers import untrusted_content_headers
from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routing import Router
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.stickers import PICTURES, shelf
from kohakuterrarium.utils.deferred import deferred

fetch = deferred("kohakuterrarium.stickers.offer:fetch")
offer = deferred("kohakuterrarium.stickers.offer:offer")

router = Router(dependencies=[Depends(get_service)])

WORDS_CHARS = 200


class MatchBody(BaseModel):
    look: str = ""
    words: list[str] = Field(max_length=200)


@router.get("")
async def list_stickers() -> dict[str, Any]:
    """The packs and their stickers, and what KT's own pack needs."""
    return await asyncio.to_thread(_shown)


@router.post("/download")
async def download_stickers() -> dict[str, Any]:
    """Get KT's own pack; answers with the new list."""
    await fetch()
    return await asyncio.to_thread(_shown)


@router.post("/match")
async def match_stickers(body: MatchBody) -> dict[str, str | None]:
    """The key of the sticker for each mark of a Gems with the figure ``look``."""
    stickers = await asyncio.to_thread(shelf)
    found = {
        words: stickers.fitting(words[:WORDS_CHARS], body.look) for words in body.words
    }
    return {words: one.key if one else None for words, one in found.items()}


@router.get("/{pack}/{sticker}")
async def sticker_picture(pack: str, sticker: str) -> FileResponse:
    stickers = await asyncio.to_thread(shelf)
    one = stickers.stickers.get(f"{pack}/{sticker}")
    if one is None:
        raise NotFoundError("There is no such sticker")
    kind = PICTURES[one.path.suffix.lower()]
    return FileResponse(
        one.path,
        media_type=kind,
        headers={
            **untrusted_content_headers(kind),
            "Cache-Control": "private, max-age=86400",
        },
    )


def _shown() -> dict[str, Any]:
    stickers = shelf()
    packs = [
        {
            "id": pack.id,
            "title": pack.title,
            "by": pack.by,
            "license": pack.license,
            "link": pack.link,
            "names": pack.names,
            "licenses": pack.licenses,
        }
        for pack in stickers.packs
    ]
    rows = [
        {"key": one.key, "who": one.who, "says": one.says, "find": one.find}
        for one in stickers.stickers.values()
    ]
    return {"packs": packs, "stickers": rows, "offer": offer()}


__all__ = ["router"]
