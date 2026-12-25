"""Wait until this computer's copy of a session elsewhere holds what was written there."""

import asyncio
import time
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import ConflictError
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.open import open_owned_store
from kohakuterrarium.studio.persistence.fork import find_fork_point
from kohakuterrarium.studio.persistence.live import Elsewhere
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError

COPY_SECONDS = 20.0


async def copied_turn_end(
    service: Any,
    there: Elsewhere,
    path: Path,
    *,
    turn: int,
    agent: str | None,
    branch: int | None,
) -> int | None:
    """The id of the last event of a turn of ``there``, once the copy at ``path`` has it.

    None when its machine is not connected or too old to tell.
    """
    if not there.connected:
        return None
    try:
        end = await there.ask(
            service, "sessions.turn_end", turn=turn, agent=agent, branch=branch
        )
    except NodeOperationError:
        return None
    await until_copied(there, path, end)
    return end


async def until_copied(there: Elsewhere, path: Path, event_id: int) -> None:
    """Return once the copy at ``path`` holds an event of ``there``."""
    until = time.monotonic() + COPY_SECONDS
    while not await _holds(path, event_id):
        if time.monotonic() > until:
            raise ConflictError(
                f"What {there.node} wrote last has not arrived here yet; try again"
            )
        await asyncio.sleep(0.2)


async def _holds(path: Path, event_id: int) -> bool:
    store = await open_owned_store(SessionStore.open_to_read, path)
    try:
        return await store.run(find_fork_point, store, event_id) is not None
    finally:
        await asyncio.to_thread(store.close, update_status=False)


__all__ = ["copied_turn_end", "until_copied"]
