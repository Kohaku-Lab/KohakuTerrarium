"""The two sessions of a creature that is raised: its trial and its talk with the keeper."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.builtins.plugins.permgate.ordered import ORDERED
from kohakuterrarium.core.jobs.job import WAITS_FOR_USER
from kohakuterrarium.errors import ConflictError, InvalidRequestError
from kohakuterrarium.session.files import lasting_path
from kohakuterrarium.session.resume.target import current_file
from kohakuterrarium.studio.editors.creature_files import state_of_files
from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace
from kohakuterrarium.studio.manage.afar.rows import live_exchanges
from kohakuterrarium.studio.manage.targets import session_path
from kohakuterrarium.studio.manage.unattended import mark_started
from kohakuterrarium.studio.node.attach.event_stream import is_shown
from kohakuterrarium.studio.node.sessions.changing.rereading import (
    is_at_work,
    renew_prompts,
    reread_saved,
    reread_session,
)
from kohakuterrarium.studio.node.sessions.start import start_creature
from kohakuterrarium.studio.node.sessions.stopping import stop_session
from kohakuterrarium.studio.persistence.resume import resume_session
from kohakuterrarium.studio.raising.before import Before
from kohakuterrarium.studio.raising.keeper.desk import DESK_KEY, SECTION, KeeperDesk
from kohakuterrarium.studio.raising.keeper.ordered import by_keeper, by_trial
from kohakuterrarium.studio.raising.record import Raised, Records
from kohakuterrarium.studio.sessions.live.tracking import STUDIO, keep
from kohakuterrarium.studio.sessions.stop import marks
from kohakuterrarium.terrarium.creature.ops import agent_working_dir
from kohakuterrarium.terrarium.session.autosession import default_session_dir
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

TRIAL, KEEPER = "trial", "keeper"
KEEPER_CREATURE = Path(__file__).parent / "keeper" / "creature"
# How many exchanges of the trial the keeper is told, and how much of each side.
TRIED = 3
SAID_CHARS = 1500
# A session that nobody looks at is unloaded after this many seconds.
UNLOOKED_S = 600.0
LOOK_EVERY_S = 60.0


@dataclass
class _Place:
    """What the raising of creatures keeps in memory for one engine."""

    records: Records
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    # When a page last looked at a creature, by its folder.
    looked: dict[str, float] = field(default_factory=dict)
    # Why the files of a creature could not be taken over, and what they were then.
    faults: dict[str, tuple[str, str]] = field(default_factory=dict)
    sweeper: asyncio.Task | None = None


_places: WeakKeyDictionary[Any, _Place] = WeakKeyDictionary()


class Raising:
    """The sessions of the creature in ``folder``; the files of a creature decide.

    ``workspace`` is the folder the keeper works in, and ``works_in`` where a trial
    does; without one it gets a folder of its own. Every method runs on the loop of
    the engine.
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

    # ── what is there ────────────────────────────────────────────

    async def place(self) -> _Place:
        """The records of this engine, read once."""
        place = _places.get(self.engine)
        if place is None:
            home = default_session_dir(self.engine)
            place = _Place(await asyncio.to_thread(Records.at, home))
            place = _places.setdefault(self.engine, place)
        return place

    async def record(self) -> Raised:
        records = (await self.place()).records
        if records.of(self.folder).moved_to:
            # Another creature may have the name by now.
            if await asyncio.to_thread(self.folder.is_dir):
                records.forget(self.folder)
        return records.of(self.folder)

    def live(self, path: str) -> Any:
        """The creature of the session with that file while it is loaded, else None."""
        for session_id, store in self.engine._session_stores.items():
            if path and lasting_path(store.path) == path:
                known = [
                    one
                    for one in self.engine.list_creatures()
                    if one.graph_id == session_id
                ]
                main = [one for one in known if one.is_privileged] or known
                return main[0] if main else None
        return None

    async def look(self) -> dict[str, Any]:
        """What the page draws; an idle trial takes over files that changed first.

        While the keeper works its files are half done, and the trial waits.
        """
        place, record = await self.place(), await self.record()
        if record.moved_to:
            return {"moved_to": record.moved_to}
        self._looked_at(place)
        files = await asyncio.to_thread(state_of_files, self.folder)
        if record.asked and record.asked != files:
            async with place.lock:
                await self._note_change(place, record, files)
        keeper = self.live(record.keeper)
        if keeper is None or not is_at_work(keeper):
            async with place.lock:
                await self._take(place, record, files)
        works_in = self._trial_folder(place, record)
        return {
            "files": files,
            "trial": {
                **_facts(self.live(record.trial), record.trial),
                # Another one after every time the trial took its files again.
                "revision": record.taken,
                "current": record.taken == files,
                "works_in": str(works_in),
                # Whether that is the folder Studio made for it.
                "apart": place.records.is_work_folder(works_in),
                "fault": self._fault(place, files),
            },
            "keeper": _facts(self.live(record.keeper), record.keeper),
            # Another one for every state the keeper changed; "" when nothing differs.
            "before": "" if record.before == files else record.before,
        }

    def _looked_at(self, place: _Place) -> None:
        place.looked[str(self.folder)] = asyncio.get_running_loop().time()
        if place.sweeper is None or place.sweeper.done():
            place.sweeper = asyncio.create_task(_unload_unlooked(self.service, place))

    def _fault(self, place: _Place, files: str) -> str:
        told = place.faults.get(str(self.folder))
        return told[1] if told is not None and told[0] == files else ""

    def _trial_folder(self, place: _Place, record: Raised) -> Path:
        if (trial := self.live(record.trial)) is not None:
            return Path(agent_working_dir(trial.agent))
        chosen = record.works_in or self._works_in
        return Path(chosen or place.records.work_folder(self.folder))

    def own_trial_folder(self) -> Path | None:
        """The folder Studio made for the trial, None while it works in another one."""
        place = _places[self.engine]
        folder = self._trial_folder(place, place.records.of(self.folder))
        return folder if place.records.is_work_folder(folder) else None

    def own_tools(self) -> set[str]:
        """The tools the creature on trial brings as files of its own."""
        trial = self.live(_places[self.engine].records.of(self.folder).trial)
        tools = trial.agent.config.tools if trial is not None else []
        return {one.name for one in tools if one.type == "custom"}

    # ── opening them ─────────────────────────────────────────────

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
                files = await asyncio.to_thread(state_of_files, self.folder)
                await self._take(place, record, files)
                creature = self.live(record.trial)
                self._let_work(creature)
            else:
                self._equip(creature)
        self._looked_at(place)
        return creature

    async def _load(self, place: _Place, record: Raised, kind: str) -> Any:
        path = getattr(record, kind)
        if not path or not await asyncio.to_thread(_exists, path):
            return await self._start(place, record, kind)
        await asyncio.to_thread(keep, path, self._mark())
        if kind == TRIAL:
            files = await asyncio.to_thread(state_of_files, self.folder)
            await reread_saved(current_file(path), str(self.folder))
            record.taken = files
        session = await resume_session(self.service, current_file(path))
        if kind == TRIAL:
            renew_prompts(self.engine, session.session_id)
        await asyncio.to_thread(place.records.save)
        return self.live(path)

    async def _start(self, place: _Place, record: Raised, kind: str) -> Any:
        source, pwd = KEEPER_CREATURE, Path(self.workspace)
        if kind == TRIAL:
            source, pwd = self.folder, self._trial_folder(place, record)
            record.taken = await asyncio.to_thread(state_of_files, self.folder)
            await asyncio.to_thread(pwd.mkdir, parents=True, exist_ok=True)
            record.works_in = str(pwd)
        session = await start_creature(
            self.service,
            config_path=str(source),
            pwd=str(pwd),
            watched=True,
            comes_back=False,
        )
        store = self.engine._session_stores[session.session_id]
        await mark_started(store, STUDIO, str(self.folder), kind)
        path = session_path(self.service, session.session_id)
        await asyncio.to_thread(keep, path, self._mark())
        setattr(record, kind, path)
        await asyncio.to_thread(place.records.save)
        return self.live(path)

    def _mark(self) -> dict[str, str]:
        return {"kind": STUDIO, "id": str(self.folder)}

    def _equip(self, creature: Any) -> None:
        """Give the keeper the way to its creature."""
        desk = KeeperDesk(self)
        environment = self.engine._environments[creature.graph_id]
        environment.register(DESK_KEY, desk)
        environment.register(ORDERED, by_keeper(self))
        creature.agent.set_system_prompt_section(SECTION, desk.section())

    def _let_work(self, trial: Any) -> None:
        """Let the creature on trial work without asking in the folder made for it."""
        environment = self.engine._environments[trial.graph_id]
        environment.register(ORDERED, by_trial(self))
        # A question of the trial waits for the user, who has its page open.
        trial.agent.output_router.look_nearby(lambda: True)

    async def _take(self, place: _Place, record: Raised, files: str) -> None:
        """Let the loaded trial go on with changed files, unless it is at work."""
        creature = self.live(record.trial)
        if creature is None or record.taken == files or self._fault(place, files):
            return
        if is_at_work(creature):
            return
        try:
            await reread_session(
                self.service,
                session_id=creature.graph_id,
                folder=str(self.folder),
                choices=False,
            )
        except Exception as exc:  # noqa: BLE001 - told on the page and to the keeper
            logger.warning("Changed files not taken over", error=str(exc))
            place.faults[str(self.folder)] = files, str(exc)
            return
        self._let_work(self.live(record.trial))
        place.faults.pop(str(self.folder), None)
        record.taken = files
        await asyncio.to_thread(place.records.save)

    async def work_in(self, folder: str) -> None:
        """Have the trial work in another folder; its conversation goes on."""
        if not await asyncio.to_thread(Path(folder).is_dir):
            raise InvalidRequestError(f"There is no folder {folder}")
        place, record = await self.place(), await self.record()
        async with place.lock:
            if (trial := self.live(record.trial)) is not None:
                if is_at_work(trial):
                    raise ConflictError("The creature is at work in its trial")
                await self.service.set_working_dir(trial.creature_id, folder)
            elif record.trial:
                # Its session has the folder it last worked in.
                trial = await self._load(place, record, TRIAL)
                await self.service.set_working_dir(trial.creature_id, folder)
            record.works_in = folder
            await asyncio.to_thread(place.records.save)

    # ── what the keeper changed ──────────────────────────────────

    def _before(self, place: _Place, record: Raised) -> Before:
        return Before(place.records.before_file(record), self.folder)

    async def keep_before(self) -> None:
        """Keep the files as they are: the user asks the keeper for something."""
        place, record = await self.place(), await self.record()
        async with place.lock:
            before = self._before(place, record)
            record.asked = await asyncio.to_thread(before.keep)
            if not record.asked:
                record.before = ""
            await asyncio.to_thread(place.records.save)

    async def _note_change(self, place: _Place, record: Raised, files: str) -> None:
        """The files, now of the state ``files``, are others than when the user asked."""
        if not record.asked or record.asked == files:
            return
        await asyncio.to_thread(self._before(place, record).take)
        record.before, record.asked = record.asked, ""
        await asyncio.to_thread(place.records.save)

    async def note_made(self) -> None:
        """The keeper has answered: note which files it made, if it changed any."""
        place, record = await self.place(), await self.record()
        async with place.lock:
            before = self._before(place, record)
            files = await asyncio.to_thread(state_of_files, self.folder)
            if record.asked == files:
                record.asked = ""
                await asyncio.to_thread(before.let_go)
                await asyncio.to_thread(place.records.save)
                return
            await self._note_change(place, record, files)
            if record.before:
                await asyncio.to_thread(before.note_made)

    async def compared(self) -> dict[str, Any]:
        """The creature as the keeper found it; see :meth:`Before.compared`."""
        place, record = await self.place(), await self.record()
        if not record.before:
            raise InvalidRequestError("The keeper has changed nothing yet")
        found = await asyncio.to_thread(self._before(place, record).compared)
        return {"id": record.before, **found}

    async def restore(self, files: list[str]) -> None:
        """Make files of the creature what they were before the keeper."""
        place, record = await self.place(), await self.record()
        keeper = self.live(record.keeper)
        if keeper is not None and is_at_work(keeper):
            raise ConflictError("The keeper is at work on the creature")
        if record.before:
            before = self._before(place, record)
            await asyncio.to_thread(before.restore, files)

    async def _drop_before(self, place: _Place, record: Raised) -> None:
        if record.before_in:
            await asyncio.to_thread(self._before(place, record).drop)
        record.asked = record.before = record.before_in = ""

    async def tried(self) -> list[dict[str, Any]]:
        """What was said in the trial that the keeper has not heard; now it has."""
        place, record = await self.place(), await self.record()
        async with place.lock:
            trial = self.live(record.trial)
            if trial is None or is_at_work(trial):
                return []
            said = [
                one
                for one in live_exchanges(trial, TRIED, SAID_CHARS)
                if one["turn"] > record.heard
            ]
            if said:
                record.heard = said[-1]["turn"]
                await asyncio.to_thread(place.records.save)
            return said

    async def heard(self) -> None:
        """The keeper knows the whole trial: it just spoke there itself."""
        place, record = await self.place(), await self.record()
        async with place.lock:
            if last := live_exchanges(self.live(record.trial), 1, 0):
                record.heard = last[0]["turn"]
                await asyncio.to_thread(place.records.save)

    # ── ending them ──────────────────────────────────────────────

    async def start_over(self, kind: str) -> None:
        """End the conversation, which History keeps; the next message begins one."""
        place, record = await self.place(), await self.record()
        async with place.lock:
            if kind == TRIAL:
                record.works_in = str(self._trial_folder(place, record))
            else:
                await self._drop_before(place, record)
            await self._end(getattr(record, kind))
            setattr(record, kind, "")
            if kind == TRIAL:
                record.heard = 0
            place.faults.pop(str(self.folder), None)
            await asyncio.to_thread(place.records.save)

    async def _end(self, path: str) -> None:
        if (creature := self.live(path)) is not None:
            await stop_session(
                self.service, session_id=creature.graph_id, end_conversation=True
            )
        elif path:
            ended = marks.stopped_mark(end_conversation=True)
            await asyncio.to_thread(marks.mark_copies, [current_file(path)], ended)

    async def _unload(self, path: str) -> None:
        creature = self.live(path)
        if creature is not None:
            await stop_session(self.service, session_id=creature.graph_id)

    async def rename(self, name: str, description: str = "") -> None:
        """Give the creature another name; both conversations go along."""
        place, record = await self.place(), await self.record()
        async with place.lock:
            trial = self.live(record.trial)
            if trial is not None and is_at_work(trial):
                raise ConflictError("The creature is at work in its trial")
            await self._unload(record.trial)
            workspace = LocalWorkspace.open(self.workspace)
            folder = await asyncio.to_thread(
                workspace.rename_creature, self.folder.name, name, description
            )
            if folder != self.folder:
                record = place.records.rename(self.folder, folder)
                self.folder = folder
                await asyncio.to_thread(place.records.save)
            if (keeper := self.live(record.keeper)) is not None:
                self._equip(keeper)

    async def forget(self) -> None:
        """The creature was deleted: its conversations end, and History keeps them."""
        place, record = await self.place(), await self.record()
        async with place.lock:
            for path in (record.trial, record.keeper):
                await self._end(path)
            await self._drop_before(place, record)
            place.records.forget(self.folder)
            place.looked.pop(str(self.folder), None)
            await asyncio.to_thread(place.records.save)


