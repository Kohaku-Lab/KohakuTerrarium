"""The MCP servers of an agent, connected beside its start and followed afterwards."""

import asyncio
import time
from typing import Any
from uuid import uuid4

from kohakuterrarium.core.agent.mcp import (
    connect_servers,
    inject_mcp_tools_into_prompt,
    register_tools_for_servers,
)
from kohakuterrarium.core.config.creature_servers import own_entries
from kohakuterrarium.core.config.mcp_servers import (
    mcp_registry_stamp,
    read_global_mcp_servers,
)
from kohakuterrarium.core.config.merge import with_shared_servers
from kohakuterrarium.errors import ConfigError, KTError
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How long a turn waits for a server that names no connect_timeout.
FIRST_TURN_WAIT_S = 20.0
_NOT_YET = object()


class McpStart:
    """Connects the servers of an agent while it is already there.

    The first turn waits for them (:meth:`wait`). A server that takes longer is
    named in the prompt as still connecting and is offered when it answers. Each turn
    begins with the servers that the creature should have then.
    """

    def __init__(self, agent: Any) -> None:
        self._agent = agent
        # False once somebody wrote a whole prompt of their own meanwhile.
        self.lists_servers = True
        self._tasks: set[asyncio.Task[None]] = set()
        # Those that no turn has waited for yet.
        self._awaited: set[asyncio.Task[None]] = set()
        self._seen: tuple[Any, Any] | None = None
        # The working folder that its servers know; looked up by the first look.
        self._folder: Any = _NOT_YET
        self._looking = asyncio.Lock()
        # What each server was connected with, or tried with.
        self._has: dict[str, dict[str, Any]] = {}
        agent._mcp_manager.on_change = self._offer
        self._track(asyncio.create_task(self._follow(), name="mcp_first_look"))

    def _wanted(self) -> dict[str, dict[str, Any]]:
        there = self._agent.mcp_servers().values()
        return {one.name: one.entry for one in there if one.enabled}

    def _connect(self, servers: dict[str, dict[str, Any]]) -> None:
        if not servers:
            return
        entries = list(servers.values())
        task = asyncio.create_task(
            connect_servers(
                self._agent, self._offer, entries, lambda name: name in self._has
            ),
            name=f"mcp_start_{self._agent.config.name}",
        )
        self._track(task)

    def _track(self, task: asyncio.Task[None]) -> None:
        for where in (self._tasks, self._awaited):
            where.add(task)
            task.add_done_callback(where.discard)

    def _offer(self) -> None:
        """Give the agent the meta-tools and the prompt section of its servers."""
        register_tools_for_servers(self._agent)
        self._agent.drop_unused_mcp_tools()
        if self.lists_servers:
            inject_mcp_tools_into_prompt(self._agent)

    async def wait(self) -> None:
        """Hold a turn until every new server answered or its time is over."""
        await self._follow()
        if not self._awaited:
            return
        waiting = {"request_id": uuid4().hex, "request_started_at": time.time()}
        await self._show({**waiting, "sequence": 1, "phase": "mcp"})
        try:
            _, late = await asyncio.wait(set(self._awaited), timeout=self._patience())
            if late:
                logger.info(
                    "Turn goes on without an MCP server",
                    agent_name=self._agent.config.name,
                )
                self._offer()
        finally:
            self._awaited.clear()
            await self._show({**waiting, "sequence": 2, "phase": None})

    async def look(self, again: str = "") -> None:
        """Have the servers that the creature should have now; during a turn, the next
        one does it. The server ``again`` is tried once more when it is not there."""
        if again and again in self._agent._mcp_manager.missing:
            self._has.pop(again, None)
        if not self._agent.loop.in_turn:
            await self._follow()

    async def learn(self) -> None:
        """Know the servers that others share as they are now; the next turn connects them."""
        async with self._looking:
            await self._follow_registry()
            await self._follow_project()

    async def _follow(self) -> None:
        """Bring the servers in line with the settings and the working folder."""
        async with self._looking:
            manager = self._agent._mcp_manager
            folder = await asyncio.to_thread(manager.folder)
            before, self._folder = self._folder, folder
            if before not in (_NOT_YET, folder):
                await manager.folder_changed()
            await self._follow_registry()
            await self._follow_project()
            before, wanted = self._has, self._wanted()
            new = {name: one for name, one in wanted.items() if before.get(name) != one}
            gone = [name for name in before if name not in wanted or name in new]
            off = [
                name
                for name, one in self._agent.mcp_servers().items()
                if not one.enabled and name in manager.servers
            ]
            self._has = wanted
            for name in dict.fromkeys([*gone, *off]):
                manager.missing.pop(name, None)
                await manager.disconnect(name)
            if gone or off:
                self._offer()
            self._connect(new)

    async def _follow_registry(self) -> None:
        """Take the servers for every creature as their file has them now."""
        config = self._agent.config
        if config.mcp_registry is None:
            return
        try:
            now = await self._registry()
        except ConfigError as e:
            logger.warning("MCP registry not read", error=str(e))
            return
        if now != config.mcp_registry:
            own = own_entries(config)
            config.mcp_registry = now
            config.mcp_servers = with_shared_servers(now, own)

    async def _follow_project(self) -> None:
        """Take the servers of the project that the creature works in now."""
        agent = self._agent
        if agent.read_project_servers is None:
            return
        try:
            agent.project_servers = await asyncio.to_thread(agent.read_project_servers)
        except (KTError, OSError) as e:
            logger.warning("MCP servers of the project not read", error=str(e))

    async def _registry(self) -> list[dict[str, Any]]:
        """The servers for every creature now, read again when their file changed."""
        stamp = mcp_registry_stamp()
        if self._seen is None or self._seen[0] != stamp:
            read = await asyncio.to_thread(read_global_mcp_servers)
            self._seen = stamp, read
        return self._seen[1]

    def _patience(self) -> float:
        servers = self._agent._mcp_manager.servers.values()
        given = [
            info.config.connect_timeout or 0.0
            for info in servers
            if info.status == "connecting"
        ]
        return max([FIRST_TURN_WAIT_S, *given])

    async def _show(self, payload: dict[str, Any]) -> None:
        await self._agent.output_router.emit(
            OutputEvent(type="model_recovery", surface="status", payload=payload)
        )

    async def at_another_place(self) -> None:
        """Have the servers that a creature may use where it works now."""
        manager = self._agent._mcp_manager
        for name in list(manager.servers):
            await manager.disconnect(name)
        self._has = {}
        self._offer()
        await self._follow()

    async def close(self) -> None:
        """End the connections that are still being made."""
        tasks = set(self._tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks)
