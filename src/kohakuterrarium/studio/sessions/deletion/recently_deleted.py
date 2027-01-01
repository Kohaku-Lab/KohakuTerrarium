"""Bring deleted conversations back, or end them for good, here and on their machines."""

import asyncio
from collections.abc import Sequence
from functools import partial
from pathlib import Path
from typing import Any

from kohakuterrarium.session.own.seals import whose
from kohakuterrarium.session.put_aside.files import DELETED, Entry
from kohakuterrarium.studio.persistence.recently_deleted.days import days_kept
from kohakuterrarium.studio.persistence.recently_deleted.ending import Ended, end
from kohakuterrarium.studio.persistence.recently_deleted.putting import (
    continued_by,
    deleted_in,
    is_over,
    take_back,
)
from kohakuterrarium.studio.sessions.deleting import Run, delete_copy, mirror_of
from kohakuterrarium.utils.config_dir import saved_sessions_dir
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

delete_desks_of = deferred("kohakuterrarium.computer.desks:delete_desks_of")
end_old_of_studio = deferred("kohakuterrarium.studio.editors.deleted.shelf:end_old")

logger = get_logger(__name__)


async def bring_back(
    service: Any, entry: Entry, *, run: Run = asyncio.to_thread
) -> dict[str, str]:
    """Bring the sessions of a deletion back; the name of each now, by the one it had.

    Their machines may send again what the copies here lack.
    """
    back = await run(take_back, entry)
    if (mirror := mirror_of(service, entry.root)) is not None:
        for copy in entry.about.get("copies") or ():
            mirror.take_again(copy["session_ids"])
        for session_id, path in continued_by(entry, back).items():
            mirror.continue_in(session_id, path)
    named = zip(entry.names, back.values(), strict=True)
    return {name: _name_of(entry, name, path) for name, path in named}


def _name_of(entry: Entry, name: str, path: Path) -> str:
    """What the session ``name`` of ``entry`` is called whose file is at ``path`` now."""
    before = next(one.current for one in entry.families if one.name == name)
    ending = Path(before).name[len(name) :]
    return path.name.removesuffix(ending)


async def end_for_good(
    service: Any,
    entries: Sequence[Entry],
    session_dir: Path,
    *,
    run: Run = asyncio.to_thread,
) -> Ended:
    """Delete these deletions of ``session_dir`` for good, with their desktops, and have
    their machines delete the copies: now, or when they are back."""
    owner = await run(whose, session_dir)
    user_id = int(owner) if owner else None
    done = await run(partial(end, entries, session_dir, user_id))
    if done.ids and await delete_desks_of(done.ids):
        logger.warning("A desktop of a deleted conversation was not deleted")
    mirror = mirror_of(service, session_dir)
    for copy in done.workers:
        if mirror is not None:
            mirror.drop(copy.session_ids)
        await delete_copy(service, session_dir, copy)
    return done


async def end_old(
    service: Any, session_dir: Path, *, run: Run = asyncio.to_thread
) -> Ended:
    """End the deletions of ``session_dir`` whose days are over."""
    if not (session_dir / DELETED).is_dir():
        return Ended()
    days = await run(days_kept)
    old = [one for one in await run(deleted_in, session_dir) if is_over(one, days)]
    if not old:
        return Ended()
    done = await end_for_good(service, old, session_dir, run=run)
    logger.info("Deleted conversations are gone for good", count=len(done.names))
    return done


def end_old_here() -> None:
    """:func:`end_old` for this computer, also of Studio, for a program that is no server
    (requires blocking)."""
    try:
        asyncio.run(end_old(None, saved_sessions_dir()))
        end_old_of_studio(saved_sessions_dir())
    except Exception as error:  # noqa: BLE001 - the next program does it
        logger.warning("Deleted conversations stay a while", error=str(error))


__all__ = ["bring_back", "end_for_good", "end_old", "end_old_here"]