def _exists(path: str) -> bool:
    return current_file(path).exists()


def _facts(creature: Any, path: str) -> dict[str, Any]:
    if creature is None:
        return {"exists": bool(path), "session_id": "", "busy": False, "asks": False}
    running = creature.agent.executor.get_running_jobs()
    return {
        "exists": True,
        "session_id": creature.graph_id,
        "creature_id": creature.creature_id,
        "busy": is_at_work(creature),
        # Whether it waits for an answer of the user.
        "asks": creature.agent.output_router.widgets.has_pending_reply()
        or any(job.waiting_for == WAITS_FOR_USER for job in running),
    }


async def marks(service: Any, creatures: str) -> dict[str, str]:
    """Which creatures of the folder ``creatures`` wait for the user or are at work.

    ``{name: "asks" | "busy"}``, by the names of their folders.
    """
    found = {}
    for record in (await Raising(service, creatures).place()).records.under(creatures):
        raising = Raising(service, record.folder)
        facts = [
            _facts(raising.live(one), one) for one in (record.keeper, record.trial)
        ]
        for mark in ("asks", "busy"):
            if any(one[mark] for one in facts):
                found[raising.folder.name] = mark
                break
    return found


async def _unload_unlooked(service: Any, place: _Place) -> None:
    """Unload the sessions of creatures whose page is closed and that no client shows,
    until none is left."""
    now: Callable[[], float] = asyncio.get_running_loop().time
    while place.looked:
        await asyncio.sleep(LOOK_EVERY_S)
        for folder, at in list(place.looked.items()):
            if now() - at < UNLOOKED_S:
                continue
            raising, record = Raising(service, folder), place.records.of(folder)
            paths = (record.trial, record.keeper)
            loaded = [one for one in map(raising.live, paths) if one]
            if any(map(is_shown, loaded)):
                place.looked[folder] = now()
                continue
            if any(map(is_at_work, loaded)):
                continue
            place.looked.pop(folder, None)
            async with place.lock:
                for path in paths:
                    await raising._unload(path)


__all__ = ["KEEPER", "TRIAL", "Raising", "marks"]
