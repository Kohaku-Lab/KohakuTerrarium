"""The generations of what is raised, and what was tried between them."""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.manage.afar.rows import live_exchanges
from kohakuterrarium.studio.raising.compare import end_pair, say_to_both, start_pair
from kohakuterrarium.studio.raising.generations import HAND
from kohakuterrarium.studio.raising.generations import KEEPER as BY_KEEPER
from kohakuterrarium.studio.raising.record import Raised
from kohakuterrarium.studio.raising.sessions.place import KEEPER, Place, Placed

# How many exchanges of the trial the keeper is told, and how much of each side.
TRIED = 3
SAID_CHARS = 1500
# How many messages of the trial are remembered for a comparison, and up to which length.
SAID, WHOLE_CHARS = 5, 8000
# How much is kept of what the page says it shows.
OPENED_CHARS = 200


class Keeping(Placed):
    """Keeping the files as they are, comparing them and going back."""

    async def keep_before(self, asked_for: str = "") -> None:
        """Keep the files as they are: the user asks the keeper for something."""
        place, record = await self.place(), await self.record()
        async with place.lock:
            await self._keep_keepers(record)
            record.asked = await asyncio.to_thread(self._generations.keep, HAND)
            record.asked_for = asked_for or " "
            if not record.asked:
                record.before = ""
            await asyncio.to_thread(place.records.save)

    async def _keep_keepers(self, record: Raised) -> None:
        """Keep what the keeper made of the files since it was asked."""
        if record.asked_for and record.asked != await self._state():
            await asyncio.to_thread(self._generations.keep, BY_KEEPER, record.asked_for)

    async def _keep_now(self, record: Raised) -> None:
        """Keep the files as they are, whoever wrote them."""
        await self._keep_keepers(record)
        await asyncio.to_thread(self._generations.keep, HAND)

    async def _note_change(self, place: Place, record: Raised, files: str) -> None:
        """The files, now of the state ``files``, are others than when the user asked."""
        if not record.asked or record.asked == files:
            return
        record.before, record.asked = record.asked, ""
        await asyncio.to_thread(place.records.save)

    async def note_made(self) -> None:
        """The keeper has answered: what it made of the files is a generation."""
        place, record = await self.place(), await self.record()
        async with place.lock:
            await self._keep_keepers(record)
            await self._note_change(place, record, await self._state())
            record.asked = record.asked_for = ""
            await asyncio.to_thread(place.records.save)

    async def compared_before(self, member: str = "") -> dict[str, Any]:
        """The creature as the keeper found it; see :meth:`Generations.compared`. With
        ``member`` that one of the team."""
        before = await self._before()
        found = await asyncio.to_thread(
            lambda: self._generations_of(member).compared(before.id)
        )
        return {"id": before.state, "generation": before.id, **found}

    async def _before(self) -> Any:
        record = await self.record()
        known = await asyncio.to_thread(self._generations.of_state, record.before)
        if not record.before or known is None:
            raise InvalidRequestError("The keeper has changed nothing yet")
        return known

    async def restore(
        self, files: list[str], member: str = "", talk: bool = False
    ) -> None:
        """Make files of the creature, or of a member of the team, what they were
        before the keeper; with ``talk`` also how the members of the team talk."""
        self._keeper_rests(await self.record())
        if talk and not self.files.team:
            raise InvalidRequestError("Only a team has members")
        before = await self._before()

        def put_back() -> None:
            self._generations_of(member).restore(before.id, files)
            if talk:
                self._generations.talk_again(before.id)

        await asyncio.to_thread(put_back)

    async def generations(self) -> dict[str, Any]:
        """Those there are, the newest first, and the messages it was tried with."""
        await self._note_said(await self.record())
        files = await self._state()
        rows = await asyncio.to_thread(self._generations.rows)
        said = await asyncio.to_thread(self._generations.said)
        told = [
            {"id": one.id, "at": one.at, "by": one.by, "why": one.why}
            | {"now": one.state == files}
            for one in reversed(rows)
            if one.offered
        ]
        return {"generations": told, "said": said}

    async def _note_said(self, record: Raised) -> None:
        if (trial := self.live(record.trial)) is None:
            return
        told = [
            one["user"]
            for one in live_exchanges(trial, SAID, WHOLE_CHARS)
            if one.get("by", KEEPER) == KEEPER
        ]
        await asyncio.to_thread(self._generations.note_said, told)

    async def go_back(self, generation: str, member: str = "") -> None:
        """Make the creature what it was in ``generation``; of a team, only ``member``
        when there is one."""
        place, record = await self.place(), await self.record()
        self._keeper_rests(record)
        async with place.lock:
            known = await asyncio.to_thread(
                self._generations.of_state, await self._state()
            )
            if known is not None and known.id == generation:
                return
            await asyncio.to_thread(self._go_back, generation, member)
            row = (await asyncio.to_thread(self._generations.rows))[-1]
            record.went_back = row.why or "an earlier state"
            record.asked = record.asked_for = record.before = ""
            await asyncio.to_thread(place.records.save)

    def _go_back(self, generation: str, member: str) -> None:
        if not member:
            self._generations.go_back(generation)
        elif self.files.team:
            self.files.generations.go_back_with(generation, member)
        else:
            raise InvalidRequestError("Only a team has members")

    # ── comparing two of them ────────────────────────────────────

    async def compare(self, left: str, right: str, without: str = "") -> None:
        """Load two generations beside each other; "" is the creature as it is now. The
        left one goes without the plugin ``without``."""
        place, record = await self.place(), await self.record()
        self._keeper_rests(record)
        async with place.lock:
            await self._end_pair(place)
            if not await asyncio.to_thread(self._generations.keep, HAND):
                raise InvalidRequestError("The files of the creature cannot be read")
            newest = (await asyncio.to_thread(self._generations.rows))[-1].id
            place.pairs[str(self.folder)] = await start_pair(
                self,
                (left or newest, right or newest),
                place.records.home,
                self._trial_folder(record),
                without,
            )

    async def say_to_both(self, messages: list[str]) -> None:
        """Give both the same messages, one after the other."""
        pair = (await self.place()).pairs.get(str(self.folder))
        if pair is None:
            raise InvalidRequestError("Nothing is compared")
        await asyncio.to_thread(self._generations.note_said, messages)
        say_to_both(self, pair, messages)

    async def end_comparison(self) -> None:
        place = await self.place()
        async with place.lock:
            await self._end_pair(place)

    async def _end_pair(self, place: Place, folder: Path | None = None) -> None:
        if (pair := place.pairs.pop(str(folder or self.folder), None)) is not None:
            await end_pair(self, pair)

    # ── what was tried ───────────────────────────────────────────

    async def show(self, what: str) -> None:
        """The page has ``what`` of the creature open, "" for all of it."""
        (await self.place()).opened[str(self.folder)] = what[:OPENED_CHARS]

    async def opened(self) -> str:
        return (await self.place()).opened.get(str(self.folder), "")

    async def went_back(self) -> str:
        """What the user went back from since the keeper last heard, once."""
        place, record = await self.place(), await self.record()
        told, record.went_back = record.went_back, ""
        if told:
            await asyncio.to_thread(place.records.save)
        return told

    async def tried(self) -> list[dict[str, Any]]:
        """What was said in the trial that the keeper has not heard; now it has.

        In a team each row names its ``creature``.
        """
        place, record = await self.place(), await self.record()
        async with place.lock:
            if self.works(record.trial):
                return []
            told = []
            for one in self.members(record.trial):
                told += [
                    {**said, "creature": one.name if self.files.team else ""}
                    for said in live_exchanges(one, TRIED, SAID_CHARS)
                    if said["turn"] > self._heard(record, one)
                ]
            if told:
                self._note_heard(record)
                await asyncio.to_thread(place.records.save)
            return told

    async def heard(self) -> None:
        """The keeper knows the whole trial: it just spoke there itself."""
        place, record = await self.place(), await self.record()
        async with place.lock:
            self._note_heard(record)
            await asyncio.to_thread(place.records.save)

    def _heard(self, record: Raised, creature: Any) -> int:
        if self.files.team:
            return record.heard_by.get(creature.name, 0)
        return record.heard

    def _note_heard(self, record: Raised) -> None:
        turns = {
            one.name: last[0]["turn"]
            for one in self.members(record.trial)
            if (last := live_exchanges(one, 1, 0))
        }
        if self.files.team:
            record.heard_by = turns
        elif trial := self.live(record.trial):
            record.heard = turns.get(trial.name, record.heard)


__all__ = ["Keeping"]
