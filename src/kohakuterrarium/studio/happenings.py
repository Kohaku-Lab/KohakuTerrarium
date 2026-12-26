"""What the devices of an account say has happened: kept, and told to everybody who waits
for it, sessions on every machine and Gems.

A device sends the same thing again until it has an answer, so one that was taken is
answered from the file.
"""

import asyncio
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict
from pathlib import Path
from typing import Any

from kohakuterrarium.studio.gems.saved import gems_folder, saved_gems
from kohakuterrarium.studio.node import operations
from kohakuterrarium.studio.node.sessions.here import (
    HOST_NODE,
    ask_here,
    directory_of,
    runs_here,
)
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.utils.file.atomic import read_json, write_json
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.timing.happenings import Happening

logger = get_logger(__name__)

operations.load()

KEPT = 50
# One that is told later than this wakes nobody any more.
LATE_S = 12 * 3600
# The same thing again so soon is the first one: a loose cable, a tag touched twice.
SAME_S = 60
AWAY_SECONDS = 10

#: Runs an operation of the Gems of the account by its name.
AskGems = Callable[..., Awaitable[list[dict[str, str]]]]


class Happenings:
    """Those of one account, in a file beside its Gems."""

    def __init__(
        self, session_dir: Path, clock: Callable[[], float] = time.time
    ) -> None:
        self._path = gems_folder(session_dir).parent / "happenings.json"
        self._gems = gems_folder(session_dir)
        self._clock = clock
        self._lock = asyncio.Lock()

    def recent(self) -> list[dict[str, Any]]:
        """The last ones, the newest first, each with whom it has ``woken`` (requires
        blocking)."""
        saved = read_json(self._path)
        return saved if isinstance(saved, list) else []

    async def take(
        self, service: Any, ask_gems: AskGems, happening: Happening
    ) -> dict[str, Any]:
        """Tell it on, unless it is known already or too late.

        ``status`` is ``taken``, ``known`` or ``late``. ``woken`` has the ``name`` of
        everybody whom it wakes and the ``place`` in the page where they are. An error
        means that it was not taken and can be sent again.
        """
        async with self._lock:
            known = await asyncio.to_thread(self.recent)
            for one in known:
                if _is_same(one, happening):
                    return {"status": "known", "woken": one["woken"]}
            if self._clock() - happening.at > LATE_S:
                return {"status": "late", "woken": []}
            woken = await self._tell(service, ask_gems, happening)
            rows = [{**asdict(happening), "woken": woken}, *known][:KEPT]
            await asyncio.to_thread(write_json, self._path, rows)
            return {"status": "taken", "woken": woken}

    async def _tell(
        self, service: Any, ask_gems: AskGems, happening: Happening
    ) -> list[dict[str, str]]:
        told = asdict(happening)
        has_gems = bool(await asyncio.to_thread(saved_gems, self._gems))
        gems = await ask_gems("happened", happening=told) if has_gems else []
        nodes = getattr(service, "connected_nodes", tuple)()
        here, *away = await asyncio.gather(
            _tell_here(service, told),
            *(_tell_there(service, node, told) for node in nodes if node != HOST_NODE),
            return_exceptions=True,
        )
        if isinstance(here, Exception):
            if not gems:
                raise here
            # Sent again, it would wake the Gems a second time.
            logger.warning("Sessions were not told what happened", error=str(here))
            here = []
        sessions = [*here, *(row for rows in away for row in rows)]
        return [
            *({"name": one["name"], "place": f"gems/{one['id']}"} for one in gems),
            *(
                {"name": one["name"], "place": f"session/{one['session']}"}
                for one in sessions
            ),
        ]


def _is_same(known: dict[str, Any], happening: Happening) -> bool:
    about = ("source", "what", "which")
    return abs(known["at"] - happening.at) < SAME_S and all(
        known[name] == getattr(happening, name) for name in about
    )


async def _tell_here(service: Any, told: dict[str, Any]) -> list[dict[str, str]]:
    directory = directory_of(service)
    # A node that sleeps has no session that runs.
    if not runs_here(service) or (directory is not None and directory.asleep):
        return []
    return await ask_here(service, "creatures.happened", happening=told)


async def _tell_there(
    service: Any, node: str, told: dict[str, Any]
) -> list[dict[str, str]]:
    asking = service.node_call("creatures.happened", {"happening": told}, node=node)
    try:
        return await asyncio.wait_for(asking, AWAY_SECONDS)
    except NodeOperationError:
        logger.info("A machine with an older KT hears of no happenings", node=node)
    except Exception as exc:  # noqa: BLE001 - the others are told all the same
        logger.warning(
            "A machine was not told what happened", node=node, error=str(exc)
        )
    return []


__all__ = ["Happenings"]
