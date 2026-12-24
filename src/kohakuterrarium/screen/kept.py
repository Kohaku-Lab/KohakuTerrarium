"""The small picture of a screen that stays in the conversation when a turn is over."""

import asyncio
from collections.abc import Callable
from typing import Any

from kohakuterrarium.errors import KTError
from kohakuterrarium.screen.source import Source
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# what the activity is called that tells of it, live and in the session's log
SCREEN_KEPT = "screen_kept"
FOLDER = "screens"
FIT = (960, 600)
QUALITY = 60
# A turn does not wait longer than this for its picture.
WITHIN_S = 5.0


async def keep(
    source: Source, name: str, write: Callable[[str, bytes], str] | None
) -> dict[str, Any]:
    """What the conversation keeps of ``source`` as it is now, for its card.

    ``write`` stores the picture under a path in the session's files and returns the
    address it is served at, which is what is kept. There is none
    when the screen does not run, or shows what must not be kept (``private``).
    """
    told: dict[str, Any] = {"place": source.where, "picture": ""}
    try:
        async with asyncio.timeout(WITHIN_S):
            glance, picture = await _taken(source)
    except (KTError, TimeoutError) as exc:
        logger.debug("No picture of a screen was kept", error=str(exc))
        return told
    told |= glance
    if picture and write is not None:
        path = f"{FOLDER}/{name}.jpg"
        try:
            told["picture"] = write(path, picture)
        except OSError as exc:
            logger.warning("The picture of a screen was not saved", error=str(exc))
    return told


async def _taken(source: Source) -> tuple[dict[str, Any], bytes | None]:
    if not source.running:
        return {}, None
    before = await source.glance()
    if before.private:
        return before.told(), None
    viewer = await source.viewer()
    try:
        picture = await viewer.view(fresh=True, fit=FIT, quality=QUALITY)
    finally:
        await viewer.close()
    after = await source.glance()
    return after.told(), None if after.private else picture
