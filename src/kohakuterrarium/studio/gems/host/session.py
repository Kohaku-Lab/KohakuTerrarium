"""The session a Gem lives in: made, loaded again, made anew when it is lost."""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.builtins.plugins.gems.plugin import DESK_KEY, GemsPlugin
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.gems.host.desk import Desk
from kohakuterrarium.studio.gems.record.model import Gem
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.catalog import OWN_KIND, find_startable
from kohakuterrarium.studio.manage.targets import main_creature
from kohakuterrarium.studio.manage.unattended import GATE
from kohakuterrarium.studio.persistence.resume import resume_session
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.live.registry import live_sessions
from kohakuterrarium.studio.sessions.live.tracking import KEPT_BY
from kohakuterrarium.studio.sessions.owner import record_owner
from kohakuterrarium.terrarium.creature.ops import agent_toggle_plugin
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class GemSession:
    """Brings the creature of a Gem to life whenever it is needed."""

    def __init__(self, service: Any, gem: Gem, desk: Desk, reach: Reach, home: Path):
        self._service = service
        self._engine = as_engine(service)
        self._gem = gem
        self._desk = desk
        self._reach = reach
        self._home = home
        self._lock = asyncio.Lock()
        self._replaced = ""

    @property
    def id(self) -> str:
        """The id of the session while it is loaded, else empty."""
        path = self._gem.state.session_path
        for session_id, store in self._engine._session_stores.items():
            if path and str(store.path) == path:
                return session_id
        return ""

    @property
    def creature(self) -> Any:
        """The creature of the Gem while its session is loaded."""
        return main_creature(self._service, self.id) if self.id else None

    async def ready(self) -> Any:
        """The creature, running, with the tools and words of the Gem."""
        async with self._lock:
            if not self.id:
                await self._bring()
            creature = self.creature
            if not creature.is_running:
                await self._engine.start(creature.creature_id)
            if creature.agent.paused:
                creature.agent.resume()
            await self._equip(creature.agent)
            return creature

    def take_replaced(self) -> str:
        """Why it had to start a new session since the last call; mostly empty."""
        reason, self._replaced = self._replaced, ""
        return reason

    async def leave(self) -> None:
        """Unload the session; it stays saved and is no longer kept for a Gem."""
        async with self._lock:
            session_id = self.id
            if not session_id:
                return
            store = self._engine._session_stores[session_id]
            await store.run(store.meta.__setitem__, KEPT_BY, "")
            await lifecycle.stop_session(self._service, session_id)

    async def reload(self) -> None:
        """Unload a session that hangs; the next :meth:`ready` loads it again."""
        async with self._lock:
            if self.id:
                await lifecycle.stop_session(self._service, self.id)

    async def _bring(self) -> None:
        path = self._gem.state.session_path
        if path and Path(path).exists():
            try:
                session = await resume_session(self._service, path, restore_runs=False)
            except Exception as exc:  # noqa: BLE001 - a Gem goes on without its past
                logger.exception("The session of a Gem cannot be loaded", gem=path)
                self._replaced = f"its session could not be loaded ({exc})"
            else:
                await self._keep(session.session_id)
                return
        elif path:
            self._replaced = "its session file is gone"
        kind = str(OWN_KIND)
        if self._gem.creature:
            chosen = await asyncio.to_thread(
                find_startable, self._gem.creature, self._reach
            )
            if chosen.is_team:
                raise InvalidRequestError(f"{chosen.name} is a team, not a creature")
            kind = chosen.ref
        session = await lifecycle.start_creature(
            self._service,
            config_path=kind,
            llm=self._gem.model or None,
            pwd=await asyncio.to_thread(self._folder),
            name=self._gem.name,
            watched=False,
        )
        await self._keep(session.session_id)
        await record_owner(self._service, session, self._reach.owner)

    async def _keep(self, session_id: str) -> None:
        """Note whose session it is, so that nobody else restores it."""
        store = self._engine._session_stores[session_id]
        self._gem.state.session_path = str(store.path)
        await store.run(store.meta.__setitem__, KEPT_BY, f"gem:{self._gem.id}")
        await asyncio.to_thread(live_sessions().remove, str(store.path))

    async def _equip(self, agent: Any) -> None:
        self._desk.agent = agent
        environment = self._engine._environments[self.id]
        environment.register(DESK_KEY, self._desk)
        for name, wanted in ((GemsPlugin.name, True), (GATE, False)):
            plugins = agent.plugins
            if plugins.get_plugin(name) and plugins.is_enabled(name) != wanted:
                await agent_toggle_plugin(agent, name, wanted)
        system = agent.controller.conversation.get_system_message()
        if system is None or self._desk.prompt() not in str(system.content):
            agent.refresh_system_prompt()

    def _folder(self) -> str:
        """Where it works: what it looks after, the account's folder, or its own."""
        for place in self._gem.looks_after:
            if Path(place).is_dir():
                return place
        if self._reach.folder:
            return self._reach.folder
        self._home.mkdir(parents=True, exist_ok=True)
        return str(self._home)


__all__ = ["GemSession"]
