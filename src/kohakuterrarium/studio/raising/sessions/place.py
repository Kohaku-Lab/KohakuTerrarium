"""What the raising of creatures keeps in memory, and how it finds a session of theirs."""

import asyncio
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.core.jobs.job import WAITS_FOR_USER
from kohakuterrarium.errors import ConflictError, InvalidRequestError, KTError
from kohakuterrarium.looks import named, pick
from kohakuterrarium.session.files import lasting_path
from kohakuterrarium.studio.node.sessions.changing.rereading import is_at_work
from kohakuterrarium.studio.raising.compare import Pair
from kohakuterrarium.studio.raising.files import CreatureFiles, files_of
from kohakuterrarium.studio.raising.generations import Generations
from kohakuterrarium.studio.raising.record import WHOSE, Raised, Records
from kohakuterrarium.studio.raising.team.files import TeamFiles
from kohakuterrarium.studio.sessions.live.tracking import STUDIO
from kohakuterrarium.terrarium.session.autosession import default_session_dir

TRIAL, KEEPER = "trial", "keeper"
# The picture that stands for the keeper, which no creature on trial is given.
KEEPER_LOOK = "fluorite"


@dataclass
class Place:
    """What the raising of creatures keeps in memory for one engine."""

    records: Records
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    # When a page last looked at a creature, by its folder.
    looked: dict[str, float] = field(default_factory=dict)
    # Why the files of a creature could not be taken over, and what they were then.
    faults: dict[str, tuple[str, str]] = field(default_factory=dict)
    # How often the trial took its files or what the user gave it, by its folder.
    takes: dict[str, int] = field(default_factory=dict)
    # The comparison that is open, by the folder of the creature.
    pairs: dict[str, Pair] = field(default_factory=dict)
    # What of it the page shows, by its folder.
    opened: dict[str, str] = field(default_factory=dict)
    sweeper: asyncio.Task | None = None


_places: WeakKeyDictionary[Any, Place] = WeakKeyDictionary()


