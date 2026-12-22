"""Reservation of creature ids that are unique in one engine."""

import asyncio
from collections.abc import (
    AsyncIterator,
    Collection,
    Iterable,
    Mapping,
    Sequence,
)
from contextlib import asynccontextmanager
from typing import TYPE_CHECKING

from kohakuterrarium.terrarium.creature.ids import next_free

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium


class RecipeIdentityReservations:
    """Reserve the creature IDs of a recipe or a saved graph while it is built.

    ``elsewhere`` holds IDs of creatures on other nodes; no reservation gives
    one of them out.
    """

    def __init__(self) -> None:
        self._lock = asyncio.Lock()
        self._reserved: set[str] = set()
        self.elsewhere: frozenset[str] = frozenset()

    def avoid(self, runtime_ids: object) -> None:
        """Take the IDs a controller says are in use on its other nodes."""
        if not isinstance(runtime_ids, (list, tuple)):
            raise ValueError("taken_ids must be a list")
        self.elsewhere = frozenset(str(item) for item in runtime_ids)

    @asynccontextmanager
    async def reserve_saved(
        self,
        engine: "Terrarium",
        saved: Mapping[str, str],
        former: Mapping[str, Sequence[str]],
    ) -> AsyncIterator[dict[str, str]]:
        """Yield the ID each saved creature gets, by the ID it was saved with.

        ``saved`` maps saved IDs to creature names and ``former`` to the IDs
        the creature had before. A free ID is kept. For a taken one the creature
        goes back to a former ID that is free, or else gets a new ID numbered
        after its name, which no saved creature has or had.
        """
        async with self._lock:
            taken = self._unavailable(engine)
            used = taken | set(saved)
            had = {old for ids in former.values() for old in ids}
            ids = {}
            for old, name in saved.items():
                if old in taken:
                    own = (item for item in former.get(old, ()) if item not in used)
                    ids[old] = next(own, None) or next_free(name, used | had)
                    used.add(ids[old])
                else:
                    ids[old] = old
            self._reserved.update(ids.values())
        async with self._held(ids.values()):
            yield ids

    @asynccontextmanager
    async def reserve(
        self,
        engine: "Terrarium",
        logical_names: Iterable[str],
    ) -> AsyncIterator[dict[str, str]]:
        """Yield logical-name to runtime-ID mappings and always release them.

        Only ID calculation and publication happen while holding ``_lock``.
        Recipe building, engine mutation, startup, and cleanup all run outside
        that critical section.
        """
        names = tuple(logical_names)
        if len(names) != len(set(names)):
            raise ValueError("logical creature names must be unique")

        async with self._lock:
            unavailable = self._unavailable(engine)
            reserved = {name: _next_available_id(name, unavailable) for name in names}
            self._reserved.update(reserved.values())
        async with self._held(reserved.values()):
            yield reserved

    def _unavailable(self, engine: "Terrarium") -> set[str]:
        return {*engine._creatures, *self._reserved, *self.elsewhere}

    @asynccontextmanager
    async def _held(self, runtime_ids: Collection[str]) -> AsyncIterator[None]:
        """Release ``runtime_ids`` when the block ends, however it ends."""
        try:
            yield
        finally:
            # Cancellation can arrive before or during lock acquisition. Keep
            # retrying in a separate task so no reservation can be stranded.
            release = asyncio.create_task(self._release(runtime_ids))
            try:
                await asyncio.shield(release)
            except asyncio.CancelledError:
                await release
                raise

    async def claim_exact(self, engine: "Terrarium", runtime_id: str) -> bool:
        """Claim an unreserved direct-add ID without holding startup I/O."""
        async with self._lock:
            if runtime_id in engine._creatures or runtime_id in self._reserved:
                return False
            self._reserved.add(runtime_id)
            return True

    async def release_exact(self, runtime_id: str) -> None:
        """Release one direct-add claim after insertion succeeds or fails."""
        await self._release([runtime_id])

    async def _release(self, runtime_ids: Iterable[str]) -> None:
        async with self._lock:
            self._reserved.difference_update(runtime_ids)


def _next_available_id(name: str, unavailable: set[str]) -> str:
    chosen = next_free(name, unavailable)
    unavailable.add(chosen)
    return chosen
