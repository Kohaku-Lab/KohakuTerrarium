"""What the caller's sessions used, for the pages that show it."""

import asyncio
from datetime import datetime

from fastapi import Depends, Query

from kohakuterrarium.api.caller.session_folders import (
    SessionFolders,
    get_session_folders,
)
from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.studio.usage import DAYS, MOST_DAYS
from kohakuterrarium.utils.deferred import deferred, deferred_module
from kohakuterrarium.utils.wording.sentences import speaker

plans_left = deferred("kohakuterrarium.studio.usage.plans:plans_left")
report = deferred("kohakuterrarium.studio.usage.report:report")
spent_in = deferred("kohakuterrarium.studio.usage.spent:spent_in")
used_since = deferred("kohakuterrarium.studio.usage.spent:used_since")
usage_words = deferred_module("kohakuterrarium.studio.usage.words")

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
    return {
        "text": report(found, plans, now, days, speaker(usage_words.WORDS, language))
    }


__all__ = ["router"]