class Placed:
    """What is raised in ``folder``, as files and as a record; the files decide.

    It is a creature, or a team when ``folder`` is one of a recipe. ``workspace`` is the
    folder the keeper works in, and ``works_in`` where a trial does; without one it gets
    a folder of its own.
    """

    def __init__(
        self,
        service: Any,
        folder: str | Path,
        workspace: str = "",
        works_in: str = "",
    ) -> None:
        self.service = service
        self.engine = service.engine
        self.folder = Path(folder)
        self.workspace = workspace or str(self.folder.parent.parent)
        self._works_in = works_in

    @property
    def files(self) -> CreatureFiles | TeamFiles:
        return files_of(self.folder, self.workspace)

    @property
    def _generations(self) -> Generations:
        return self.files.generations

    def _generations_of(self, member: str) -> Generations:
        """Those of one member of the team, of all of it with ""."""
        if not member:
            return self._generations
        if not self.files.team:
            raise InvalidRequestError("Only a team has members")
        return self.files.generations.of_member(member)

    async def _state(self) -> str:
        """The mark of what the files say now."""
        return await asyncio.to_thread(self._generations.state)

    async def place(self) -> Place:
        """The records of this engine, with what another process changed in them."""
        place = _places.get(self.engine)
        if place is None:
            home = default_session_dir(self.engine)
            place = Place(await asyncio.to_thread(Records.at, home))
            return _places.setdefault(self.engine, place)
        place.records.take_in(await asyncio.to_thread(place.records.changed))
        return place

    async def record(self) -> Raised:
        records = (await self.place()).records
        if records.of(self.folder).moved_to:
            # Another creature may have the name by now.
            if await asyncio.to_thread(self.folder.is_dir):
                records.forget(self.folder)
        return records.of(self.folder)

    @property
    def _records(self) -> Records:
        """The records, for what runs once they were read."""
        return _places[self.engine].records

    # ── its pictures ─────────────────────────────────────────────

    def _look_of(self, record: Raised, name: str = "") -> str:
        """The picture of the creature, in a team of its member ``name``; one that has
        none yet gets one, unlike those of the others and the keeper."""
        if not record.looks.get(name):
            near = [*record.looks.values(), KEEPER_LOOK]
            record.looks[name] = pick(near, self.engine.looks_taken())
        return record.looks[name]

    def _stated_look(self, name: str) -> str:
        """The picture the config of a creature names, "" without one (requires blocking)."""
        try:
            return named(self.files.config_of(name).look)
        except KTError:
            return ""

    async def _looks(self, place: Place, record: Raised) -> dict[str, str]:
        """The pictures by name, "" for a creature alone: what the config names, else that
        of the trial."""
        before = dict(record.looks)
        team = self.files.team
        for one in self.members(record.trial) if team else [self.live(record.trial)]:
            if one is not None and one.look:
                record.looks[one.name if team else ""] = one.look
        names = [""]
        if team:
            names = [row["name"] for row in await asyncio.to_thread(self.files.rows)]
        for name in names:
            if stated := await asyncio.to_thread(self._stated_look, name):
                record.looks[name] = stated
        found = {name: self._look_of(record, name) for name in names}
        if record.looks != before:
            await asyncio.to_thread(place.records.save)
        return found

    # ── its sessions ─────────────────────────────────────────────

    def members(self, path: str) -> list[Any]:
        """The creatures of the session with that file while it is loaded, the one the
        user speaks with first."""
        for session_id, store in self.engine._session_stores.items():
            if path and lasting_path(store.path) == path:
                known = [
                    one
                    for one in self.engine.list_creatures()
                    if one.graph_id == session_id
                ]
                return sorted(known, key=lambda one: not one.is_privileged)
        return []

    def live(self, path: str) -> Any:
        """The creature the user speaks with in that session, None while it is not loaded."""
        return next(iter(self.members(path)), None)

    def member(self, path: str, name: str) -> Any:
        """The creature of that name in a loaded session, the first one without a name."""
        known = self.members(path)
        fits = (one for one in known if not name or name in (one.name, one.creature_id))
        if (found := next(fits, None)) is None:
            names = ", ".join(one.name for one in known)
            raise InvalidRequestError(
                f"The trial has no creature {name!r}. It has: {names or 'none'}"
            )
        return found

    def works(self, path: str) -> bool:
        """Whether a creature of that session is at work."""
        return any(map(is_at_work, self.members(path)))

    def asking(self, path: str) -> list[Any]:
        """The creatures of that session that wait for an answer of the user."""
        return [one for one in self.members(path) if asks(one)]

    @property
    def may_have_teams(self) -> bool:
        """Whether it is a team, or the page can show one."""
        return self.files.team or self._records.of(self.folder).grows

    def _keeper_rests(self, record: Raised) -> None:
        if self.works(record.keeper):
            raise ConflictError("The keeper is at work on the creature")

    def mark(self) -> dict[str, str]:
        """How the sessions of this creature are kept."""
        return {"kind": STUDIO, "id": str(self.folder), WHOSE: self.whose()}

    def whose(self) -> str:
        """What the marks of its sessions call it."""
        return self._records.id_of(self.folder)

    def own_name(self) -> str:
        """A name for its folders that no other creature has."""
        return self._records.work_folder(self.folder).name


def facts(members: Iterable[Any], path: str) -> dict[str, Any]:
    """What the page draws of the session with that file: whether its ``members`` are
    ``busy``, and whether one of them ``asks`` the user."""
    members = list(members)
    if not members:
        return {"exists": bool(path), "session_id": "", "busy": False, "asks": False}
    return {
        "exists": True,
        "session_id": members[0].graph_id,
        "creature_id": members[0].creature_id,
        "busy": any(map(is_at_work, members)),
        "asks": any(map(asks, members)),
    }


def asks(creature: Any) -> bool:
    """Whether a creature waits for an answer of the user."""
    running = creature.agent.executor.get_running_jobs()
    return creature.agent.output_router.widgets.has_pending_reply() or any(
        job.waiting_for == WAITS_FOR_USER for job in running
    )


__all__ = ["KEEPER", "KEEPER_LOOK", "TRIAL", "Place", "Placed", "facts"]
