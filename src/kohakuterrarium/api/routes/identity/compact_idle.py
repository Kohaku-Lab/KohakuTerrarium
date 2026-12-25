"""From how many tokens on idle conversations are compacted.

``GET`` / ``PUT /api/settings/compact-idle``.
"""

import asyncio
from typing import Any

from fastapi import Depends, HTTPException

from kohakuterrarium.api.auth import verify_admin_token
from kohakuterrarium.api.routing import Router
from kohakuterrarium.llm.profiles.compaction.idle import (
    DEFAULT_TOKENS,
    get_compact_when_idle,
    set_compact_when_idle,
)

router = Router()


@router.get("/compact-idle")
async def get_compact_idle() -> dict[str, Any]:
    """The number of tokens, 0 for never, and the one that the switch sets."""
    return {"tokens": get_compact_when_idle(), "default": DEFAULT_TOKENS}


@router.put("/compact-idle", dependencies=[Depends(verify_admin_token)])
async def put_compact_idle(body: dict[str, Any]) -> dict[str, Any]:
    """Store ``tokens``; idle creatures follow it from their next idle time on."""
    try:
        await asyncio.to_thread(set_compact_when_idle, body.get("tokens"))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    return await get_compact_idle()
