"""What the caller's sessions used, for the pages that show it."""

from datetime import datetime

from fastapi import Depends

from kohakuterrarium.api.routes.persistence._executor import (
    run_in_persistence_executor,
)
from kohakuterrarium.api.routing import Router
from kohakuterrarium.api.session_folders import SessionFolders, get_session_folders
from kohakuterrarium.studio.usage.report import MOST_DAYS
from kohakuterrarium.studio.usage.spent import used_since

router = Router()


@router.get("")
async def get_usage(
    since: datetime, folders: SessionFolders = Depends(get_session_folders)
):
    """Return tokens and cost since a moment, in total and by session, largest first.

    What Studio used is one of them, without a ``name``. ``unread`` counts the sessions that could not be read and are not in it.
    """
    now = datetime.now().astimezone()
    if since.tzinfo is None:
        since = since.astimezone()
    return await run_in_persistence_executor(
        used_since, folders.listed(), since, now, MOST_DAYS
    )


__all__ = ["router"]
