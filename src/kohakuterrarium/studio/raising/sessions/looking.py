"""What the page draws of what is raised."""

import asyncio
import math
from pathlib import Path
from typing import Any

from kohakuterrarium.modules.trigger.times import next_wakes
from kohakuterrarium.studio.raising.generations import START, Generation
from kohakuterrarium.studio.raising.record import Raised, is_team
from kohakuterrarium.studio.raising.sessions.keeping import Keeping
from kohakuterrarium.studio.raising.sessions.loading import Loading
from kohakuterrarium.studio.raising.sessions.place import KEEPER_LOOK, Place, facts
from kohakuterrarium.studio.raising.team.recipe import recipe_file


class Looking(Loading, Keeping):
    """The facts of both sessions, and of the files."""

    async def look(self) -> dict[str, Any]:
        """What the page draws; an idle trial takes over files that changed first.

        While the keeper works its files are half done, and the trial waits. When it has
        another name now the answer is only ``moved_to``, and ``became`` for a team that
        is one creature again.
        """
        place, record = await self.place(), await self.record()
        if record.moved_to:
            return {"moved_to": record.moved_to}
        if record.went_into and self.files.team and not self.files.is_there():
            return {"became": Path(record.went_into).name}
        self._looked_at(place)
        files = await self._state()
        known = await asyncio.to_thread(self._generations.rows)
        if record.asked and record.asked != files:
            async with place.lock:
                await self._note_change(place, record, files)
        if not self.works(record.keeper):
            async with place.lock:
                await self._take(place, record, files)
        works_in = self._trial_folder(record)
        return {
            "files": files,
            # What it asks of its user, such as a key: `{name, secret, given}`.
            "needs": await asyncio.to_thread(self.files.needs),
            "trial": {
                **facts(self.members(record.trial), record.trial),
                # Another one after every time the trial took its files again.
                "revision": f"{record.taken}.{place.takes.get(str(self.folder), 0)}",
                "current": record.taken == files,
                "works_in": str(works_in),
                # Whether that is the folder Studio made for it.
                "apart": place.records.is_work_folder(works_in),
                "fault": self._fault(place, files),
                "wakes": await self._wakes(record),
            },
            "keeper": {
                **facts(self.members(record.keeper), record.keeper),
                "look": KEEPER_LOOK,
            },
            # The picture of each creature by its name in a team, by "" of one alone.
            "looks": await self._looks(place, record),
            # Another one for every state the keeper changed; "" when nothing differs,
            # and after the first build, before which there was no creature.
            "before": (
                record.before
                if record.before != files
                and any(one.state == record.before and one.offered for one in known)
                else ""
            ),
            # Whether there is another generation to compare the present one with.
            "earlier": any(one.offered and one.state != files for one in known),
            "compared": self._compared(place),
            **await self._about_team(record),
        }

    async def _about_team(self, record: Raised) -> dict[str, Any]:
        """Of a team its ``members``, the creature it was ``grown_from``, and whether that
        is the last thing that happened (``fresh``); of a creature the ``team`` it grew
        into."""
        if not self.files.team:
            grew = Path(record.went_into)
            there = is_team(grew) and await asyncio.to_thread(recipe_file(grew).is_file)
            return {"team": grew.name} if there else {}
        rows = await asyncio.to_thread(self.files.rows)
        known = await asyncio.to_thread(self._generations.rows)
        live = {one.name: one for one in self.members(record.trial)}
        return {
            "members": [{**row, **_doing(live.get(row["name"]))} for row in rows],
            "grown_from": Path(record.grown_from).name,
            "fresh": bool(record.grown_from) and _just_grown(known),
        }

    async def _wakes(self, record: Raised) -> list[dict[str, Any]]:
        """The timers and schedules with the time each is due, the first one first, and
        the happenings; none of them wakes the trial by itself. Those of a team say of
        which ``creature``."""
        if members := self.members(record.trial):
            rows = [
                row | ({"creature": one.name} if self.files.team else {})
                for one in members
                for row in next_wakes(one.agent.trigger_manager.by_id())
            ]
        else:
            rows = await asyncio.to_thread(self.files.times)
        return sorted(rows, key=lambda row: row["at"] or math.inf)

    def _compared(self, place: Place) -> dict[str, Any] | None:
        """The two generations that are compared, or None. The first one is ``without``
        that plugin."""
        pair = place.pairs.get(str(self.folder))
        if pair is None:
            return None
        sides = [
            {"generation": one.generation, **facts(self.members(one.path), one.path)}
            for one in pair.sides
        ]
        return {
            "sides": sides,
            "works_in": pair.works_in,
            "copied": pair.copied,
            "without": pair.without,
        }


def _just_grown(known: list[Generation]) -> bool:
    """Whether a team has changed at most once since the creature became one."""
    since = [one.by for one in known]
    if START in since:
        since = since[len(since) - since[::-1].index(START) :]
    return len(since) <= 1


def _doing(creature: Any) -> dict[str, Any]:
    """What a member of a team does in the trial; ``creature_id`` is "" before it is
    in there."""
    found = facts([creature] if creature is not None else [], "")
    return {
        "creature_id": found.get("creature_id", ""),
        "busy": found["busy"],
        "asks": found["asks"],
    }


__all__ = ["Looking"]
