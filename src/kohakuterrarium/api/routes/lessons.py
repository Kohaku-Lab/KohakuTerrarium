"""What the user has seen of the lessons on the pages, and how they wanted to begin."""

import asyncio
from pathlib import Path

from fastapi import Depends
from pydantic import BaseModel

from kohakuterrarium.api.auth import User, get_optional_user
from kohakuterrarium.api.deps import resolve_request_session_dir
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.lessons.kept import begin, choose_way, kept

router = Router()


class WayBody(BaseModel):
    """``creature`` or ``gem``; empty asks again."""

    way: str = ""


class BeginBody(BaseModel):
    """``by_itself``: the page opens the lesson without being asked."""

    by_itself: bool = False


def _id(user: User | None) -> int | None:
    return user.id if user is not None else None


@router.get("")
async def get_lessons(
    user: User | None = Depends(get_optional_user),
    sessions: Path = Depends(resolve_request_session_dir),
) -> dict:
    """``new``, ``way`` and the ids of the lessons ``seen``."""
    known = await asyncio.to_thread(kept, sessions, user_id=_id(user))
    return {"new": known.new, "way": known.way, "seen": list(known.seen)}


@router.post("/way", dependencies=[Depends(resolve_request_session_dir)])
async def post_way(
    body: WayBody, user: User | None = Depends(get_optional_user)
) -> dict:
    """Remember what the user wanted first."""
    await asyncio.to_thread(choose_way, body.way, user_id=_id(user))
    return {"way": body.way}


@router.post("/{lesson}", dependencies=[Depends(resolve_request_session_dir)])
async def post_begin(
    lesson: str, body: BeginBody, user: User | None = Depends(get_optional_user)
) -> dict:
    """Remember that a lesson is shown; ``begins`` says whether it may be now."""
    begins = await asyncio.to_thread(
        begin, lesson, by_itself=body.by_itself, user_id=_id(user)
    )
    return {"begins": begins}


__all__ = ["router"]
