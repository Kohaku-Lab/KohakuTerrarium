"""Which creatures a limit holds back, so that their drives rest until it is raised."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.modules.plugin.calls import StopTurn
from kohakuterrarium.terrarium.spawn.given import LOOK_SECONDS
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@dataclass
class _Held:
    stop: StopTurn
    called: asyncio.Event = field(default_factory=asyncio.Event)
    task: asyncio.Task[None] | None = None


class HeldBack:
    """Follows the creatures of an engine whose plugins let no request be made.

    ``goes_on`` hears of each that may make one again. That is asked when somebody calls
    :meth:`look`, and seldom besides: settings may change a limit too.
    """

    def __init__(self, engine: Any, goes_on: Callable[[str], None]) -> None:
        self._engine = engine
        self._goes_on = goes_on
        self._held: dict[str, _Held] = {}

    def by(self, creature_id: str) -> StopTurn | None:
        """What holds the creature back, as last known."""
        held = self._held.get(creature_id)
        return held.stop if held is not None else None

    async def is_held(self, creature_id: str, *, told: bool = True) -> bool:
        """Whether a limit holds the creature; the user hears of one not ``told`` yet."""
        if creature_id in self._held:
            return True
        stop = await self._ask(creature_id)
        if stop is None:
            return False
        if not told:
            await self._engine._creatures[creature_id].agent.tell_limit()
        if creature_id not in self._held:
            held = self._held[creature_id] = _Held(stop)
            held.task = asyncio.create_task(self._follow(creature_id, held))
        return True

    def look(self, creature_id: str) -> None:
        """Ask again now whether the creature is held."""
        if (held := self._held.get(creature_id)) is not None:
            held.called.set()

    def close(self) -> None:
        for held in self._held.values():
            held.task.cancel()
        self._held.clear()

    async def _follow(self, creature_id: str, held: _Held) -> None:
        stop: StopTurn | None = held.stop
        while stop is not None:
            held.stop = stop
            try:
                await asyncio.wait_for(held.called.wait(), LOOK_SECONDS)
            except asyncio.TimeoutError:
                pass
            held.called.clear()
            stop = await self._ask(creature_id)
        self._held.pop(creature_id, None)
        self._goes_on(creature_id)

    async def _ask(self, creature_id: str) -> StopTurn | None:
        creature = self._engine._creatures.get(creature_id)
        plugins = getattr(getattr(creature, "agent", None), "plugins", None)
        if plugins is None or not creature.is_running:
            return None
        try:
            return await plugins.before_request()
        except Exception as exc:  # noqa: BLE001 - its turn meets the same fault
            logger.warning("Limit not asked", creature_id=creature_id, error=str(exc))
            return None


__all__ = ["HeldBack"]
