"""The session a Gem lives in: made, loaded again, made anew when it is lost."""

import asyncio
import os
from collections.abc import Callable
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.plugins.gems.plugin import DESK_KEY, GemsPlugin
from kohakuterrarium.errors import (
    GraphManifestPersistenceError,
    GraphManifestVersionError,
    InvalidRequestError,
    NotFoundError,
    SessionNotFoundError,
    SessionNotResumableError,
)
from kohakuterrarium.session.files import lasting_path, same_session
from kohakuterrarium.session.machines.holder import HOST_NODE, is_of_worker
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.session.readonly.target import current_file
from kohakuterrarium.session.vault.apart.program import is_corruption
from kohakuterrarium.session.vault.lenient import is_damage
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.gems.host import earlier
from kohakuterrarium.studio.gems.host.choice import GemModel
from kohakuterrarium.studio.gems.host.desk import Desk
from kohakuterrarium.studio.gems.host.screens import give
from kohakuterrarium.studio.gems.host.skills import learn
from kohakuterrarium.studio.gems.record.model import Gem, keeper_of
from kohakuterrarium.studio.gems.record.refusals import NO_GEM
from kohakuterrarium.studio.gems.talk.prompt import FORM
from kohakuterrarium.studio.manage.afar import link
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.catalog import OWN_KIND, find_startable
from kohakuterrarium.studio.manage.targets import (
    main_creature,
    members,
    residents,
    session_path,
)
from kohakuterrarium.studio.manage.unattended import GATE, clear_started, mark_started
from kohakuterrarium.studio.manage.views import sessions, with_file
from kohakuterrarium.studio.node.sessions.changing.reloading import reloading
from kohakuterrarium.studio.node.sessions.changing.remaking import (
    files_state,
    is_at_work,
    renew_prompts,
    take_files,
    write_into,
)
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.live.tracking import keep, mark_live, release
from kohakuterrarium.studio.sessions.owner import record_owner
from kohakuterrarium.studio.sessions.summary.record import (
    USER,
    read_summary,
    write_summary,
)
from kohakuterrarium.studio.sessions.summary.sources import one_line
from kohakuterrarium.studio.sessions.summary.writer import count_turns
from kohakuterrarium.studio.setup.readiness import stay_open
from kohakuterrarium.terrarium.creature.looks import show_look
from kohakuterrarium.terrarium.creature.modules import (
    agent_toggle_plugin,
)
from kohakuterrarium.terrarium.graph.manifest import GraphManifest
from kohakuterrarium.terrarium.resume.workspace import WorkspaceResumeError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# So many wakes fail for a session that is lost before a new one begins.
TRIES = 3


def is_lost(error: BaseException) -> bool:
    """Whether a session cannot be read or resumed for what it is, not just now."""
    if isinstance(error, (GraphManifestPersistenceError, GraphManifestVersionError)):
        return False
    lasting = isinstance(error, (SessionNotResumableError, SessionNotFoundError))
    return lasting or is_damage(error) or is_corruption(error)


# Whose part of the system prompt the book about the user is.
ABOUT_USER = "the book about the user"


