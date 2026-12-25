"""The two sessions of a creature that is raised: its trial and its talk with the keeper."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from weakref import WeakKeyDictionary

from kohakuterrarium.builtins.plugins.permgate.ordered import ORDERED
from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.core.jobs.job import WAITS_FOR_USER
from kohakuterrarium.core.trigger_manager import CLOCK_RESTS
from kohakuterrarium.errors import ConflictError, InvalidRequestError, KTError
from kohakuterrarium.session.files import lasting_path, session_key
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.catalog.before_start import clock_times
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
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.raising.compare import (
    Pair,
    end_pair,
    say_to_both,
    start_pair,
)
from kohakuterrarium.studio.raising.generations import HAND, Generations
from kohakuterrarium.studio.raising.generations import KEEPER as BY_KEEPER
from kohakuterrarium.studio.raising.keeper.desk import DESK_KEY, SECTION, KeeperDesk
from kohakuterrarium.studio.raising.keeper.ordered import by_keeper, by_trial
from kohakuterrarium.studio.raising.needs import give_all, needs_of
from kohakuterrarium.studio.raising.record import Raised, Records
from kohakuterrarium.studio.sessions.live.tracking import STUDIO, keep
from kohakuterrarium.studio.sessions.stop.marks import mark_copies, stopped_mark
from kohakuterrarium.terrarium.creature.ops import agent_working_dir
from kohakuterrarium.terrarium.session.autosession import default_session_dir
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

TRIAL, KEEPER = "trial", "keeper"
KEEPER_CREATURE = Path(__file__).parent / "keeper" / "creature"
# How many exchanges of the trial the keeper is told, and how much of each side.
TRIED = 3
SAID_CHARS = 1500
# How many messages of the trial are remembered for a comparison, and up to which length.
SAID, WHOLE_CHARS = 5, 8000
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
    # How often the trial took its files or what the user gave it, by its folder.
    takes: dict[str, int] = field(default_factory=dict)
    # The comparison that is open, by the folder of the creature.
    pairs: dict[str, Pair] = field(default_factory=dict)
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
        """The records of this engine, with what another process changed in them."""
        place = _places.get(self.engine)
        if place is None:
            home = default_session_dir(self.engine)
            place = _Place(await asyncio.to_thread(Records.at, home))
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
        known = await asyncio.to_thread(self._generations.rows)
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
            # What it asks of its user, such as a key: `{name, secret, given}`.
            "needs": await asyncio.to_thread(needs_of, self.folder),
            "trial": {
                **_facts(self.live(record.trial), record.trial),
                # Another one after every time the trial took its files again.
                "revision": f"{record.taken}.{place.takes.get(str(self.folder), 0)}",
                "current": record.taken == files,
                "works_in": str(works_in),
                # Whether that is the folder Studio made for it.
                "apart": place.records.is_work_folder(works_in),
                "fault": self._fault(place, files),
                "wakes": await self._wakes(record),
            },
            "keeper": _facts(self.live(record.keeper), record.keeper),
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
        }

    async def _wakes(self, record: Raised) -> list[dict[str, Any]]:
        """The timers and schedules of the creature with the time each is due, the first
        one first; none of them wakes the trial by itself."""
        if (trial := self.live(record.trial)) is not None:
            times = trial.agent.trigger_manager.clock_times()
        else:
            times = await asyncio.to_thread(_written_times, self.folder)
        rows = sorted(times.items(), key=lambda one: one[1])
        return [{"id": trigger_id, "at": at} for trigger_id, at in rows]

    async def wake(self, trigger_id: str) -> None:
        """Send the trial what that timer or schedule sends when it is due."""
        trial = await self.open(TRIAL)
        try:
            trial.agent.trigger_manager.fire(trigger_id)
        except KeyError as exc:
            raise InvalidRequestError(
                f"The creature on trial has no timer or schedule {trigger_id!r}"
            ) from exc

    def _compared(self, place: _Place) -> dict[str, Any] | None:
        """The two generations that are compared, or None."""
        pair = place.pairs.get(str(self.folder))
        if pair is None:
            return None
        sides = [
            {"generation": one.generation, **_facts(self.live(one.path), one.path)}
            for one in pair.sides
        ]
        return {"sides": sides, "works_in": pair.works_in, "copied": pair.copied}

    @property
    def _generations(self) -> Generations:
        return Generations(self.folder)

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
        await asyncio.to_thread(keep, path, self.mark())
        if kind == TRIAL:
            files = await asyncio.to_thread(state_of_files, self.folder)
            await asyncio.to_thread(_mark_clock, current_file(path), True)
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
            clock_rests=kind == TRIAL,
        )
        store = self.engine._session_stores[session.session_id]
        await mark_started(store, STUDIO, str(self.folder), kind)
        path = session_path(self.service, session.session_id)
        await asyncio.to_thread(keep, path, self.mark())
        setattr(record, kind, path)
        await asyncio.to_thread(place.records.save)
        return self.live(path)

    def mark(self) -> dict[str, str]:
        """How the sessions of this creature are kept."""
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
        environment.register(ORDERED, by_trial(self.own_trial_folder, self.own_tools))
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
        place.takes[str(self.folder)] = place.takes.get(str(self.folder), 0) + 1
        record.taken = files
        await asyncio.to_thread(place.records.save)

    async def give(self, values: dict[str, str]) -> None:
        """Keep what the creature needs from its user; an idle trial takes it at once."""
        place, record = await self.place(), await self.record()
        async with place.lock:
            await asyncio.to_thread(give_all, values)
            place.faults.pop(str(self.folder), None)
            record.taken = ""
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

    # ── its generations ──────────────────────────────────────────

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
        files = await asyncio.to_thread(state_of_files, self.folder)
        if record.asked_for and record.asked != files:
            await asyncio.to_thread(self._generations.keep, BY_KEEPER, record.asked_for)

    async def _note_change(self, place: _Place, record: Raised, files: str) -> None:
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
            files = await asyncio.to_thread(state_of_files, self.folder)
            await self._note_change(place, record, files)
            record.asked = record.asked_for = ""
            await asyncio.to_thread(place.records.save)

    async def compared_before(self) -> dict[str, Any]:
        """The creature as the keeper found it; see :meth:`Generations.compared`."""
        before = await self._before()
        found = await asyncio.to_thread(self._generations.compared, before.id)
        return {"id": before.state, **found}

    async def _before(self) -> Any:
        record = await self.record()
        known = await asyncio.to_thread(self._generations.of_state, record.before)
        if not record.before or known is None:
            raise InvalidRequestError("The keeper has changed nothing yet")
        return known

    async def restore(self, files: list[str]) -> None:
        """Make files of the creature what they were before the keeper."""
        self._keeper_rests(await self.record())
        before = await self._before()
        await asyncio.to_thread(self._generations.restore, before.id, files)

    def _keeper_rests(self, record: Raised) -> None:
        keeper = self.live(record.keeper)
        if keeper is not None and is_at_work(keeper):
            raise ConflictError("The keeper is at work on the creature")

    async def generations(self) -> dict[str, Any]:
        """Those there are, the newest first, and the messages it was tried with."""
        await self._note_said(await self.record())
        files = await asyncio.to_thread(state_of_files, self.folder)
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
        told = [one["user"] for one in live_exchanges(trial, SAID, WHOLE_CHARS)]
        await asyncio.to_thread(self._generations.note_said, told)

    async def go_back(self, generation: str) -> None:
        """Make the creature what it was in ``generation``."""
        place, record = await self.place(), await self.record()
        self._keeper_rests(record)
        async with place.lock:
            files = await asyncio.to_thread(state_of_files, self.folder)
            known = await asyncio.to_thread(self._generations.of_state, files)
            if known is not None and known.id == generation:
                return
            await asyncio.to_thread(self._generations.go_back, generation)
            row = (await asyncio.to_thread(self._generations.rows))[-1]
            record.went_back = row.why or "an earlier state"
            record.asked = record.asked_for = record.before = ""
            await asyncio.to_thread(place.records.save)

    # ── comparing two of them ────────────────────────────────────

    async def compare(self, left: str, right: str) -> None:
        """Load two generations beside each other; "" is the creature as it is now."""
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
                self._trial_folder(place, record),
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

    async def _end_pair(self, place: _Place) -> None:
        if (pair := place.pairs.pop(str(self.folder), None)) is not None:
            await end_pair(self, pair)

    def own_name(self) -> str:
        """A name for its folders that no other creature has."""
        return _places[self.engine].records.work_folder(self.folder).name

    # ── what was tried ───────────────────────────────────────────

    async def went_back(self) -> str:
        """What the user went back from since the keeper last heard, once."""
        place, record = await self.place(), await self.record()
        told, record.went_back = record.went_back, ""
        if told:
            await asyncio.to_thread(place.records.save)
        return told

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
                await self._note_said(record)
            else:
                record.asked = record.asked_for = record.before = ""
            await self.end(getattr(record, kind))
            setattr(record, kind, "")
            if kind == TRIAL:
                record.heard = 0
            place.faults.pop(str(self.folder), None)
            await asyncio.to_thread(place.records.save)

    async def end(self, path: str) -> None:
        """End the conversation of that session file; History keeps it."""
        if (creature := self.live(path)) is not None:
            await stop_session(
                self.service, session_id=creature.graph_id, end_conversation=True
            )
        elif path:
            ended = stopped_mark(end_conversation=True)
            await asyncio.to_thread(mark_copies, [current_file(path)], ended)
        if path:
            # Whoever goes on with it from History has a session like any other.
            await asyncio.to_thread(_mark_clock, current_file(path), False)

    async def _unload(self, path: str) -> None:
        creature = self.live(path)
        if creature is not None:
            await stop_session(self.service, session_id=creature.graph_id)

    async def begun(self, wish: str) -> None:
        """The creature was made for ``wish``, by which it is known until it has a name."""
        place, record = await self.place(), await self.record()
        async with place.lock:
            record.wish = next(iter(wish.strip().splitlines()), "").strip()
            await asyncio.to_thread(place.records.save)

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
                if (pair := place.pairs.pop(str(self.folder), None)) is not None:
                    place.pairs[str(folder)] = pair
                record = place.records.rename(self.folder, folder)
                self.folder = folder
            record.wish = ""
            await asyncio.to_thread(place.records.save)
            if (keeper := self.live(record.keeper)) is not None:
                self._equip(keeper)

    async def forget(self) -> None:
        """The creature was deleted: its conversations end, and History keeps them."""
        place, record = await self.place(), await self.record()
        async with place.lock:
            await self._end_pair(place)
            for path in (record.trial, record.keeper):
                await self.end(path)
            place.records.forget(self.folder)
            place.looked.pop(str(self.folder), None)
            await asyncio.to_thread(place.records.save)


def _exists(path: str) -> bool:
    return current_file(path).exists()


def _mark_clock(file: Path, rests: bool) -> None:
    """Write into a session that is not loaded whether its clock rests, unless it says so."""
    if not file.exists():
        return
    if bool(read_session_meta(file, keys=(CLOCK_RESTS,)).get(CLOCK_RESTS)) == rests:
        return
    store = SessionStore(file, writer_lock=True)
    try:
        store.meta[CLOCK_RESTS] = rests
    finally:
        store.close(update_status=False)


def _written_times(folder: Path) -> dict[str, float]:
    """The times in the files of a creature; none while they cannot be read."""
    try:
        return clock_times(load_agent_config(folder))
    except KTError:
        return {}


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
    place = await Raising(service, creatures).place()
    for record in place.records.under(creatures):
        raising, pair = Raising(service, record.folder), place.pairs.get(record.folder)
        paths = [record.keeper, record.trial, *(pair.paths() if pair else ())]
        facts = [_facts(raising.live(one), one) for one in paths]
        for mark in ("asks", "busy"):
            if any(one[mark] for one in facts):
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
            paths, pair = (record.trial, record.keeper), place.pairs.get(folder)
            all_paths = [*paths, *(pair.paths() if pair else ())]
            loaded = [one for one in map(raising.live, all_paths) if one]
            if any(map(is_shown, loaded)):
                place.looked[folder] = now()
                continue
            if any(map(is_at_work, loaded)):
                continue
            place.looked.pop(folder, None)
            async with place.lock:
                await raising._end_pair(place)
                for path in paths:
                    await raising._unload(path)


__all__ = ["KEEPER", "TRIAL", "Raising", "load_saved", "marks"]
