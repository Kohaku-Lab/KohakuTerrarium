"""The trial and the keeper as loaded sessions; the trial follows the files."""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.plugins.permgate.ordered import ORDERED
from kohakuterrarium.core.trigger_manager import CLOCK_RESTS
from kohakuterrarium.errors import ConflictError, InvalidRequestError
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.store.lifecycle.brief import opened_briefly
from kohakuterrarium.studio.manage.targets import session_path
from kohakuterrarium.studio.manage.unattended import (
    STARTED_BY,
    mark_started,
    started_by,
)
from kohakuterrarium.studio.node.sessions.changing.remaking import renew_prompts
from kohakuterrarium.studio.node.sessions.changing.rereading import (
    reread_saved,
    reread_session,
)
from kohakuterrarium.studio.node.sessions.start import start_creature
from kohakuterrarium.studio.node.sessions.stopping import stop_session
from kohakuterrarium.studio.persistence.resume.one_at_a_time import (
    one_end,
    one_resume,
)
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.raising.keeper.desk import DESK_KEY, SECTION, KeeperDesk
from kohakuterrarium.studio.raising.keeper.ordered import by_keeper, by_trial
from kohakuterrarium.studio.raising.keeper.tools import KeeperTool
from kohakuterrarium.studio.raising.needs import give_all
from kohakuterrarium.studio.raising.record import Raised
from kohakuterrarium.studio.raising.sessions.place import (
    KEEPER_LOOK,
    TRIAL,
    Place,
    Placed,
)
from kohakuterrarium.studio.sessions.live.tracking import STUDIO, keep
from kohakuterrarium.studio.sessions.stop.marks import mark_copies, stopped_mark
from kohakuterrarium.terrarium.creature.looks import wear_look
from kohakuterrarium.terrarium.creature.ops import agent_working_dir
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

KEEPER_CREATURE = Path(__file__).parents[1] / "keeper" / "creature"


