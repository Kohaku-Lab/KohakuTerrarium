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
from kohakuterrarium.core.config.mcp_servers import (
    mcp_registry_stamp,
    read_global_mcp_servers,
)
from kohakuterrarium.errors import ConfigError
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How long a turn waits for a server that names no connect_timeout.
FIRST_TURN_WAIT_S = 20.0


class McpStart:
    """Connects the servers of an agent while it is already there.

    The first turn waits for them (:meth:`wait`). A server that takes longer is
    named in the prompt as still connecting and is offered when it answers. Each turn
    begins with the servers for every creature as they are then.
    """

    def __init__(self, agent: Any) -> None:
        self._agent = agent
        # False once somebody wrote a whole prompt of their own meanwhile.
        self.lists_servers = True
        self._tasks: set[asyncio.Task[None]] = set()
        # Those that no turn has waited for yet.
        self._awaited: set[asyncio.Task[None]] = set()
        self._seen: tuple[Any, Any] | None = None
        self._folder = agent._mcp_manager.folder()
        agent._mcp_manager.on_change = self._offer
        if agent.config.mcp_servers:
            self._connect(None)

    def _connect(self, entries: list[Any] | None) -> None:
        task = asyncio.create_task(
            connect_servers(self._agent, self._offer, entries),
            name=f"mcp_start_{self._agent.config.name}",
        )
        for where in (self._tasks, self._awaited):
            where.add(task)
            task.add_done_callback(where.discard)

    def _offer(self) -> None:
        """Give the agent the meta-tools and the prompt section of its servers."""
        register_tools_for_servers(self._agent)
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

    async def _follow(self) -> None:
        """Bring the servers in line with the registry and the working folder."""
        manager, config = self._agent._mcp_manager, self._agent.config
        if (folder := manager.folder()) != self._folder:
            self._folder = folder
            await manager.folder_changed()
        if config.mcp_registry is None:
            return
        try:
            now = {one.get("name"): one for one in await self._registry()}
        except ConfigError as e:
            logger.warning("MCP registry not read", error=str(e))
            return
        before = {one.get("name"): one for one in config.mcp_registry}
        if now == before:
            return
        config.mcp_registry = list(now.values())
        new = []
        for name in [*before, *(name for name in now if name not in before)]:
            old, entry = before.get(name), now.get(name)
            here = [s for s in config.mcp_servers if _named(s) == name]
            # A server of that name in the creature's own config stays.
            if entry == old or here not in ([], [old]):
                continue
            config.mcp_servers = [s for s in config.mcp_servers if s not in here]
            await manager.disconnect(name)
            if entry is not None:
                config.mcp_servers.append(entry)
                new.append(entry)
        self._offer()
        if new:
            self._connect(new)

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
        self._offer()
        self._connect(None)

    async def close(self) -> None:
        """End the connections that are still being made."""
        tasks = set(self._tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.wait(tasks)


def _named(entry: Any) -> Any:
    return entry.get("name") if isinstance(entry, dict) else entry
