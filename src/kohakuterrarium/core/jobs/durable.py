"""Commit a job's record before the job does anything."""

from typing import Any

from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


async def commit_records(store: Any) -> None:
    """Commit every session record queued so far, so a killed process keeps it.

    Runs on the store's own thread. Without a store, or when the commit fails,
    the job still runs.
    """
    run, flush = getattr(store, "run", None), getattr(store, "flush_or_hold", None)
    if not callable(run) or not callable(flush):
        return
    try:
        await run(flush)
    except Exception as e:
        logger.warning("Job record commit failed", error=str(e), exc_info=True)
