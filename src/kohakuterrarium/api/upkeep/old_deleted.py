"""Ends what was deleted and whose days are over, while nothing else happens."""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.api.deps import all_session_dirs, awake_services
from kohakuterrarium.api.link.keys import LinkKeys
from kohakuterrarium.studio.sessions.deleting import mirror_of
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

end_old = deferred("kohakuterrarium.studio.sessions.deletion.recently_deleted:end_old")
end_old_of_studio = deferred("kohakuterrarium.studio.editors.deleted.shelf:end_old")

logger = get_logger(__name__)

# Until the first look after a start, between two looks, and until the next try while
# something works.
FIRST_SECONDS = 600.0
AGAIN_SECONDS = 6 * 3600.0
BUSY_SECONDS = 60.0
# After so many tries it does not wait for a quiet moment any more.
TRIES = 720


async def keep_ending(state: Any, busy: Callable[[], Awaitable[bool]]) -> None:
    """End them in every session folder now and then, until this is cancelled."""
    await asyncio.sleep(FIRST_SECONDS)
    while True:
        for _ in range(TRIES):
            if not await busy():
                break
            await asyncio.sleep(BUSY_SECONDS)
        for folder in await asyncio.to_thread(all_session_dirs):
            try:
                await _end_in(state, folder)
            except Exception as error:  # noqa: BLE001 - it is tried again
                logger.warning(
                    "What was deleted stays a while",
                    folder=str(folder),
                    error=str(error),
                )
        await asyncio.sleep(AGAIN_SECONDS)


async def _end_in(state: Any, folder: Path) -> None:
    services = (one for one in awake_services(state) if mirror_of(one, folder))
    done = await end_old(next(services, None), folder)
    if done.guests:
        await asyncio.to_thread(LinkKeys().forget, *done.guests)
    await asyncio.to_thread(end_old_of_studio, folder)


__all__ = ["keep_ending"]
