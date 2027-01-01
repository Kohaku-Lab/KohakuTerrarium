"""One creature or one team that is raised, and what is asked about all of them."""

import asyncio
from collections.abc import Callable
from typing import Any

from kohakuterrarium.errors import ConflictError
from kohakuterrarium.session.files import session_key
from kohakuterrarium.studio.node.attach.event_stream import is_shown
from kohakuterrarium.studio.node.sessions.changing.remaking import is_at_work
from kohakuterrarium.studio.raising.sessions.growing import Growing
from kohakuterrarium.studio.raising.sessions.place import KEEPER, TRIAL, Place, facts

# A session that nobody looks at is unloaded after this many seconds.
UNLOOKED_S = 600.0
LOOK_EVERY_S = 60.0


class Raising(Growing):
    """The sessions of the creature or the team in ``folder``; see :class:`Placed`.

    Every method runs on the loop of the engine.
    """

    async def begun(self, wish: str) -> None:
        """The creature was made for ``wish``, by which it is known until it has a name."""
        place, record = await self.place(), await self.record()
        async with place.lock:
            record.wish = next(iter(wish.strip().splitlines()), "").strip()
            await asyncio.to_thread(place.records.save)

    async def rename(self, name: str, description: str = "", member: str = "") -> None:
        """Give the creature another name, or the team, or a ``member`` of it; both
        conversations go along."""
        place, record = await self.place(), await self.record()
        async with place.lock:
            if self.works(record.trial):
                raise ConflictError("The creature is at work in its trial")
            await self.unload(record.trial)
            if member:
                self._needs_team()
                await self._rename_member(place, member, name, description)
            else:
                folder = await asyncio.to_thread(self.files.rename, name, description)
                if folder != self.folder:
                    if (pair := place.pairs.pop(str(self.folder), None)) is not None:
                        place.pairs[str(folder)] = pair
                    record = place.records.rename(self.folder, folder)
                    self.folder = folder
                    # A member may name files beside the recipe.
                    record.taken = ""
                record.wish = ""
            await asyncio.to_thread(place.records.save)
            if (keeper := self.live(record.keeper)) is not None:
                await self._equip(keeper)

    async def _rename_member(
        self, place: Place, old: str, new: str, description: str
    ) -> None:
        was = await asyncio.to_thread(self.files.folder_of, old)
        now = await asyncio.to_thread(self.files.rename_member, old, new, description)
        if was is not None and now is not None and now != was:
            place.records.rename(was, now)
        record = place.records.of(self.folder)
        if old != new:
            record.renamed[new] = record.renamed.pop(old, old)
            if look := record.looks.pop(old, ""):
                record.looks[new] = look
            if old in record.heard_by:
                record.heard_by[new] = record.heard_by.pop(old)

    async def forget(self) -> dict[str, Any] | None:
        """It was deleted: its conversations end, and their files stay. What Studio knew
        of it, for :meth:`remember`."""
        place, record = await self.place(), await self.record()
        async with place.lock:
            await self._end_pair(place)
            for path in (record.trial, record.keeper):
                await self.end(path)
            known = place.records.forget(self.folder)
            place.looked.pop(str(self.folder), None)
            await asyncio.to_thread(place.records.save)
            return known

    async def remember(self, known: dict[str, Any]) -> None:
        """It is back: its picture and its conversations are its own again."""
        place = await self.place()
        async with place.lock:
            place.records.remember(self.folder, known)
            await asyncio.to_thread(place.records.save)

    def _looked_at(self, place: Place) -> None:
        place.looked[str(self.folder)] = asyncio.get_running_loop().time()
        if place.sweeper is None or place.sweeper.done():
            place.sweeper = asyncio.create_task(_unload_unlooked(self.service, place))


async def marks(service: Any, creatures: str) -> dict[str, str]:
    """Which creatures of the folder ``creatures`` wait for the user or are at work.

    ``{name: "asks" | "busy"}``, by the names of their folders.
    """
    found = {}
    place = await Raising(service, creatures).place()
    for record in place.records.under(creatures):
        raising, pair = Raising(service, record.folder), place.pairs.get(record.folder)
        paths = [record.keeper, record.trial, *(pair.paths() if pair else ())]
        told = [facts(raising.members(one), one) for one in paths]
        for mark in ("asks", "busy"):
            if any(one[mark] for one in told):
                found[raising.folder.name] = mark
                break
    return found


async def load_saved(service: Any, path: str) -> bool:
    """Load the session of that file if it is the trial or the keeper of a creature."""
    place, key = await Raising(service, path).place(), session_key(path)
    for known, folder in place.records.sessions().items():
        if session_key(known) == key:
            kind = TRIAL if place.records.of(folder).trial == known else KEEPER
            await Raising(service, folder).open(kind)
            return True
    return False


async def _unload_unlooked(service: Any, place: Place) -> None:
    """Unload the sessions of creatures whose page is closed and that no client shows,
    until none is left."""
    now: Callable[[], float] = asyncio.get_running_loop().time
    while place.looked:
        await asyncio.sleep(LOOK_EVERY_S)
        for folder, at in list(place.looked.items()):
            if now() - at < UNLOOKED_S:
                continue
            raising, record = Raising(service, folder), place.records.of(folder)
            paths, pair = (record.trial, record.keeper), place.pairs.get(folder)
            all_paths = [*paths, *(pair.paths() if pair else ())]
            loaded = [one for path in all_paths for one in raising.members(path)]
            if any(map(is_shown, loaded)):
                place.looked[folder] = now()
                continue
            if any(map(is_at_work, loaded)):
                continue
            place.looked.pop(folder, None)
            async with place.lock:
                await raising._end_pair(place)
                for path in paths:
                    await raising.unload(path)


__all__ = ["Raising", "load_saved", "marks"]
