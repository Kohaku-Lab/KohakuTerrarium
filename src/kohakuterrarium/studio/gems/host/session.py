"""The session a Gem lives in: made, loaded again, made anew when it is lost."""

import asyncio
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
from kohakuterrarium.studio.gems.host.desk import Desk
from kohakuterrarium.studio.gems.record.model import Gem, keeper_of
from kohakuterrarium.studio.gems.record.refusals import NO_GEM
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
        # What starts or loads its session now, and whether the Gem goes away.
        self._coming: asyncio.Future[None] | None = None
        self._leaving = False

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
            await self._equip(creature.agent)
            self._desk.places.look()
            return creature

    def dress(self) -> None:
        """Give the loaded creature the look of the Gem."""
        if (creature := self.creature) is not None and self._gem.look:
            show_look(self._engine, creature, self._gem.look)

    async def follow(self) -> None:
        """Know the file again when its graph was joined with another one, or split."""
        async with self._lock:
            session_id = self.id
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
            if len(residents(self._service, session_id)) == 1:
                await store.run(self._entitle, store)
                await lifecycle.stop_session(self._service, session_id)
                return
            await asyncio.to_thread(mark_live, self._engine, session_id, store)
            if self.creature is not None:
                self.creature.agent.reads_later.is_resting = None
                self.creature.agent.reads_later.look()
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
        kind = str(OWN_KIND)
        if self._gem.creature:
            chosen = await asyncio.to_thread(
                find_startable, self._gem.creature, self._reach
            )
            if chosen.is_team:
                raise InvalidRequestError(f"{chosen.name} is a team, not a creature")
            kind = chosen.ref
        await asyncio.to_thread(stay_open)
        session = await lifecycle.start_creature(
            self._service,
            config_path=kind,
            llm=self._gem.model or None,
            pwd=await asyncio.to_thread(self._folder),
            name=self._gem.name,
            watched=False,
            comes_back=False,
        )
        await self._enter(session.session_id)
        store = self._engine._session_stores[session.session_id]
        await mark_started(store, "gem", self._gem.id, "")
        await record_owner(self._service, session, self._reach.owner)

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
        agent.reads_later.is_resting = self._is_resting
        agent.outage.clock = self._clock
        if agent._path_guard.mode == "warn":
            # No folder is outside for somebody who looks after all of them.
            agent._path_guard.mode = "off"
        # Every wake reads the whole conversation again.
        agent.keep_conversation_to(self._gem.settings.compact_at or None)
        agent.idle_compaction.wakes["gems"] = self._wakes_at
        environment = self._engine._environments[self.id]
        environment.register(DESK_KEY, self._desk)
        for name, wanted in ((GemsPlugin.name, True), (GATE, False)):
            plugins = agent.plugins
            if plugins.get_plugin(name) and plugins.is_enabled(name) != wanted:
                await agent_toggle_plugin(agent, name, wanted, by_hand=False)
        if self._desk.prompt() not in agent.get_system_prompt():
            agent.refresh_system_prompt()

    def _is_resting(self) -> bool:
        until = self._gem.state.rest_until
        return until is not None and until > self._clock.now()

    def _folder(self) -> str:
        """Where it starts: what its user named first, the account's folder, or its own."""
        for place in self._gem.looks_after:
            if Path(place).is_dir():
                return place
        if self._reach.folder:
            return self._reach.folder
        self._home.mkdir(parents=True, exist_ok=True)
        return str(self._home)


__all__ = ["GemSession", "is_lost"]