class Loading(Placed):
    """Opening the two sessions, having them follow the files, and ending them."""

    async def open(self, kind: str) -> Any:
        """The creature of the trial or of the keeper, loaded; the trial as files say.

        When they cannot be loaded, an open trial stays what it was and :meth:`look`
        tells why.
        """
        place, record = await self.place(), await self.record()
        async with place.lock:
            creature = self.live(getattr(record, kind))
            if creature is None:
                creature = await self._load(place, record, kind)
            if kind == TRIAL:
                await self._take(place, record, await self._state())
                creature = self.live(record.trial)
                self._let_work(record.trial)
            else:
                await self._equip(creature)
        self._looked_at(place)
        return creature

    async def _load(self, place: Place, record: Raised, kind: str) -> Any:
        path = getattr(record, kind)
        if not path or not await asyncio.to_thread(_exists, path):
            return await self._start(place, record, kind)
        await asyncio.to_thread(keep, path, self.mark())
        async with one_resume(path):
            # Whoever else goes on with it, such as a Gems, may have loaded it meanwhile.
            if (creature := self.live(path)) is not None:
                return creature
            fresh: frozenset[str] = frozenset()
            if kind == TRIAL:
                files, changed, states = await self._changed(record)
                await asyncio.to_thread(_mark_clock, current_file(path), True)
                fresh = await reread_saved(
                    current_file(path), str(self.folder), changed, record.renamed
                )
                _note_taken(record, files, states)
            session = await resume_session(self.service, current_file(path))
            renew_prompts(self.engine, session.session_id, fresh)
        await asyncio.to_thread(place.records.save)
        return self.live(path)

    async def _start(self, place: Place, record: Raised, kind: str) -> Any:
        if kind == TRIAL:
            pwd = self._trial_folder(record)
            files, _, states = await self._changed(record)
            await asyncio.to_thread(pwd.mkdir, parents=True, exist_ok=True)
            # It starts with the picture that is kept.
            await self._looks(place, record)
            session = await self.files.start(self.service, pwd)
            _note_taken(record, files, states)
            record.works_in = str(pwd)
        else:
            session = await start_creature(
                self.service,
                config_path=str(KEEPER_CREATURE),
                pwd=str(Path(self.workspace)),
                watched=True,
                comes_back=False,
            )
        path = session_path(self.service, session.session_id)
        try:
            store = self.engine._session_stores[session.session_id]
            about = self.mark()
            await mark_started(store, STUDIO, str(self.folder), kind, about=about)
            await asyncio.to_thread(keep, path, about)
            setattr(record, kind, path)
            await asyncio.to_thread(place.records.save)
        except BaseException:
            # Nobody would know it: the next start makes another one.
            setattr(record, kind, "")
            await self.end(path)
            raise
        return self.live(path)

    async def _equip(self, creature: Any) -> None:
        """Give the keeper the way to its creature."""
        desk = KeeperDesk(self)
        environment = self.engine._environments[creature.graph_id]
        environment.register(DESK_KEY, desk)
        environment.register(ORDERED, by_keeper(self))
        await wear_look(self.engine, creature, KEEPER_LOOK)
        registry = creature.agent.registry
        for tool in map(registry.get_tool, registry.list_tools()):
            if isinstance(tool, KeeperTool):
                tool.of_a_team = desk.may_have_teams
        section = await asyncio.to_thread(desk.section)
        creature.agent.set_system_prompt_section(SECTION, section)

    def _let_work(self, path: str) -> None:
        """Let the creatures on trial work without asking in the folder made for them."""
        members = self.members(path)
        for one in members:
            # A question of the trial waits for the user, who has its page open.
            one.agent.output_router.look_nearby(lambda: True)
        if members:
            environment = self.engine._environments[members[0].graph_id]
            own = by_trial(self.own_trial_folder, lambda: self.own_tools(path))
            environment.register(ORDERED, own)

    # ── following the files ──────────────────────────────────────

    async def _changed(
        self, record: Raised
    ) -> tuple[str, set[str] | None, dict[str, str]]:
        """The state of the files, the members of a team that they changed since the trial
        took them, and the state of each; None instead of the members is all."""

        def read() -> tuple[str, dict[str, str]]:
            files = self.files
            return files.generations.state(), files.states()

        files, states = await asyncio.to_thread(read)
        if not (states and record.taken):
            return files, None, states
        known = record.taken_of
        return files, {one for one in states if states[one] != known.get(one)}, states

    async def _take(self, place: Place, record: Raised, files: str) -> None:
        """Let the loaded trial go on with changed files, unless it is at work."""
        creature = self.live(record.trial)
        if creature is None or record.taken == files or self._fault(place, files):
            return
        if self.works(record.trial):
            return
        files, changed, states = await self._changed(record)
        try:
            await reread_session(
                self.service,
                session_id=creature.graph_id,
                folder=str(self.folder),
                choices=False,
                changed=changed,
                renamed=record.renamed,
            )
        except Exception as exc:  # noqa: BLE001 - told on the page and to the keeper
            logger.warning("Changed files not taken over", error=str(exc))
            place.faults[str(self.folder)] = files, str(exc)
            return
        self._let_work(record.trial)
        place.faults.pop(str(self.folder), None)
        place.takes[str(self.folder)] = place.takes.get(str(self.folder), 0) + 1
        _note_taken(record, files, states)
        await asyncio.to_thread(place.records.save)

    def _fault(self, place: Place, files: str) -> str:
        told = place.faults.get(str(self.folder))
        return told[1] if told is not None and told[0] == files else ""

    async def give(self, values: dict[str, str]) -> None:
        """Keep what the creature needs from its user; an idle trial takes it at once."""
        place, record = await self.place(), await self.record()
        async with place.lock:
            await asyncio.to_thread(give_all, values)
            place.faults.pop(str(self.folder), None)
            record.taken = ""
            await asyncio.to_thread(place.records.save)

    # ── where the trial works ────────────────────────────────────

    async def work_in(self, folder: str) -> None:
        """Have the trial work in another folder; its conversation goes on."""
        if not await asyncio.to_thread(Path(folder).is_dir):
            raise InvalidRequestError(f"There is no folder {folder}")
        place, record = await self.place(), await self.record()
        async with place.lock:
            if self.live(record.trial) is None and record.trial:
                # Its session has the folder it last worked in.
                await self._load(place, record, TRIAL)
            elif self.works(record.trial):
                raise ConflictError("The creature is at work in its trial")
            for one in self.members(record.trial):
                await self.service.set_working_dir(one.creature_id, folder)
            record.works_in = folder
            await asyncio.to_thread(place.records.save)

    async def works_in(self) -> Path:
        """The folder the trial works in, or would."""
        return self._trial_folder(await self.record())

    async def trial_agent(self, creature: str = "") -> Any:
        """The agent of the loaded trial, None unless it has the files as they are."""
        record = await self.record()
        if self.live(record.trial) is None or record.taken != await self._state():
            return None
        return self.member(record.trial, creature).agent

    def _trial_folder(self, record: Raised) -> Path:
        if (trial := self.live(record.trial)) is not None:
            return Path(agent_working_dir(trial.agent))
        chosen = record.works_in or self._works_in
        return Path(chosen or self._records.work_folder(self.folder))

    def own_trial_folder(self) -> Path | None:
        """The folder Studio made for the trial, None while it works in another one."""
        folder = self._trial_folder(self._records.of(self.folder))
        return folder if self._records.is_work_folder(folder) else None

    def own_tools(self, path: str) -> set[str]:
        """The tools the creatures of a session bring as files of their own."""
        return {
            one.name
            for member in self.members(path)
            for one in member.agent.config.tools
            if one.type == "custom"
        }

    async def wake(self, trigger_id: str, creature: str = "") -> None:
        """Send the trial what that trigger sends when its time or happening comes."""
        await self.open(TRIAL)
        trial = self.member((await self.record()).trial, creature)
        try:
            trial.agent.trigger_manager.fire(trigger_id)
        except KeyError as exc:
            raise InvalidRequestError(
                f"The creature on trial has no time or happening {trigger_id!r}"
            ) from exc

    # ── ending them ──────────────────────────────────────────────

    async def start_over(self, kind: str) -> None:
        """End the conversation, which History keeps; the next message begins one."""
        place, record = await self.place(), await self.record()
        async with place.lock:
            if kind == TRIAL:
                record.works_in = str(self._trial_folder(record))
                await self._note_said(record)
            else:
                record.asked = record.asked_for = record.before = ""
            await self.end(getattr(record, kind))
            setattr(record, kind, "")
            if kind == TRIAL:
                record.heard, record.heard_by = 0, {}
            place.faults.pop(str(self.folder), None)
            await asyncio.to_thread(place.records.save)

    async def end(self, path: str) -> None:
        """End the conversation of that session file; History keeps it."""
        if not path:
            return
        async with one_end(path, how="ended"):
            if (creature := self.live(path)) is not None:
                await stop_session(
                    self.service, session_id=creature.graph_id, end_conversation=True
                )
            else:
                ended = stopped_mark(end_conversation=True)
                await asyncio.to_thread(mark_copies, [current_file(path)], ended)
            # Whoever goes on with it from History has a session like any other.
            await asyncio.to_thread(_mark_clock, current_file(path), False)

    async def unload(self, path: str) -> None:
        creature = self.live(path)
        if creature is not None:
            await stop_session(self.service, session_id=creature.graph_id)

    async def _belong_here(self, record: Raised) -> None:
        """Have the sessions of the record say that they are of what is raised here."""
        about = self.mark()
        for path in (record.trial, record.keeper):
            if (creature := self.live(path)) is not None:
                store = self.engine._session_stores[creature.graph_id]
                now = {**started_by(store), **about}
                await store.run(store.meta.__setitem__, STARTED_BY, now)
            elif path:
                await asyncio.to_thread(_mark_file, current_file(path), about)
            if path:
                await asyncio.to_thread(keep, path, about)
        if (keeper := self.live(record.keeper)) is not None:
            await self._equip(keeper)


def _note_taken(record: Raised, files: str, states: dict[str, str]) -> None:
    """The trial has the files in this state."""
    record.taken, record.taken_of, record.renamed = files, states, {}


def _exists(path: str) -> bool:
    return current_file(path).exists()


def _mark_clock(file: Path, rests: bool) -> None:
    """Write into a session that is not loaded whether its clock rests, unless it says so."""
    if file.exists() and bool(_said(file, CLOCK_RESTS)) != rests:
        _write(file, CLOCK_RESTS, rests)


def _mark_file(file: Path, about: dict[str, str]) -> None:
    """The same for whose session it is."""
    if file.exists():
        _write(file, STARTED_BY, {**(_said(file, STARTED_BY) or {}), **about})


def _said(file: Path, key: str) -> Any:
    return read_session_meta(file, keys=(key,)).get(key)


def _write(file: Path, key: str, value: Any) -> None:
    with opened_briefly(file) as store:
        store.meta[key] = value


__all__ = ["Loading"]
