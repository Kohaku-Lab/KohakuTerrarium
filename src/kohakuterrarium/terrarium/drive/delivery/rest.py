"""How long the dispatcher may rest between two rounds.

A round tells here what it left behind: a time at which something falls due, a
creature that takes nothing now, or something only another round can tell. With
nothing left behind the rest lasts until somebody calls.
"""

import asyncio
from collections.abc import Callable
from datetime import datetime


class Rest:
    """The pause after a round. Used on one event loop; it reads no storage.

    ``interval`` (seconds) is the longest step in which the clock, which may be
    set or stand still while the computer sleeps, and the creatures are asked.
    """

    def __init__(
        self,
        *,
        clock: Callable[[], datetime],
        interval: float,
        takes: Callable[[str], bool] | None,
    ) -> None:
        self._clock = clock
        self._interval = interval
        self._takes = takes
        self._called = asyncio.Event()
        # By creature, when its next turn is due: as the last round left it, and as
        # it is told since then.
        self._left: dict[str, datetime] = {}
        self._told: dict[str, datetime] = {}
        self._begin()

    def _begin(self) -> None:
        self._left, self._told = self._told, {}
        self._now = False
        self._soon: float | None = None
        self._due: datetime | None = None
        self._refusing: set[str] = set()

    def look_now(self) -> None:
        """End the rest at once."""
        self._now = True
        self._called.set()

    def look_soon(self) -> None:
        """End the rest one interval after the first of these calls."""
        if self._soon is None:
            self._soon = asyncio.get_running_loop().time() + self._interval
            self._called.set()

    def expect(self, creature_id: str, when: datetime) -> None:
        """Note that the creature gets its next turn at ``when``, or earlier."""
        known = self._told.get(creature_id)
        if known is None or when < known:
            self._told[creature_id] = when

    def expected(self, creature_id: str) -> datetime | None:
        """When the creature gets its next turn; None while no time is known."""
        known = (self._left.get(creature_id), self._told.get(creature_id))
        return min(filter(None, known), default=None)

    def look_at(self, when: datetime, creature_id: str | None = None) -> None:
        """End the rest when the clock shows ``when``; soon if that has passed.

        ``creature_id`` is who may get a turn then.
        """
        if when.tzinfo is None or when <= self._clock():
            self.look_soon()
            return
        if creature_id is not None:
            self.expect(creature_id, when)
        if self._due is None or when < self._due:
            self._due = when
            self._called.set()

    def look_when_taken(self, creature_id: str) -> None:
        """End the rest once the creature takes deliveries again."""
        if self._takes is None:
            self.look_soon()
        else:
            self._refusing.add(creature_id)
            self._called.set()

    async def over(self) -> None:
        """Wait for the end of the rest, then forget what the last round left."""
        self._left = {}
        while not self._is_over():
            self._called.clear()
            try:
                await asyncio.wait_for(self._called.wait(), self._step())
            except asyncio.TimeoutError:
                if any(self._takes(each) for each in self._refusing):
                    break
        self._called.clear()
        self._begin()

    def _is_over(self) -> bool:
        if self._now or (self._due is not None and self._due <= self._clock()):
            return True
        loop = asyncio.get_running_loop()
        return self._soon is not None and self._soon <= loop.time()

    def _step(self) -> float | None:
        steps = []
        if self._soon is not None:
            steps.append(self._soon - asyncio.get_running_loop().time())
        if self._due is not None:
            steps.append((self._due - self._clock()).total_seconds())
        if self._due is not None or self._refusing:
            steps.append(self._interval)
        return max(0.0, min(steps)) if steps else None


__all__ = ["Rest"]