class GemSession:
    """Brings the creature of a Gem to life whenever it is needed."""

    def __init__(
        self,
        service: Any,
        gem: Gem,
        desk: Desk,
        reach: Reach,
        home: Path,
        clock: Any,
        loading: asyncio.Semaphore,
        wakes_at: Callable[[], float],
        save: Callable[[], None],
    ):
        self._service = service
        self._engine = as_engine(service)
        self._gem = gem
        self._desk = desk
        self._reach = reach
        self._home = home
        self._clock = clock
        # Held while its file is resumed, by a few Gems at a time.
        self._loading = loading
        self._wakes_at = wakes_at
        self._lock = asyncio.Lock()
        self._replaced = ""
        # What it remembers of earlier things needs a package that is not here yet.
        self._waits_for_memory = False
        self._fault = ""
        # What starts or loads its session now, and whether the Gem goes away.
        self._coming: asyncio.Future[None] | None = None
        self._leaving = False
        self.model = desk.model = GemModel(
            self._engine, gem, self._loaded_creature, self._kind, save
        )

    @property
    def id(self) -> str:
        """The id of the session while it is loaded, else empty."""
        creature = self.creature
        return creature.graph_id if creature is not None else ""

    @property
    def keeper(self) -> dict[str, str]:
        """The Gem as the one who keeps the file of this session."""
        return keeper_of(self._gem)

    @property
    def creature(self) -> Any:
        """The creature of the Gem while its session is loaded."""
        return self._engine._creatures.get(self._gem.state.creature_id)

    def _loaded_creature(self) -> Any:
        """Its creature, None too while its session is only coming."""
        return self.creature if self._coming is None else None

    async def ready(self) -> Any:
        """The creature, running, with the tools and words of the Gem.

        Raises :class:`NotFoundError` when the Gem is removed before that.
        """
        async with self._lock:
            if not self.id:
                await self._come()
            creature = self.creature
            if not creature.is_running:
                await self._engine.start(creature.creature_id)
            if creature.agent.paused:
                creature.agent.resume()
            self.dress()
            await self.model.join_length()
            await self.model.follow()
            await self._name(creature)
            await self._equip(creature.agent)
            self._desk.places.look()
            return creature

    def dress(self) -> None:
        """Give the loaded creature the look, the browser and the computer of the Gem."""
        if (creature := self.creature) is None:
            return
        give(creature.agent, self._gem.settings)
        if self._gem.look:
            show_look(self._engine, creature, self._gem.look)

    async def _name(self, creature: Any) -> None:
        """Call the loaded creature like the Gem, once for each name the Gem gets.

        A session that was called like it goes with it.
        """
        state, name = self._gem.state, self._gem.name
        if state.called == name:
            return
        if creature.name != name:
            try:
                await lifecycle.rename_creature(
                    self._service, creature.creature_id, name
                )
            except ValueError as exc:
                logger.warning("The creature of a Gems keeps its name", error=str(exc))
        state.called = name

    async def follow_files(self) -> None:
        """Load the session again when the files of its creature are others now.

        For a moment when no provider has the conversation in its cache any more. One
        that works, or has company, does it at the next start of KT.
        """
        creature = self.creature
        if creature is None or is_at_work(creature):
            return
        if len(residents(self._service, self.id)) > 1 or not await self._new_files():
            return
        with reloading(self._engine, self.id):
            await self.reload()
            await self.ready()

    async def _new_files(self) -> tuple[str, str] | None:
        """The creature its user chose and the state of its files, when it is not made of
        them yet."""
        try:
            kind = await asyncio.to_thread(self._kind)
            files = await asyncio.to_thread(files_state, kind)
        except Exception as exc:  # noqa: BLE001 - it goes on as it is and says so
            self._cannot_use(str(exc))
            return None
        if files == self._gem.state.files_seen:
            self._gem.state.files_fault = ""
            return None
        return kind, files

    def _cannot_use(self, fault: str) -> None:
        if fault != self._gem.state.files_fault:
            logger.warning(
                "The files of the creature of a Gems cannot be used",
                gem=self._gem.name,
                error=fault,
            )
            self._gem.state.files_fault = self._fault = fault

    def take_fault(self) -> str:
        """What is wrong with the files of its creature, once for each fault."""
        fault, self._fault = self._fault, ""
        return fault

    async def follow(self) -> None:
        """Know the file again when its graph was joined with another one, or split, and
        pass on a new name."""
        async with self._lock:
            session_id = self.id
            if session_id:
                await self.model.follow()
                await self._name(self.creature)
                if self._desk.agent is self.creature.agent:
                    self._desk.rooms.open()
            path = session_path(self._service, session_id) if session_id else ""
            if path and path != lasting_path(self._gem.state.session_path):
                await self._keep(session_id)

    def claim(self) -> None:
        """Say whose file it is before the session is loaded."""
        if self._gem.state.session_path:
            keep(self._gem.state.session_path, self.keeper)

    def take_replaced(self) -> str:
        """Why it had to start a new session since the last call; mostly empty."""
        reason, self._replaced = self._replaced, ""
        return reason

    async def leave(self) -> None:
        """Unload the session, which is an ordinary saved one from now on.

        With other creatures in it, it goes on running as a session of the user. One
        that is just starting or loading does not go on.
        """
        self._leaving = True
        if self._coming is not None:
            self._coming.cancel()
        async with self._lock:
            release(self._gem.state.session_path)
            session_id = self.id or self._loaded()
            if not session_id:
                return
            store = self._engine._session_stores[session_id]
            await clear_started(store)
            if self.creature is not None:
                await earlier.part(self.creature.agent, self._gem)
            if len(residents(self._service, session_id)) == 1:
                await store.run(self._entitle, store)
                await lifecycle.stop_session(self._service, session_id)
                return
            await asyncio.to_thread(mark_live, self._engine, session_id, store)
            if self.creature is not None:
                self._desk.rooms.close()
                self.creature.agent.prompt_sources.pop(ABOUT_USER, None)
                self.creature.agent.notes_elsewhere.pop(GemsPlugin.name, None)
                self.creature.agent.set_system_prompt_section(ABOUT_USER, "")
                self.creature.agent.reads_later.is_resting = None
                self.creature.agent.reads_later.look()
                give(self.creature.agent, None)
                self.creature.agent.keep_conversation_to(None)
                await agent_toggle_plugin(
                    self.creature.agent, GemsPlugin.name, False, by_hand=False
                )

    def _loaded(self) -> str:
        """The session of its file when a cut wake loaded it, else empty."""
        path = self._gem.state.session_path
        stores = self._engine._session_stores.items() if path else ()
        return next((sid for sid, one in stores if same_session(one.path, path)), "")

    def _entitle(self, store: Any) -> None:
        """List it by what the user made the Gem for; its first prompt is a wake."""
        text = one_line(self._gem.purpose)
        if text and read_summary(store.load_meta()).get("source") != USER:
            write_summary(store, text, USER, count_turns(store))

    async def reload(self) -> None:
        """Unload a session that hangs; the next :meth:`ready` loads it again."""
        async with self._lock:
            if self.id:
                await lifecycle.stop_session(self._service, self.id)

    async def _come(self) -> None:
        """:meth:`_bring`, which :meth:`leave` ends."""
        gone = NotFoundError(NO_GEM.format(name=self._gem.name))
        if self._leaving:
            raise gone
        coming = self._coming = asyncio.ensure_future(self._bring())
        try:
            await coming
        except asyncio.CancelledError:
            if self._leaving and coming.cancelled():
                raise gone from None
            raise
        finally:
            self._coming = None

    async def _bring(self) -> None:
        if self._gem.state.session_path:
            try:
                session = await self._load()
            except Exception as exc:  # noqa: BLE001 - raised unless the session is lost
                if not is_lost(exc) or self._gem.state.lost < TRIES:
                    raise
                logger.exception("The session of a Gems is lost", gem=self._gem.name)
                self._replaced = f"its session could not be loaded ({exc})"
            else:
                if session is not None:
                    await self._enter(session.session_id)
                    return
                self._replaced = "its session file is gone"
        kind = await asyncio.to_thread(self._kind)
        files = await asyncio.to_thread(files_state, kind)
        await asyncio.to_thread(stay_open)
        session = await lifecycle.start_creature(
            self._service,
            config_path=kind,
            llm=self.model.starts(),
            pwd=await asyncio.to_thread(self._folder),
            name=self._gem.name,
            watched=False,
            comes_back=False,
        )
        state = self._gem.state
        state.called, state.files_seen, state.files_fault = self._gem.name, files, ""
        await self._enter(session.session_id)
        store = self._engine._session_stores[session.session_id]
        await mark_started(store, "gem", self._gem.id, "")
        await record_owner(self._service, session, self._reach.owner)

    def _kind(self) -> str:
        """The creature it is made of: the one its user chose, or KT's own."""
        if not self._gem.creature:
            return str(OWN_KIND)
        chosen = find_startable(self._gem.creature, self._reach)
        if chosen.is_team:
            raise InvalidRequestError(f"{chosen.name} is a team, not a creature")
        return chosen.ref

    async def _load(self) -> Any:
        """Its saved session, loaded; None when the user has deleted the file.

        A creature whose folder is still gone after the tries goes on in another one.
        """
        path = self._gem.state.session_path
        saved = await asyncio.to_thread(current_file, path)
        if not await asyncio.to_thread(saved.exists):
            if await asyncio.to_thread(saved.parent.is_dir):
                return None
            raise SessionNotFoundError(f"The folder {saved.parent} is not there")
        await asyncio.to_thread(keep, path, self.keeper)
        await self._fetch(saved)
        return await self._as_its_files_say(saved)

    async def _as_its_files_say(self, saved: Path) -> Any:
        """The session with what the files of its creature say now, loaded.

        With files that cannot be used it is loaded as it was.
        """
        state, before = self._gem.state, None
        if (new := await self._new_files()) is not None:
            kind, files = new
            try:
                before = await asyncio.to_thread(
                    take_files, saved, state.creature_id, kind
                )
            except Exception as exc:  # noqa: BLE001 - said by the Gems
                self._cannot_use(str(exc))
        if before is None:
            return await self._resume(saved)
        try:
            session = await self._resume(saved)
        except Exception as exc:  # noqa: BLE001 - it may be the new files
            await asyncio.to_thread(write_into, saved, before)
            session = await self._resume(saved)
            self._cannot_use(str(exc))
        else:
            state.files_fault = ""
            renew_prompts(self._engine, session.session_id, _records(before.manifest))
        state.files_seen = files
        return session

    async def _resume(self, saved: Path) -> Any:
        try:
            async with self._loading:
                return await resume_session(self._service, saved, restore_runs=False)
        except WorkspaceResumeError as exc:
            if not exc.creature_ids or self._gem.state.lost < TRIES:
                raise
            folder = await asyncio.to_thread(self._folder)
            async with self._loading:
                return await resume_session(
                    self._service,
                    saved,
                    restore_runs=False,
                    workspace_overrides=dict.fromkeys(exc.creature_ids, folder),
                )

    async def _fetch(self, saved: Path) -> None:
        """Have its session come back from another machine that the user put it on."""
        meta = await asyncio.to_thread(read_session_meta, saved, keys=("on_node",))
        if not is_of_worker(meta):
            return
        view = with_file(await sessions(self._service, sure=True), saved)
        if view is not None and view.far and not view.is_away:
            seconds, path = link.RESUME_SECONDS, str(saved)
            await link.ask(self._engine, "resume", seconds, path=path, on=HOST_NODE)

    async def _enter(self, session_id: str) -> None:
        """Find its creature in a session that was just loaded."""
        self._gem.state.lost = 0
        known = [
            creature.creature_id for creature in members(self._service, session_id)
        ]
        if self._gem.state.creature_id not in known:
            main = main_creature(self._service, session_id)
            self._gem.state.creature_id = main.creature_id
        await self._keep(session_id)

    async def _keep(self, session_id: str) -> None:
        """Note the file it lives in, so that nobody else restores the session."""
        path, state = session_path(self._service, session_id), self._gem.state
        if path != state.session_path:
            release(state.session_path)
            state.session_path = path
        await asyncio.to_thread(keep, path, self.keeper)

    async def _equip(self, agent: Any) -> None:
        self._desk.agent = agent
        agent.open_places = self._desk.open_places
        await self._desk.look_at_folders()
        self._desk.rooms.open()
        agent.reads_later.is_resting = self._is_resting
        agent.outage.clock = self._clock
        if agent._path_guard.mode == "warn":
            # No folder is outside for somebody who looks after all of them.
            agent._path_guard.mode = "off"
        # Every wake reads the whole conversation again.
        self.model.keep_length()
        agent.idle_compaction.wakes["gems"] = self._wakes_at
        give(agent, self._gem.settings)
        environment = self._engine._environments[self.id]
        environment.register(DESK_KEY, self._desk)
        await self._desk.book.look()
        agent.prompt_sources[ABOUT_USER] = self._desk.book.in_view
        agent.notes_elsewhere[GemsPlugin.name] = self._desk.kept
        for name, wanted in ((GemsPlugin.name, True), (GATE, False)):
            plugins = agent.plugins
            if plugins.get_plugin(name) and plugins.is_enabled(name) != wanted:
                await agent_toggle_plugin(agent, name, wanted, by_hand=False)
        await self._remember(agent)
        learnt = learn(agent.skills)
        if self._gem.state.prompt_form != FORM:
            agent.renew_system_prompt()
            self._gem.state.prompt_form = FORM
        elif learnt or self._desk.prompt() not in agent.get_system_prompt():
            agent.refresh_system_prompt()

    async def remember(self) -> None:
        """Begin to remember earlier things once the package for it has come."""
        if not self._waits_for_memory or self._lock.locked():
            return
        async with self._lock:
            if (creature := self.creature) is not None:
                await self._remember(creature.agent)

    async def _remember(self, agent: Any) -> None:
        try:
            self._waits_for_memory = not await earlier.follow(agent, self._gem)
        except Exception:  # noqa: BLE001 - it lives without it and tries again
            self._waits_for_memory = True
            logger.exception("A Gems cannot remember", gem=self._gem.name)

    def _is_resting(self) -> bool:
        until = self._gem.state.rest_until
        return until is not None and until > self._clock.now()

    def _folder(self) -> str:
        """Where it starts: what its user named first, the account's folder, or its own."""
        for place in self._gem.looks_after:
            if os.path.isdir(place):
                return place
        if self._reach.folder:
            return self._reach.folder
        self._home.mkdir(parents=True, exist_ok=True)
        return str(self._home)


def _records(manifest: GraphManifest) -> set[str]:
    return {one.name for one in manifest.creatures}


__all__ = ["GemSession", "is_lost"]
