"""What the caller's sessions used, for the pages that show it."""

import asyncio
from datetime import datetime

from fastapi import Depends, Query

from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.studio.usage.plans import plans_left
from kohakuterrarium.studio.usage.report import DAYS, MOST_DAYS, report
from kohakuterrarium.studio.usage.spent import spent_in, used_since
from kohakuterrarium.studio.usage.words import WORDS
from kohakuterrarium.utils.sentences import speaker

router = Router()


@router.get("")
async def get_usage(
    since: datetime, folders: SessionFolders = Depends(get_session_folders)
):
    """Return tokens and cost since a moment, in total and by session, largest first.

    What Studio used is one of them, without a ``name``. ``unread`` counts the sessions
    that could not be read and are not in it.
    """
    now = datetime.now().astimezone()
    if since.tzinfo is None:
        since = since.astimezone()
    return await run_in_persistence_executor(
        used_since, folders.listed(), since, now, MOST_DAYS
    )


@router.get("/report")
async def get_report(
    days: int = Query(DAYS, ge=1, le=MOST_DAYS),
    language: str = "en",
    folders: SessionFolders = Depends(get_session_folders),
) -> dict[str, str]:
    """The use of the last ``days`` days as ``text``, as ``kt usage`` prints it."""
    now = datetime.now().astimezone()
    found, plans = await asyncio.gather(
        run_in_persistence_executor(spent_in, folders.listed(), now, days), plans_left()
    )
    return {"text": report(found, plans, now, days, speaker(WORDS, language))}


__all__ = ["router"]
